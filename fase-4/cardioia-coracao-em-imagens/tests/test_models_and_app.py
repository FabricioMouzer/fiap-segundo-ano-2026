"""Testes automatizados dos modelos CNN/ResNet18 e do protótipo Flask — CardioIA Fase 4."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
import torch
from PIL import Image

from app.app import create_app
from src.models import (
    SimpleCardioCNN,
    build_resnet18_transfer,
    load_best_model,
    predict_pil_image,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_simple_cnn_forward_shape() -> None:
    model = SimpleCardioCNN(num_classes=2)
    x = torch.randn(2, 3, 224, 224)
    out = model(x)
    assert out.shape == (2, 2)


def test_resnet18_transfer_forward_and_frozen_layers() -> None:
    model = build_resnet18_transfer(num_classes=2, pretrained=False, unfreeze_layer4=True)
    assert all(not p.requires_grad for p in model.layer1.parameters())
    assert all(p.requires_grad for p in model.layer4.parameters())
    assert all(p.requires_grad for p in model.fc.parameters())
    x = torch.randn(2, 3, 224, 224)
    out = model(x)
    assert out.shape == (2, 2)


def test_load_best_model_and_predict_test_image() -> None:
    model, meta = load_best_model(PROJECT_ROOT / "artifacts", device="cpu")
    assert "architecture" in meta
    test_img = next((PROJECT_ROOT / "data" / "processed" / "test" / "cardiomegalia").glob("*.png"))
    res = predict_pil_image(model, Image.open(test_img), device="cpu")
    assert res["predicted_class"] in ("normal", "cardiomegalia")
    assert 0.0 <= res["confidence"] <= 1.0
    assert pytest.approx(res["prob_normal"] + res["prob_cardiomegalia"], abs=1e-4) == 1.0


@pytest.fixture(scope="module")
def client():
    app = create_app(project_root=PROJECT_ROOT)
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_flask_get_index(client) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "CardioIA" in body
    assert "Aviso Ético e Acadêmico" in body


def test_flask_predict_with_uploaded_test_image(client) -> None:
    test_img = next((PROJECT_ROOT / "data" / "processed" / "test" / "normal").glob("*.png"))
    with test_img.open("rb") as f:
        resp = client.post(
            "/predict",
            data={"image": (f, test_img.name)},
            content_type="multipart/form-data",
        )
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Confiança do modelo" in body
    assert ("Normal" in body) or ("Suspeita de Cardiomegalia" in body)


def test_flask_predict_with_demo_sample_button(client) -> None:
    resp = client.post("/predict", data={"sample_id": "cardiomegalia_1"})
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Amostra Cardiomegalia #1" in body
    assert "Confiança do modelo" in body


def test_flask_predict_rejects_empty_and_invalid_extension(client) -> None:
    resp_empty = client.post("/predict", data={}, content_type="multipart/form-data")
    assert resp_empty.status_code == 400
    assert "Nenhum arquivo selecionado" in resp_empty.data.decode("utf-8")

    resp_bad_ext = client.post(
        "/predict",
        data={"image": (io.BytesIO(b"not-an-image"), "laudo.pdf")},
        content_type="multipart/form-data",
    )
    assert resp_bad_ext.status_code == 400
    assert "não suportado" in resp_bad_ext.data.decode("utf-8")
