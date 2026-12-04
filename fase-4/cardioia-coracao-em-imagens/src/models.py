"""Definições de arquiteturas CNN e utilitários de inferência — CardioIA Fase 4.

Inclui as duas abordagens solicitadas no enunciado:
1. SimpleCardioCNN: rede neural convolucional enxuta treinada do zero.
2. ResNet18 (Transfer Learning): backbone pré-treinado no ImageNet com ajuste
   fino em `layer4` e cabeça classificadora binária (`normal` vs. `cardiomegalia`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

import torch
import torch.nn as nn
from PIL import Image
from torchvision import models
from torchvision.models import ResNet18_Weights

from src.preprocessing import CLASS_NAMES, IMAGE_SIZE, ensure_rgb_224, get_transforms


class SimpleCardioCNN(nn.Module):
    """CNN simples de 4 blocos convolucionais treinada do zero em 224x224 RGB."""

    def __init__(self, num_classes: int = 2, dropout: float = 0.35) -> None:
        super().__init__()
        self.features = nn.Sequential(
            # Bloco 1: 224 -> 112
            nn.Conv2d(3, 16, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(16),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),
            # Bloco 2: 112 -> 56
            nn.Conv2d(16, 32, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),
            # Bloco 3: 56 -> 28
            nn.Conv2d(32, 64, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),
            # Bloco 4: 28 -> 14
            nn.Conv2d(64, 128, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),
        )
        self.pool = nn.AdaptiveAvgPool2d((1, 1))
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(p=dropout),
            nn.Linear(128, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.features(x)
        x = self.pool(x)
        return self.classifier(x)


def build_resnet18_transfer(
    num_classes: int = 2,
    pretrained: bool = True,
    unfreeze_layer4: bool = True,
    dropout: float = 0.30,
) -> nn.Module:
    """Constrói ResNet18 para Transfer Learning com congelamento dos blocos iniciais."""
    weights = ResNet18_Weights.DEFAULT if pretrained else None
    model = models.resnet18(weights=weights)

    # Congela camadas iniciais para preservar extratores visuais genéricos e acelerar em CPU
    for param in model.parameters():
        param.requires_grad = False

    if unfreeze_layer4:
        for param in model.layer4.parameters():
            param.requires_grad = True

    in_features = model.fc.in_features
    model.fc = nn.Sequential(
        nn.Dropout(p=dropout),
        nn.Linear(in_features, num_classes),
    )
    return model


def count_parameters(model: nn.Module) -> Tuple[int, int]:
    """Retorna (total_params, trainable_params)."""
    total = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return total, trainable


def create_model_by_name(architecture: str, pretrained: bool = False) -> nn.Module:
    """Instancia o modelo pelo nome da arquitetura registrada no checkpoint."""
    arch = architecture.strip().lower()
    if arch == "simple_cardio_cnn":
        return SimpleCardioCNN(num_classes=2)
    if arch == "resnet18_transfer":
        return build_resnet18_transfer(num_classes=2, pretrained=pretrained, unfreeze_layer4=True)
    raise ValueError(f"Arquitetura desconhecida: {architecture}")


def load_best_model(
    artifacts_dir: Path,
    device: str | torch.device = "cpu",
) -> Tuple[nn.Module, Dict[str, object]]:
    """Carrega `artifacts/best_model.pth` e `artifacts/model_metadata.json` em CPU/GPU."""
    ckpt_path = artifacts_dir / "best_model.pth"
    meta_path = artifacts_dir / "model_metadata.json"

    if not ckpt_path.exists():
        raise FileNotFoundError(f"Checkpoint não encontrado: {ckpt_path}")

    checkpoint = torch.load(ckpt_path, map_location=device, weights_only=False)
    architecture = str(checkpoint["architecture"])
    model = create_model_by_name(architecture=architecture, pretrained=False)
    model.load_state_dict(checkpoint["state_dict"])
    model.to(device)
    model.eval()

    metadata: Dict[str, object] = {}
    if meta_path.exists():
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        metadata = {
            "model_name": checkpoint.get("model_name", architecture),
            "architecture": architecture,
            "image_size": checkpoint.get("image_size", IMAGE_SIZE),
        }
    return model, metadata


@torch.no_grad()
def predict_pil_image(
    model: nn.Module,
    image: Image.Image,
    device: str | torch.device = "cpu",
) -> Dict[str, object]:
    """Executa inferência em uma imagem PIL e retorna classe, confiança e probabilidades."""
    pil_rgb = ensure_rgb_224(image, size=IMAGE_SIZE)
    eval_transform = get_transforms(image_size=IMAGE_SIZE, use_clahe=False)["test"]
    tensor = eval_transform(pil_rgb).unsqueeze(0).to(device)

    model.eval()
    logits = model(tensor)
    probs = torch.softmax(logits, dim=1).squeeze(0).cpu().numpy()

    pred_idx = int(probs.argmax())
    pred_key = CLASS_NAMES[pred_idx]
    display_label = (
        "Suspeita de Cardiomegalia" if pred_idx == 1 else "Normal (Sem Achados)"
    )
    return {
        "predicted_class_id": pred_idx,
        "predicted_class": pred_key,
        "display_label": display_label,
        "confidence": float(probs[pred_idx]),
        "prob_normal": float(probs[0]),
        "prob_cardiomegalia": float(probs[1]),
    }
