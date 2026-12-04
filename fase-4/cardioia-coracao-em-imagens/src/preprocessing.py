"""Pipeline de preparação e pré-processamento de imagens médicas — CardioIA Fase 4.

Utiliza o dataset público ChestMNIST (size=224), derivado do NIH ChestX-ray14,
extraindo um subconjunto balanceado e estratificado para classificação binária:
- Classe 0 (`normal`): radiografias sem achados patológicos (`No Finding`).
- Classe 1 (`cardiomegalia`): radiografias com achado positivo de Cardiomegalia.

Preserva rigorosamente a separação oficial de splits (`train`, `val`, `test`)
do ChestMNIST/NIH para garantir ausência de vazamento de dados (zero data leakage).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import matplotlib
import numpy as np
import pandas as pd
from PIL import Image

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from torchvision import transforms

# Constantes de padronização compatíveis com CNN própria e modelos ImageNet (ResNet, VGG16)
IMAGE_SIZE: int = 224
IMAGENET_MEAN: Tuple[float, float, float] = (0.485, 0.456, 0.406)
IMAGENET_STD: Tuple[float, float, float] = (0.229, 0.224, 0.225)
CLASS_NAMES: Dict[int, str] = {0: "normal", 1: "cardiomegalia"}
DEFAULT_SEED: int = 42

# Alvo padrão: 1.400 imagens balanceadas (70% train / 15% val / 15% test)
DEFAULT_SPLIT_TARGETS_PER_CLASS: Dict[str, int] = {
    "train": 490,  # 980 total (70.0%)
    "val": 105,    # 210 total (15.0%)
    "test": 105,   # 210 total (15.0%)
}


@dataclass(frozen=True)
class PreprocessingConfig:
    """Configuração reproduzível do pipeline de pré-processamento."""

    project_root: Path
    image_size: int = IMAGE_SIZE
    seed: int = DEFAULT_SEED
    use_clahe_export: bool = False
    clahe_clip_limit: float = 2.0
    clahe_tile_grid_size: Tuple[int, int] = (8, 8)
    split_targets_per_class: Optional[Dict[str, int]] = None

    @property
    def raw_dir(self) -> Path:
        return self.project_root / "data" / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.project_root / "data" / "processed"

    @property
    def evidencias_dir(self) -> Path:
        return self.project_root / "evidencias"

    @property
    def targets(self) -> Dict[str, int]:
        return self.split_targets_per_class or DEFAULT_SPLIT_TARGETS_PER_CLASS


def ensure_rgb_224(image: Image.Image | np.ndarray, size: int = IMAGE_SIZE) -> Image.Image:
    """Garante imagem PIL em formato RGB (3 canais) e dimensão padronizada (224x224)."""
    if isinstance(image, np.ndarray):
        arr = image
        if arr.dtype != np.uint8:
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        pil_img = Image.fromarray(arr)
    else:
        pil_img = image

    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")

    if pil_img.size != (size, size):
        pil_img = pil_img.resize((size, size), Image.Resampling.BILINEAR)

    return pil_img


def apply_clahe(
    image: Image.Image | np.ndarray,
    clip_limit: float = 2.0,
    tile_grid_size: Tuple[int, int] = (8, 8),
) -> Image.Image:
    """Aplica realce adaptativo de contraste local (CLAHE) preservando 3 canais RGB."""
    pil_rgb = ensure_rgb_224(image)
    gray = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)
    enhanced_gray = clahe.apply(gray)
    enhanced_rgb = cv2.cvtColor(enhanced_gray, cv2.COLOR_GRAY2RGB)
    return Image.fromarray(enhanced_rgb)


class CLAHETransform:
    """Transformação PyTorch opcional para aplicar CLAHE em radiografias torácicas."""

    def __init__(self, clip_limit: float = 2.0, tile_grid_size: Tuple[int, int] = (8, 8)) -> None:
        self.clip_limit = clip_limit
        self.tile_grid_size = tile_grid_size

    def __call__(self, img: Image.Image) -> Image.Image:
        return apply_clahe(img, clip_limit=self.clip_limit, tile_grid_size=self.tile_grid_size)


def normalize_0_1(image: Image.Image | np.ndarray) -> np.ndarray:
    """Converte imagem RGB para float32 escalado no intervalo [0, 1]."""
    arr = np.asarray(ensure_rgb_224(image), dtype=np.float32)
    return arr / 255.0


def normalize_imagenet(image: Image.Image | np.ndarray) -> np.ndarray:
    """Normaliza imagem RGB [0, 1] com média e desvio padrão do ImageNet."""
    arr = normalize_0_1(image)
    mean = np.array(IMAGENET_MEAN, dtype=np.float32).reshape(1, 1, 3)
    std = np.array(IMAGENET_STD, dtype=np.float32).reshape(1, 1, 3)
    return (arr - mean) / std


def get_transforms(
    image_size: int = IMAGE_SIZE,
    use_clahe: bool = False,
) -> Dict[str, transforms.Compose]:
    """Retorna pipelines torchvision para treino, validação e teste.

    Nota clínica:
    Data Augmentation é aplicado SOMENTE no conjunto de treino, com rotação leve (±7°)
    e ajuste sutil de brilho/contraste. Flip horizontal (espelhamento) é intencionalmente
    EVITADO porque a anatomia cardíaca é assimétrica (o coração projeta-se majoritariamente
    para o hemitórax esquerdo; espelhar a radiografia simularia dextrocardia).
    """
    base_prefix: List[object] = [
        transforms.Lambda(lambda img: img.convert("RGB")),
        transforms.Resize((image_size, image_size)),
    ]
    if use_clahe:
        base_prefix.append(CLAHETransform())

    train_augment: List[object] = [
        transforms.RandomRotation(degrees=7),
        transforms.ColorJitter(brightness=0.10, contrast=0.10),
    ]

    tensor_norm: List[object] = [
        transforms.ToTensor(),  # Converte para [0, 1] em formato (C, H, W)
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ]

    eval_compose = transforms.Compose(base_prefix + tensor_norm)
    train_compose = transforms.Compose(base_prefix + train_augment + tensor_norm)

    return {
        "train": train_compose,
        "val": eval_compose,
        "test": eval_compose,
    }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _get_cardiomegaly_index() -> int:
    from medmnist import INFO

    labels_map: Dict[str, str] = INFO["chestmnist"]["label"]
    for idx_str, name in labels_map.items():
        if name.strip().lower() == "cardiomegaly":
            return int(idx_str)
    raise ValueError(f"Label 'cardiomegaly' não encontrada em ChestMNIST: {labels_map}")


def _load_chestmnist_split(split: str, raw_dir: Path, size: int = IMAGE_SIZE):
    from medmnist import ChestMNIST

    raw_dir.mkdir(parents=True, exist_ok=True)
    home_medmnist = Path.home() / ".medmnist"
    # Prioriza cache local já baixado (size=224 ou fallback size=64) em data/raw ou ~/.medmnist
    for candidate_size in (size, 64):
        fname = f"chestmnist_{candidate_size}.npz"
        for candidate_root in (raw_dir, home_medmnist):
            if (candidate_root / fname).exists():
                return ChestMNIST(
                    split=split,
                    download=False,
                    root=str(candidate_root),
                    size=candidate_size,
                )
    return ChestMNIST(split=split, download=True, root=str(raw_dir), size=size)


def build_processed_dataset(config: PreprocessingConfig) -> pd.DataFrame:
    """Extrai subconjunto balanceado do ChestMNIST (224x224) e exporta PNGs + metadata.csv."""
    rng = np.random.default_rng(config.seed)
    cardiomegaly_idx = _get_cardiomegaly_index()

    # Limpa diretórios de saída antigos para garantir reprodutibilidade exata
    for split in ("train", "val", "test"):
        for class_name in CLASS_NAMES.values():
            out_dir = config.processed_dir / split / class_name
            out_dir.mkdir(parents=True, exist_ok=True)
            for old_file in out_dir.glob("*.png"):
                old_file.unlink()

    records: List[Dict[str, object]] = []
    seen_hashes_global: set[str] = set()

    for split in ("train", "val", "test"):
        dataset = _load_chestmnist_split(split=split, raw_dir=config.raw_dir, size=config.image_size)
        imgs = dataset.imgs      # shape: (N, 224, 224) uint8
        labels = dataset.labels  # shape: (N, 14) binary multi-label

        # Classe 0 (normal): nenhum achado patológico (soma dos 14 rótulos == 0)
        normal_indices = np.where(labels.sum(axis=1) == 0)[0]
        # Classe 1 (cardiomegalia): rótulo Cardiomegaly positivo
        cardio_indices = np.where(labels[:, cardiomegaly_idx] == 1)[0]

        rng.shuffle(normal_indices)
        rng.shuffle(cardio_indices)

        target_per_class = config.targets[split]

        for label_id, candidate_indices in ((0, normal_indices), (1, cardio_indices)):
            class_name = CLASS_NAMES[label_id]
            out_dir = config.processed_dir / split / class_name
            selected_count = 0

            for orig_idx in candidate_indices:
                if selected_count >= target_per_class:
                    break

                pil_img = ensure_rgb_224(imgs[int(orig_idx)], size=config.image_size)
                if config.use_clahe_export:
                    pil_img = apply_clahe(
                        pil_img,
                        clip_limit=config.clahe_clip_limit,
                        tile_grid_size=config.clahe_tile_grid_size,
                    )

                img_hash = _sha256_bytes(pil_img.tobytes())
                if img_hash in seen_hashes_global:
                    # Evita duplicatas exatas de pixels entre splits ou dentro do mesmo split
                    continue
                seen_hashes_global.add(img_hash)

                selected_count += 1
                image_id = f"{split}_{class_name}_{selected_count:04d}"
                filename = f"{image_id}.png"
                filepath = out_dir / filename
                pil_img.save(filepath, format="PNG")

                rel_path = filepath.relative_to(config.project_root).as_posix()
                records.append(
                    {
                        "image_id": image_id,
                        "split": split,
                        "label": label_id,
                        "class_name": class_name,
                        "filepath": rel_path,
                        "chestmnist_split_index": int(orig_idx),
                        "width": pil_img.width,
                        "height": pil_img.height,
                        "channels": len(pil_img.getbands()),
                        "has_cardiomegaly": int(labels[int(orig_idx), cardiomegaly_idx]),
                        "num_findings": int(labels[int(orig_idx)].sum()),
                        "sha256": img_hash,
                    }
                )

            if selected_count < target_per_class:
                raise RuntimeError(
                    f"Split '{split}' classe '{class_name}' atingiu apenas {selected_count} "
                    f"de {target_per_class} imagens únicas solicitadas."
                )

    metadata_df = pd.DataFrame(records)
    config.processed_dir.mkdir(parents=True, exist_ok=True)
    metadata_path = config.processed_dir / "metadata.csv"
    metadata_df.to_csv(metadata_path, index=False, encoding="utf-8")

    # Salva resumo JSON para auditoria rápida
    summary = compute_split_summary(metadata_df)
    summary_path = config.processed_dir / "preprocessing_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return metadata_df


def compute_split_summary(metadata_df: pd.DataFrame) -> Dict[str, object]:
    """Calcula estatísticas de contagem, proporção e verificação de vazamento."""
    total = int(len(metadata_df))
    by_split: Dict[str, Dict[str, object]] = {}
    for split in ("train", "val", "test"):
        sub = metadata_df[metadata_df["split"] == split]
        n_total = int(len(sub))
        n_normal = int((sub["class_name"] == "normal").sum())
        n_cardio = int((sub["class_name"] == "cardiomegalia").sum())
        by_split[split] = {
            "total": n_total,
            "proportion_of_dataset": round(n_total / total, 4) if total else 0.0,
            "normal": n_normal,
            "cardiomegalia": n_cardio,
            "balance_ratio": round(n_cardio / n_total, 4) if n_total else 0.0,
        }

    leakage_check = validate_no_leakage(metadata_df)
    return {
        "dataset": "ChestMNIST (NIH ChestX-ray14) — size=224",
        "image_size": IMAGE_SIZE,
        "channels": 3,
        "total_images": total,
        "splits": by_split,
        "leakage_check": leakage_check,
    }


def validate_no_leakage(metadata_df: pd.DataFrame) -> Dict[str, object]:
    """Verifica ausência de vazamento entre splits por caminho e hash SHA-256."""
    split_hashes = {
        split: set(metadata_df.loc[metadata_df["split"] == split, "sha256"])
        for split in ("train", "val", "test")
    }
    overlap_train_val = len(split_hashes["train"] & split_hashes["val"])
    overlap_train_test = len(split_hashes["train"] & split_hashes["test"])
    overlap_val_test = len(split_hashes["val"] & split_hashes["test"])
    unique_hashes = int(metadata_df["sha256"].nunique())
    total_rows = int(len(metadata_df))

    passed = (
        overlap_train_val == 0
        and overlap_train_test == 0
        and overlap_val_test == 0
        and unique_hashes == total_rows
    )
    return {
        "passed": passed,
        "total_images": total_rows,
        "unique_sha256": unique_hashes,
        "overlap_train_val": overlap_train_val,
        "overlap_train_test": overlap_train_test,
        "overlap_val_test": overlap_val_test,
    }


def generate_distribution_plot(metadata_df: pd.DataFrame, output_path: Path) -> Path:
    """Gera gráfico da distribuição de classes por split (train, val, test)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")

    split_order = ["train", "val", "test"]
    split_labels = {
        "train": "Treino (70%)",
        "val": "Validação (15%)",
        "test": "Teste (15%)",
    }
    plot_df = (
        metadata_df.groupby(["split", "class_name"], as_index=False)
        .size()
        .rename(columns={"size": "count"})
    )
    plot_df["split_label"] = plot_df["split"].map(split_labels)

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=150)
    palette = {"normal": "#2A9D8F", "cardiomegalia": "#E76F51"}
    sns.barplot(
        data=plot_df,
        x="split_label",
        y="count",
        hue="class_name",
        order=[split_labels[s] for s in split_order],
        hue_order=["normal", "cardiomegalia"],
        palette=palette,
        ax=ax,
    )

    for container in ax.containers:
        ax.bar_label(container, fmt="%d", padding=3, fontsize=10, fontweight="bold")

    total = len(metadata_df)
    ax.set_title(
        f"CardioIA Fase 4 — Distribuição Balanceada por Split (Total: {total} imagens 224×224 RGB)",
        fontsize=12,
        fontweight="bold",
        pad=14,
    )
    ax.set_xlabel("Partição Oficial (ChestMNIST / NIH ChestX-ray14)", fontsize=10)
    ax.set_ylabel("Quantidade de Imagens", fontsize=10)
    ax.set_ylim(0, plot_df["count"].max() * 1.18)
    handles, _ = ax.get_legend_handles_labels()
    ax.legend(handles, ["Normal (No Finding)", "Cardiomegalia"], title="Classe")

    plt.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def generate_preprocessing_samples_plot(
    metadata_df: pd.DataFrame,
    project_root: Path,
    output_path: Path,
) -> Path:
    """Gera grade comparando Original, CLAHE, Normalizada ImageNet e Histograma de Intensidade."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="white")

    normal_row = metadata_df[
        (metadata_df["split"] == "train") & (metadata_df["class_name"] == "normal")
    ].iloc[0]
    cardio_row = metadata_df[
        (metadata_df["split"] == "train") & (metadata_df["class_name"] == "cardiomegalia")
    ].iloc[0]

    samples = [
        ("Normal (No Finding)", normal_row, "#2A9D8F"),
        ("Cardiomegalia (Positivo)", cardio_row, "#E76F51"),
    ]

    fig, axes = plt.subplots(2, 4, figsize=(15.5, 7.6), dpi=150)

    for row_idx, (title, row, color) in enumerate(samples):
        img_path = project_root / str(row["filepath"])
        orig_pil = ensure_rgb_224(Image.open(img_path))
        clahe_pil = apply_clahe(orig_pil)
        norm_01 = normalize_0_1(orig_pil)
        norm_imagenet = normalize_imagenet(orig_pil)

        # Para exibição visual da imagem padronizada ImageNet (z-score), reescala min-max apenas para plot
        im_vis = (norm_imagenet - norm_imagenet.min()) / (
            norm_imagenet.max() - norm_imagenet.min() + 1e-8
        )

        # Coluna 0: Original 224x224 RGB
        axes[row_idx, 0].imshow(orig_pil)
        axes[row_idx, 0].set_title(f"{title}\nOriginal 224×224 RGB", fontsize=10, fontweight="bold")
        axes[row_idx, 0].axis("off")

        # Coluna 1: Realce de Contraste (CLAHE)
        axes[row_idx, 1].imshow(clahe_pil)
        axes[row_idx, 1].set_title("Realce de Contraste\n(CLAHE clip=2.0, 8×8)", fontsize=10)
        axes[row_idx, 1].axis("off")

        # Coluna 2: Padronizada ImageNet
        axes[row_idx, 2].imshow(im_vis)
        axes[row_idx, 2].set_title(
            f"Normalizada ImageNet\nμ={norm_imagenet.mean():.2f}, σ={norm_imagenet.std():.2f}",
            fontsize=10,
        )
        axes[row_idx, 2].axis("off")

        # Coluna 3: Histograma de Intensidade [0, 1] (Original vs CLAHE)
        ax_hist = axes[row_idx, 3]
        orig_vals = norm_01[:, :, 0].ravel()
        clahe_vals = normalize_0_1(clahe_pil)[:, :, 0].ravel()
        ax_hist.hist(
            orig_vals,
            bins=40,
            range=(0.0, 1.0),
            alpha=0.55,
            color=color,
            label="Original [0, 1]",
            density=True,
        )
        ax_hist.hist(
            clahe_vals,
            bins=40,
            range=(0.0, 1.0),
            alpha=0.45,
            color="#264653",
            histtype="step",
            linewidth=1.8,
            label="CLAHE [0, 1]",
            density=True,
        )
        ax_hist.set_title("Histograma de Intensidade\n(Escala Normalizada [0, 1])", fontsize=10)
        ax_hist.set_xlabel("Intensidade de Pixel")
        ax_hist.set_ylabel("Densidade")
        ax_hist.grid(True, linestyle="--", alpha=0.35)
        ax_hist.legend(fontsize=8, loc="upper right")

    fig.suptitle(
        "CardioIA Fase 4 — Comparação Visual de Pré-processamento (Normal vs. Cardiomegalia)",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def run_preprocessing_pipeline(
    project_root: Optional[Path] = None,
    force_rebuild: bool = False,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Executa o pipeline de pré-processamento e geração de evidências visuais.

    Se `data/processed/metadata.csv` e todas as imagens processadas já existirem
    localmente (versionadas no repositório) e `force_rebuild=False`, reutiliza os
    arquivos locais sem acionar novo download do ChestMNIST/Zenodo.
    """
    root = project_root or Path(__file__).resolve().parents[1]
    config = PreprocessingConfig(project_root=root)
    metadata_path = config.processed_dir / "metadata.csv"

    if not force_rebuild and metadata_path.exists():
        existing_df = pd.read_csv(metadata_path)
        all_exist = len(existing_df) > 0 and all(
            (root / str(p)).exists() for p in existing_df["filepath"]
        )
        if all_exist:
            summary = compute_split_summary(existing_df)
            dist_path = config.evidencias_dir / "distribuicao_splits.png"
            samples_path = config.evidencias_dir / "amostras_preprocessamento.png"
            if not dist_path.exists():
                generate_distribution_plot(existing_df, dist_path)
            if not samples_path.exists():
                generate_preprocessing_samples_plot(existing_df, root, samples_path)
            return existing_df, summary

    metadata_df = build_processed_dataset(config)
    summary = compute_split_summary(metadata_df)

    generate_distribution_plot(
        metadata_df=metadata_df,
        output_path=config.evidencias_dir / "distribuicao_splits.png",
    )
    generate_preprocessing_samples_plot(
        metadata_df=metadata_df,
        project_root=root,
        output_path=config.evidencias_dir / "amostras_preprocessamento.png",
    )
    return metadata_df, summary


if __name__ == "__main__":
    df, res = run_preprocessing_pipeline()
    print("=== CardioIA Fase 4 — Pipeline de Pré-processamento Concluído ===")
    print(json.dumps(res, indent=2, ensure_ascii=False))
