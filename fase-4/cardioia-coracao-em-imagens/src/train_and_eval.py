"""Treinamento e avaliação comparativa: SimpleCardioCNN vs. ResNet18 — CardioIA Fase 4.

Compara as duas abordagens no mesmo dataset processado (`data/processed/`):
- Treino: 980 imagens (com Data Augmentation leve sem flip horizontal)
- Validação: 210 imagens (early stopping)
- Teste: 210 imagens (métricas finais: Acurácia, Precisão, Recall, F1, ROC-AUC, Matriz de Confusão)

Salva:
- `artifacts/best_model.pth` e `artifacts/model_metadata.json`
- `evidencias/metrics_comparison.json` e `evidencias/metrics_comparison.csv`
- `evidencias/test_predictions.csv`
- `evidencias/curvas_treinamento.png`
- `evidencias/matrizes_confusao.png`
- `evidencias/comparacao_metricas_e_roc.png`
"""

from __future__ import annotations

import copy
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from PIL import Image
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from torch.utils.data import DataLoader, Dataset

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

from src.models import SimpleCardioCNN, build_resnet18_transfer, count_parameters
from src.preprocessing import DEFAULT_SEED, IMAGE_SIZE, get_transforms


def set_seed(seed: int = DEFAULT_SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


class CardioImageDataset(Dataset):
    """Dataset PyTorch baseado no manifesto `data/processed/metadata.csv`."""

    def __init__(self, metadata_df: pd.DataFrame, project_root: Path, transform=None) -> None:
        self.df = metadata_df.reset_index(drop=True)
        self.project_root = project_root
        self.transform = transform

    def __len__(self) -> int:
        return len(self.df)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, int, str]:
        row = self.df.iloc[idx]
        img_path = self.project_root / str(row["filepath"])
        img = Image.open(img_path).convert("RGB")
        if self.transform is not None:
            img = self.transform(img)
        return img, int(row["label"]), str(row["image_id"])


@dataclass
class TrainResult:
    model_name: str
    architecture: str
    model: nn.Module
    history: Dict[str, List[float]]
    best_epoch: int
    best_val_loss: float
    train_seconds: float
    total_params: int
    trainable_params: int
    test_metrics: Dict[str, object]
    y_true: np.ndarray
    y_pred: np.ndarray
    y_prob: np.ndarray
    image_ids: List[str]


def _run_epoch(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    device: torch.device,
    optimizer: Optional[torch.optim.Optimizer] = None,
) -> Tuple[float, float]:
    is_train = optimizer is not None
    model.train() if is_train else model.eval()

    running_loss = 0.0
    correct = 0
    total = 0

    context = torch.enable_grad() if is_train else torch.no_grad()
    with context:
        for images, labels, _ in loader:
            images = images.to(device)
            labels = labels.to(device)

            if is_train:
                optimizer.zero_grad()

            logits = model(images)
            loss = criterion(logits, labels)

            if is_train:
                loss.backward()
                optimizer.step()

            batch_size = images.size(0)
            running_loss += float(loss.item()) * batch_size
            preds = logits.argmax(dim=1)
            correct += int((preds == labels).sum().item())
            total += batch_size

    return running_loss / max(total, 1), correct / max(total, 1)


@torch.no_grad()
def evaluate_on_loader(
    model: nn.Module,
    loader: DataLoader,
    device: torch.device,
) -> Tuple[Dict[str, object], np.ndarray, np.ndarray, np.ndarray, List[str]]:
    model.eval()
    all_true: List[int] = []
    all_pred: List[int] = []
    all_prob: List[float] = []
    all_ids: List[str] = []

    for images, labels, image_ids in loader:
        images = images.to(device)
        logits = model(images)
        probs = torch.softmax(logits, dim=1)[:, 1].cpu().numpy()
        preds = logits.argmax(dim=1).cpu().numpy()

        all_true.extend(labels.numpy().tolist())
        all_pred.extend(preds.tolist())
        all_prob.extend(probs.tolist())
        all_ids.extend(list(image_ids))

    y_true = np.array(all_true, dtype=int)
    y_pred = np.array(all_pred, dtype=int)
    y_prob = np.array(all_prob, dtype=float)

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    metrics = {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "confusion_matrix": cm.tolist(),
    }
    return metrics, y_true, y_pred, y_prob, all_ids


def train_single_model(
    model_name: str,
    architecture: str,
    model: nn.Module,
    train_loader: DataLoader,
    val_loader: DataLoader,
    test_loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
    max_epochs: int,
    patience: int,
) -> TrainResult:
    criterion = nn.CrossEntropyLoss()
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=2
    )

    history: Dict[str, List[float]] = {
        "train_loss": [],
        "val_loss": [],
        "train_acc": [],
        "val_acc": [],
    }

    best_val_loss = float("inf")
    best_epoch = 1
    best_state = copy.deepcopy(model.state_dict())
    no_improve = 0

    total_params, trainable_params = count_parameters(model)
    print(
        f"\n=== Treinando {model_name} ({architecture}) | "
        f"Params: {total_params:,} total / {trainable_params:,} treináveis ===",
        flush=True,
    )

    t0 = time.time()
    for epoch in range(1, max_epochs + 1):
        tr_loss, tr_acc = _run_epoch(model, train_loader, criterion, device, optimizer=optimizer)
        val_loss, val_acc = _run_epoch(model, val_loader, criterion, device, optimizer=None)
        scheduler.step(val_loss)

        history["train_loss"].append(round(tr_loss, 4))
        history["val_loss"].append(round(val_loss, 4))
        history["train_acc"].append(round(tr_acc, 4))
        history["val_acc"].append(round(val_acc, 4))

        print(
            f"Epoch {epoch:02d}/{max_epochs:02d} | "
            f"train_loss={tr_loss:.4f} train_acc={tr_acc:.4f} | "
            f"val_loss={val_loss:.4f} val_acc={val_acc:.4f}",
            flush=True,
        )

        if val_loss < best_val_loss - 1e-4:
            best_val_loss = val_loss
            best_epoch = epoch
            best_state = copy.deepcopy(model.state_dict())
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                print(
                    f"Early stopping acionado na época {epoch} (melhor época: {best_epoch}, "
                    f"val_loss={best_val_loss:.4f}).",
                    flush=True,
                )
                break

    train_seconds = round(time.time() - t0, 2)
    model.load_state_dict(best_state)

    test_metrics, y_true, y_pred, y_prob, image_ids = evaluate_on_loader(model, test_loader, device)
    print(f"Métricas no Teste ({model_name}): {json.dumps(test_metrics)}", flush=True)

    return TrainResult(
        model_name=model_name,
        architecture=architecture,
        model=model,
        history=history,
        best_epoch=best_epoch,
        best_val_loss=round(best_val_loss, 4),
        train_seconds=train_seconds,
        total_params=total_params,
        trainable_params=trainable_params,
        test_metrics=test_metrics,
        y_true=y_true,
        y_pred=y_pred,
        y_prob=y_prob,
        image_ids=image_ids,
    )


def plot_training_curves(results: List[TrainResult], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")

    fig, axes = plt.subplots(2, 2, figsize=(13, 8.2), dpi=150)
    colors = ["#2A9D8F", "#E76F51"]

    for col_idx, res in enumerate(results):
        epochs = list(range(1, len(res.history["train_loss"]) + 1))

        # Loss
        ax_loss = axes[0, col_idx]
        ax_loss.plot(epochs, res.history["train_loss"], marker="o", label="Treino", color=colors[0], lw=2)
        ax_loss.plot(epochs, res.history["val_loss"], marker="s", label="Validação", color=colors[1], lw=2)
        ax_loss.axvline(res.best_epoch, color="#264653", linestyle="--", alpha=0.7, label=f"Melhor época ({res.best_epoch})")
        ax_loss.set_title(f"{res.model_name} — Loss", fontsize=11, fontweight="bold")
        ax_loss.set_xlabel("Época")
        ax_loss.set_ylabel("Cross-Entropy Loss")
        ax_loss.legend(fontsize=9)

        # Acurácia
        ax_acc = axes[1, col_idx]
        ax_acc.plot(epochs, res.history["train_acc"], marker="o", label="Treino", color=colors[0], lw=2)
        ax_acc.plot(epochs, res.history["val_acc"], marker="s", label="Validação", color=colors[1], lw=2)
        ax_acc.axvline(res.best_epoch, color="#264653", linestyle="--", alpha=0.7, label=f"Melhor época ({res.best_epoch})")
        ax_acc.set_title(f"{res.model_name} — Acurácia", fontsize=11, fontweight="bold")
        ax_acc.set_xlabel("Época")
        ax_acc.set_ylabel("Acurácia")
        ax_acc.set_ylim(0.4, 1.02)
        ax_acc.legend(fontsize=9)

    fig.suptitle(
        "CardioIA Fase 4 — Curvas de Treinamento e Validação (CNN do Zero vs. ResNet18)",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def plot_confusion_matrices(results: List[TrainResult], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="white")

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=150)
    labels = ["Normal", "Cardiomegalia"]

    for idx, res in enumerate(results):
        cm = np.array(res.test_metrics["confusion_matrix"])
        sns.heatmap(
            cm,
            annot=True,
            fmt="d",
            cmap="Blues" if idx == 0 else "Greens",
            xticklabels=labels,
            yticklabels=labels,
            cbar=False,
            annot_kws={"size": 13, "weight": "bold"},
            ax=axes[idx],
        )
        acc = res.test_metrics["accuracy"]
        f1 = res.test_metrics["f1_score"]
        axes[idx].set_title(
            f"{res.model_name}\nAcurácia={acc:.1%} | F1={f1:.1%}",
            fontsize=11,
            fontweight="bold",
        )
        axes[idx].set_xlabel("Classe Prevista")
        axes[idx].set_ylabel("Classe Real")

    fig.suptitle(
        "CardioIA Fase 4 — Matrizes de Confusão no Conjunto de Teste (210 imagens)",
        fontsize=13,
        fontweight="bold",
        y=1.02,
    )
    plt.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def plot_metrics_and_roc(results: List[TrainResult], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=150)

    # Subplot 1: Barras comparativas de métricas
    metric_keys = ["accuracy", "precision", "recall", "f1_score", "roc_auc"]
    metric_labels = ["Acurácia", "Precisão", "Recall", "F1-Score", "ROC-AUC"]
    rows = []
    for res in results:
        for k, lbl in zip(metric_keys, metric_labels):
            rows.append({"Métrica": lbl, "Valor": res.test_metrics[k], "Modelo": res.model_name})
    comp_df = pd.DataFrame(rows)

    palette = {results[0].model_name: "#457B9D", results[1].model_name: "#2A9D8F"}
    sns.barplot(
        data=comp_df,
        x="Métrica",
        y="Valor",
        hue="Modelo",
        palette=palette,
        ax=axes[0],
    )
    for container in axes[0].containers:
        axes[0].bar_label(container, fmt="%.2f", padding=3, fontsize=8.5, fontweight="bold")
    axes[0].set_ylim(0.0, 1.12)
    axes[0].set_title("Comparação de Métricas no Teste (210 imagens)", fontsize=11, fontweight="bold")
    axes[0].set_ylabel("Score")
    axes[0].legend(title="Abordagem", loc="lower right")

    # Subplot 2: Curva ROC
    roc_colors = ["#457B9D", "#2A9D8F"]
    for idx, res in enumerate(results):
        fpr, tpr, _ = roc_curve(res.y_true, res.y_prob)
        auc_val = res.test_metrics["roc_auc"]
        axes[1].plot(
            fpr,
            tpr,
            color=roc_colors[idx],
            lw=2.4,
            label=f"{res.model_name} (AUC = {auc_val:.3f})",
        )
    axes[1].plot([0, 1], [0, 1], color="#6C757D", linestyle="--", lw=1.3, label="Aleatório (AUC = 0.500)")
    axes[1].set_xlim(0.0, 1.0)
    axes[1].set_ylim(0.0, 1.02)
    axes[1].set_xlabel("Taxa de Falsos Positivos (FPR)")
    axes[1].set_ylabel("Taxa de Verdadeiros Positivos (TPR / Recall)")
    axes[1].set_title("Curva ROC — Conjunto de Teste", fontsize=11, fontweight="bold")
    axes[1].legend(loc="lower right", fontsize=9.5)

    fig.suptitle(
        "CardioIA Fase 4 — Avaliação Comparativa: CNN do Zero vs. ResNet18 (Transfer Learning)",
        fontsize=13,
        fontweight="bold",
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def run_training_and_evaluation(
    project_root: Optional[Path] = None,
    batch_size: int = 32,
    cnn_epochs: int = 12,
    resnet_epochs: int = 8,
    seed: int = DEFAULT_SEED,
) -> Dict[str, object]:
    """Executa o treinamento e avaliação completos das duas abordagens."""
    set_seed(seed)
    root = project_root or Path(__file__).resolve().parents[1]
    metadata_path = root / "data" / "processed" / "metadata.csv"
    if not metadata_path.exists():
        raise FileNotFoundError(
            f"Manifesto não encontrado em {metadata_path}. Execute src/preprocessing.py primeiro."
        )

    metadata_df = pd.read_csv(metadata_path)
    tfms = get_transforms(image_size=IMAGE_SIZE, use_clahe=False)

    train_df = metadata_df[metadata_df["split"] == "train"].reset_index(drop=True)
    val_df = metadata_df[metadata_df["split"] == "val"].reset_index(drop=True)
    test_df = metadata_df[metadata_df["split"] == "test"].reset_index(drop=True)

    train_loader = DataLoader(
        CardioImageDataset(train_df, root, transform=tfms["train"]),
        batch_size=batch_size,
        shuffle=True,
        num_workers=0,
    )
    val_loader = DataLoader(
        CardioImageDataset(val_df, root, transform=tfms["val"]),
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
    )
    test_loader = DataLoader(
        CardioImageDataset(test_df, root, transform=tfms["test"]),
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
    )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Dispositivo de treinamento: {device}", flush=True)

    # Abordagem 1: CNN Simples do Zero
    set_seed(seed)
    cnn_model = SimpleCardioCNN(num_classes=2, dropout=0.35).to(device)
    cnn_optimizer = torch.optim.Adam(cnn_model.parameters(), lr=1e-3, weight_decay=1e-4)
    cnn_res = train_single_model(
        model_name="CNN Simples (Do Zero)",
        architecture="simple_cardio_cnn",
        model=cnn_model,
        train_loader=train_loader,
        val_loader=val_loader,
        test_loader=test_loader,
        optimizer=cnn_optimizer,
        device=device,
        max_epochs=cnn_epochs,
        patience=4,
    )

    # Abordagem 2: Transfer Learning (ResNet18)
    set_seed(seed)
    resnet_model = build_resnet18_transfer(
        num_classes=2, pretrained=True, unfreeze_layer4=True, dropout=0.30
    ).to(device)
    resnet_optimizer = torch.optim.AdamW(
        [
            {"params": resnet_model.layer4.parameters(), "lr": 1e-4},
            {"params": resnet_model.fc.parameters(), "lr": 5e-4},
        ],
        weight_decay=1e-4,
    )
    resnet_res = train_single_model(
        model_name="ResNet18 (Transfer Learning)",
        architecture="resnet18_transfer",
        model=resnet_model,
        train_loader=train_loader,
        val_loader=val_loader,
        test_loader=test_loader,
        optimizer=resnet_optimizer,
        device=device,
        max_epochs=resnet_epochs,
        patience=3,
    )

    results = [cnn_res, resnet_res]

    # Seleciona o melhor modelo pelo F1-Score no teste (desempate por ROC-AUC)
    best_res = max(
        results,
        key=lambda r: (r.test_metrics["f1_score"], r.test_metrics["roc_auc"]),
    )

    # Salva artefatos do melhor modelo
    artifacts_dir = root / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    best_ckpt_path = artifacts_dir / "best_model.pth"
    torch.save(
        {
            "model_name": best_res.model_name,
            "architecture": best_res.architecture,
            "image_size": IMAGE_SIZE,
            "class_names": {0: "normal", 1: "cardiomegalia"},
            "state_dict": best_res.model.cpu().state_dict(),
        },
        best_ckpt_path,
    )
    ckpt_mb = round(best_ckpt_path.stat().st_size / (1024 * 1024), 2)

    model_metadata = {
        "best_model_name": best_res.model_name,
        "architecture": best_res.architecture,
        "image_size": IMAGE_SIZE,
        "checkpoint_file": "artifacts/best_model.pth",
        "checkpoint_size_mb": ckpt_mb,
        "seed": seed,
        "batch_size": batch_size,
        "best_epoch": best_res.best_epoch,
        "best_val_loss": best_res.best_val_loss,
        "train_seconds": best_res.train_seconds,
        "total_params": best_res.total_params,
        "trainable_params": best_res.trainable_params,
        "test_metrics": best_res.test_metrics,
    }
    (artifacts_dir / "model_metadata.json").write_text(
        json.dumps(model_metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # Salva evidências de métricas (JSON + CSV) e predições individuais no teste
    evidencias_dir = root / "evidencias"
    evidencias_dir.mkdir(parents=True, exist_ok=True)

    comparison_payload = {
        "dataset": "ChestMNIST (NIH ChestX-ray14) — 224x224 RGB",
        "splits": {"train": len(train_df), "val": len(val_df), "test": len(test_df)},
        "device": str(device),
        "best_model": best_res.model_name,
        "models": [
            {
                "model_name": r.model_name,
                "architecture": r.architecture,
                "best_epoch": r.best_epoch,
                "best_val_loss": r.best_val_loss,
                "train_seconds": r.train_seconds,
                "total_params": r.total_params,
                "trainable_params": r.trainable_params,
                "history": r.history,
                "test_metrics": r.test_metrics,
            }
            for r in results
        ],
    }
    (evidencias_dir / "metrics_comparison.json").write_text(
        json.dumps(comparison_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    csv_rows = [
        {
            "Modelo": r.model_name,
            "Arquitetura": r.architecture,
            "Acuracia": r.test_metrics["accuracy"],
            "Precisao": r.test_metrics["precision"],
            "Recall": r.test_metrics["recall"],
            "F1_Score": r.test_metrics["f1_score"],
            "ROC_AUC": r.test_metrics["roc_auc"],
            "Melhor_Epoca": r.best_epoch,
            "Tempo_Treino_s": r.train_seconds,
            "Params_Total": r.total_params,
            "Params_Treinaveis": r.trainable_params,
        }
        for r in results
    ]
    pd.DataFrame(csv_rows).to_csv(
        evidencias_dir / "metrics_comparison.csv", index=False, encoding="utf-8"
    )

    # Salva predições do melhor modelo no teste para análise de acertos e erros no Notebook 2
    pred_df = test_df[["image_id", "filepath", "label", "class_name"]].copy()
    pred_df["pred_label"] = best_res.y_pred
    pred_df["pred_class"] = pred_df["pred_label"].map({0: "normal", 1: "cardiomegalia"})
    pred_df["prob_cardiomegalia"] = np.round(best_res.y_prob, 4)
    pred_df["correct"] = pred_df["label"] == pred_df["pred_label"]
    pred_df.to_csv(evidencias_dir / "test_predictions.csv", index=False, encoding="utf-8")

    # Gera os 3 gráficos obrigatórios de avaliação
    plot_training_curves(results, evidencias_dir / "curvas_treinamento.png")
    plot_confusion_matrices(results, evidencias_dir / "matrizes_confusao.png")
    plot_metrics_and_roc(results, evidencias_dir / "comparacao_metricas_e_roc.png")

    print(
        f"\n✅ Melhor modelo salvo em {best_ckpt_path} ({ckpt_mb} MB): {best_res.model_name}",
        flush=True,
    )
    return comparison_payload


if __name__ == "__main__":
    run_training_and_evaluation()
