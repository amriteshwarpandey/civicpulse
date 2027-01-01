"""Photo storage: a local folder, or any S3-compatible bucket such as MinIO."""

import re
from functools import lru_cache
from typing import Protocol

from app.config import settings
from app.core.errors import NotFound

KEY = re.compile(r"^[0-9a-f-]{36}\.jpg$")


class Store(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...


class LocalStore:
    def __init__(self) -> None:
        self.root = settings.data_dir / "photos"
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, data: bytes) -> None:
        (self.root / _checked(key)).write_bytes(data)

    def get(self, key: str) -> bytes:
        try:
            return (self.root / _checked(key)).read_bytes()
        except FileNotFoundError as exc:
            raise NotFound("Photo not found.") from exc


class S3Store:
    """Credentials come from the usual AWS variables or the instance role."""

    def __init__(self, client=None) -> None:
        if client is None:
            import boto3  # slow to import and only needed with a bucket

            client = boto3.client("s3", endpoint_url=settings.s3_endpoint_url, region_name=settings.s3_region)
        self.client = client

    def put(self, key: str, data: bytes) -> None:
        self.client.put_object(
            Bucket=settings.s3_bucket, Key=_checked(key), Body=data, ContentType="image/jpeg"
        )

    def get(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=settings.s3_bucket, Key=_checked(key))["Body"].read()
        except self.client.exceptions.NoSuchKey as exc:
            raise NotFound("Photo not found.") from exc


def _checked(key: str) -> str:
    if not KEY.match(key):  # also stops ../ from leaving the folder
        raise NotFound("Photo not found.")
    return key


@lru_cache
def get_store() -> Store:
    return S3Store() if settings.s3_bucket else LocalStore()
