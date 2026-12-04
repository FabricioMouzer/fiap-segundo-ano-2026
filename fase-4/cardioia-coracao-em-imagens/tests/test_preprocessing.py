"""Testes unitários do pipeline de pré-processamento — CardioIA Fase 4."""

from __future__ import annotations

import numpy as np
import pandas as pd
from PIL import Image
from torchvision import transforms

from src.preprocessing import (
    IMAGE_SIZE,
    apply_clahe,
    ensure_rgb_224,
    get_transforms,
    normalize_0_1,
    normalize_imagenet,
    validate_no_leakage,
)


def test_ensure_rgb_224_converts_grayscale_and_resizes() -> None:
    gray = Image.fromarray(np.full((128, 128), 120, dtype=np.uint8), mode="L")
    rgb = ensure_rgb_224(gray)
    assert rgb.mode == "RGB"
    assert rgb.size == (IMAGE_SIZE, IMAGE_SIZE)


def test_apply_clahe_preserves_shape_and_rgb() -> None:
    rng = np.random.default_rng(42)
    arr = rng.integers(0, 256, size=(224, 224, 3), dtype=np.uint8)
    out = apply_clahe(arr)
    assert out.mode == "RGB"
    assert out.size == (IMAGE_SIZE, IMAGE_SIZE)


def test_normalizations_ranges() -> None:
    arr = np.full((224, 224, 3), 255, dtype=np.uint8)
    norm01 = normalize_0_1(arr)
    assert norm01.dtype == np.float32
    assert np.isclose(norm01.min(), 1.0)
    assert np.isclose(norm01.max(), 1.0)

    norm_im = normalize_imagenet(arr)
    assert norm_im.dtype == np.float32
    assert norm_im.shape == (224, 224, 3)
    assert norm_im.max() > 2.0  # (1 - 0.406) / 0.225 ≈ 2.64


def test_get_transforms_forbids_horizontal_flip() -> None:
    tfms = get_transforms()
    train_types = [type(t) for t in tfms["train"].transforms]
    assert transforms.RandomHorizontalFlip not in train_types
    assert transforms.RandomRotation in train_types
    assert transforms.ColorJitter in train_types

    val_types = [type(t) for t in tfms["val"].transforms]
    assert transforms.RandomRotation not in val_types
    assert transforms.ColorJitter not in val_types


def test_validate_no_leakage_detects_overlap() -> None:
    df_clean = pd.DataFrame(
        {
            "split": ["train", "val", "test"],
            "sha256": ["aaa", "bbb", "ccc"],
        }
    )
    assert validate_no_leakage(df_clean)["passed"] is True

    df_leaky = pd.DataFrame(
        {
            "split": ["train", "val", "test"],
            "sha256": ["aaa", "aaa", "ccc"],
        }
    )
    res = validate_no_leakage(df_leaky)
    assert res["passed"] is False
    assert res["overlap_train_val"] == 1
