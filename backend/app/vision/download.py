"""Fetch the image encoder (89 MB) and verify it: python -m app.vision.download"""

import hashlib
import urllib.request

from app.config import settings

URL = (
    "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/"
    "6b7c523703ae26e39be4b03774966f8571c7f523/onnx/vision_model_quantized.onnx"
)
SHA256 = "98ae9acf1f7e3233fac66f3b965e5e0b1ebe744527dcf5e3b5ff0e4ef80617be"


def main() -> None:
    target = settings.model_path
    if target.exists():
        print(f"Already there: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    digest = hashlib.sha256()
    print("Downloading 89 MB ...")
    with urllib.request.urlopen(URL, timeout=60) as response, partial.open("wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != SHA256:
        partial.unlink()
        raise SystemExit("The download does not match its checksum and was deleted.")
    partial.replace(target)
    print(f"Saved {target}")


if __name__ == "__main__":
    main()
