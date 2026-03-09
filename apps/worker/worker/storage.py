import os
import io
from minio import Minio

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "tp-files")

_client = None


def get_minio() -> Minio:
    global _client
    if _client is None:
        _client = Minio(
            endpoint=MINIO_ENDPOINT,
            access_key=MINIO_ACCESS_KEY,
            secret_key=MINIO_SECRET_KEY,
            secure=False,
        )
    return _client


def download_file(storage_key: str) -> bytes:
    client = get_minio()
    response = client.get_object(MINIO_BUCKET, storage_key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def upload_file(storage_key: str, data: bytes, content_type: str = "text/plain"):
    client = get_minio()
    if not client.bucket_exists(MINIO_BUCKET):
        client.make_bucket(MINIO_BUCKET)
    client.put_object(MINIO_BUCKET, storage_key, io.BytesIO(data), len(data), content_type=content_type)
