from pathlib import Path

from app.core.config import CoreSettings


class Settings(CoreSettings):
    data_dir: Path = Path("data")
    # Without this file the app still runs, but reporters have to pick the category themselves.
    model_path: Path = Path("data/models/clip-vision.onnx")
    max_upload_bytes: int = 12_000_000
    reports_per_hour: int = 30
    # Below this the photo goes to a person instead of straight to a department.
    min_confidence: float = 0.55

    # Photos go to S3 or MinIO when a bucket is set, otherwise to DATA_DIR.
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_region: str = "ap-south-1"


settings = Settings()
