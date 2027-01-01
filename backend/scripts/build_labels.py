"""Rebuild app/vision/labels.npz after changing the prompts in app/categories.py.

    uv run python scripts/build_labels.py <text_model_quantized.onnx> <tokenizer.json>

Both files come from https://huggingface.co/Xenova/clip-vit-base-patch32
"""

import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.categories import CATEGORIES, OTHER_PROMPTS
from app.vision.analyser import LABELS

session = ort.InferenceSession(sys.argv[1], providers=["CPUExecutionProvider"])
tokenizer = Tokenizer.from_file(sys.argv[2])


def embed(text: str) -> np.ndarray:
    ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
    wanted = {i.name for i in session.get_inputs()}
    feed = {"input_ids": ids, "attention_mask": np.ones_like(ids)}
    vector = session.run(["text_embeds"], {k: v for k, v in feed.items() if k in wanted})[0][0]
    return vector / np.linalg.norm(vector)


names, vectors = [], []
for name, prompts in [*((n, c.prompts) for n, c in CATEGORIES.items()), ("other", OTHER_PROMPTS)]:
    for prompt in prompts:
        names.append(name)
        vectors.append(embed(prompt))
np.savez_compressed(LABELS, names=np.array(names), vectors=np.array(vectors, dtype=np.float32))
print(f"{len(names)} prompts written to {LABELS}")
