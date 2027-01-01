"""Classify a photo and describe it as a vector, in one pass of CLIP's image encoder.

The classifier is zero-shot: each category is a few sentences, and the photo gets the category
whose sentences it is closest to. The sentence vectors never change, so they are computed once by
scripts/build_labels.py and shipped in labels.npz. At runtime no text model is needed.
"""

import io
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image

from app.config import settings

log = logging.getLogger(__name__)
LABELS = Path(__file__).with_name("labels.npz")
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
TEMPERATURE = 100.0  # CLIP's learned logit scale


@dataclass(frozen=True)
class Analysis:
    model: str
    embedding: list[float]
    category: str | None = None  # None: no opinion, or not a fault
    confidence: float = 0.0


class Analyser(Protocol):
    name: str
    classifies: bool

    def analyse(self, jpeg: bytes) -> Analysis: ...


def _unit(v: np.ndarray) -> np.ndarray:
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


class ClipAnalyser:
    name, classifies = "clip-vit-b32", True

    def __init__(self, model_path: Path):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])
        labels = np.load(LABELS, allow_pickle=False)
        self.vectors, self.names = labels["vectors"], [str(n) for n in labels["names"]]

    @staticmethod
    def preprocess(image: Image.Image) -> np.ndarray:
        scale = 224 / min(image.size)
        size = (max(224, round(image.width * scale)), max(224, round(image.height * scale)))
        image = image.convert("RGB").resize(size, Image.Resampling.BICUBIC)
        left, top = (image.width - 224) // 2, (image.height - 224) // 2
        pixels = np.asarray(image.crop((left, top, left + 224, top + 224)), dtype=np.float32) / 255
        return ((pixels - MEAN) / STD).transpose(2, 0, 1)[None]

    def analyse(self, jpeg: bytes) -> Analysis:
        pixels = self.preprocess(Image.open(io.BytesIO(jpeg)))
        vector = _unit(self.session.run(["image_embeds"], {"pixel_values": pixels})[0][0])
        logits = TEMPERATURE * (self.vectors @ vector)
        weights = np.exp(logits - logits.max())
        weights /= weights.sum()
        totals: dict[str, float] = {}
        for name, weight in zip(self.names, weights, strict=True):
            totals[name] = totals.get(name, 0.0) + float(weight)
        best = max(totals, key=totals.get)
        return Analysis(
            self.name,
            [round(float(x), 5) for x in vector],
            None if best == "other" else best,
            round(totals[best], 3),
        )


class BasicAnalyser:
    """Fallback without a model: a coarse colour and layout vector, and no classification."""

    name, classifies = "basic-v1", False

    def analyse(self, jpeg: bytes) -> Analysis:
        small = Image.open(io.BytesIO(jpeg)).convert("RGB").resize((8, 8), Image.Resampling.BOX)
        pixels = np.asarray(small, dtype=np.float32).reshape(-1) / 255
        return Analysis(self.name, [round(float(x), 5) for x in _unit(pixels - pixels.mean())])


_lock = threading.Lock()
_clip: ClipAnalyser | None = None


def get_analyser() -> Analyser:
    """Only a loaded model is kept. While it is still being downloaded, every call looks again."""
    global _clip
    with _lock:
        if _clip is None and settings.model_path.exists() and LABELS.exists():
            _clip = ClipAnalyser(settings.model_path)
        if _clip is None:
            log.info("no image model, people choose the category", extra={"path": str(settings.model_path)})
        return _clip or BasicAnalyser()


def similarity(a: list[float], b: list[float]) -> float:
    return float(np.dot(_unit(np.asarray(a, dtype=np.float32)), _unit(np.asarray(b, dtype=np.float32))))
