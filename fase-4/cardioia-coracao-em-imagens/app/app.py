"""Protótipo Web Flask — Assistente Cardiológico Virtual (CardioIA Fase 4).

Carrega `artifacts/best_model.pth` em CPU e permite:
- Upload de radiografia de tórax (.png / .jpg / .jpeg);
- Seleção rápida de amostras prontas do conjunto de teste (`data/processed/test/`);
- Visualização da imagem, classe prevista, confiança (%) e aviso ético destacado.
"""

from __future__ import annotations

import base64
import io
import sys
from pathlib import Path
from typing import Dict, List, Optional

from flask import Flask, render_template, request
from PIL import Image, UnidentifiedImageError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.models import load_best_model, predict_pil_image

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}


def _get_demo_samples(project_root: Path) -> List[Dict[str, str]]:
    """Seleciona 2 amostras de Cardiomegalia e 2 Normais do conjunto de teste."""
    test_dir = project_root / "data" / "processed" / "test"
    samples: List[Dict[str, str]] = []
    for class_key, label_pt in (("cardiomegalia", "Cardiomegalia"), ("normal", "Normal")):
        folder = test_dir / class_key
        if folder.exists():
            for idx, img_path in enumerate(sorted(folder.glob("*.png"))[:2], start=1):
                samples.append(
                    {
                        "id": f"{class_key}_{idx}",
                        "label": f"Amostra {label_pt} #{idx}",
                        "true_class": label_pt,
                        "rel_path": img_path.relative_to(project_root).as_posix(),
                    }
                )
    return samples


def _pil_to_data_uri(pil_img: Image.Image) -> str:
    buf = io.BytesIO()
    pil_img.convert("RGB").save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def create_app(project_root: Optional[Path] = None) -> Flask:
    root = project_root or PROJECT_ROOT
    app = Flask(
        __name__,
        template_folder=str(root / "app" / "templates"),
    )
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB

    model, model_meta = load_best_model(root / "artifacts", device="cpu")
    demo_samples = _get_demo_samples(root)
    samples_by_id = {s["id"]: s for s in demo_samples}

    @app.route("/", methods=["GET"])
    def index():
        return render_template(
            "index.html",
            samples=demo_samples,
            model_meta=model_meta,
            result=None,
            error=None,
        )

    @app.route("/predict", methods=["POST"])
    def predict():
        sample_id = request.form.get("sample_id", "").strip()
        pil_img: Optional[Image.Image] = None
        source_name = ""
        ground_truth: Optional[str] = None

        if sample_id:
            sample = samples_by_id.get(sample_id)
            if not sample:
                return (
                    render_template(
                        "index.html",
                        samples=demo_samples,
                        model_meta=model_meta,
                        result=None,
                        error="Amostra de demonstração inválida.",
                    ),
                    400,
                )
            img_path = root / sample["rel_path"]
            pil_img = Image.open(img_path).convert("RGB")
            source_name = f"{sample['label']} ({img_path.name})"
            ground_truth = sample["true_class"]
        else:
            file = request.files.get("image")
            if file is None or not file.filename or file.filename.strip() == "":
                return (
                    render_template(
                        "index.html",
                        samples=demo_samples,
                        model_meta=model_meta,
                        result=None,
                        error="Nenhum arquivo selecionado. Envie uma radiografia (.png ou .jpg) ou escolha uma amostra pronta.",
                    ),
                    400,
                )

            ext = Path(file.filename).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                return (
                    render_template(
                        "index.html",
                        samples=demo_samples,
                        model_meta=model_meta,
                        result=None,
                        error=f"Formato '{ext}' não suportado. Utilize arquivos .png, .jpg ou .jpeg.",
                    ),
                    400,
                )

            raw_bytes = file.read()
            if not raw_bytes:
                return (
                    render_template(
                        "index.html",
                        samples=demo_samples,
                        model_meta=model_meta,
                        result=None,
                        error="O arquivo enviado está vazio. Selecione uma imagem válida.",
                    ),
                    400,
                )

            try:
                pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            except (UnidentifiedImageError, OSError):
                return (
                    render_template(
                        "index.html",
                        samples=demo_samples,
                        model_meta=model_meta,
                        result=None,
                        error="Não foi possível decodificar a imagem enviada. Verifique se o arquivo é um PNG/JPG válido.",
                    ),
                    400,
                )
            source_name = file.filename

        prediction = predict_pil_image(model, pil_img, device="cpu")
        result = {
            **prediction,
            "confidence_pct": round(prediction["confidence"] * 100.0, 2),
            "prob_normal_pct": round(prediction["prob_normal"] * 100.0, 2),
            "prob_cardiomegalia_pct": round(prediction["prob_cardiomegalia"] * 100.0, 2),
            "image_data_uri": _pil_to_data_uri(pil_img),
            "source_name": source_name,
            "ground_truth": ground_truth,
            "model_name": model_meta.get("best_model_name", model_meta.get("architecture", "CNN")),
        }

        return render_template(
            "index.html",
            samples=demo_samples,
            model_meta=model_meta,
            result=result,
            error=None,
        )

    return app


if __name__ == "__main__":
    flask_app = create_app()
    flask_app.run(host="127.0.0.1", port=5000, debug=False)
