"""Runs only when the model is there: python -m app.vision.download"""

import io
from pathlib import Path

import pytest
from PIL import Image

from app.categories import CATEGORIES
from app.vision.analyser import LABELS, ClipAnalyser, similarity

MODEL = Path(__file__).parents[1] / "data" / "models" / "clip-vision.onnx"
pytestmark = pytest.mark.skipif(not MODEL.exists(), reason="the image model is not downloaded")


def jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG")
    return out.getvalue()


def test_model_and_labels_fit_together():
    analyser = ClipAnalyser(MODEL)
    assert LABELS.exists() and set(analyser.names) == {*CATEGORIES, "other"}
    gradient = Image.linear_gradient("L").resize((640, 480)).convert("RGB")
    first, second = analyser.analyse(jpeg(gradient)), analyser.analyse(jpeg(gradient.resize((800, 600))))
    assert len(first.embedding) == 512
    assert 0 < first.confidence <= 1
    assert similarity(first.embedding, second.embedding) > 0.95
