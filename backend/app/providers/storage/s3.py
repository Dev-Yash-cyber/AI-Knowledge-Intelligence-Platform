"""S3-compatible object storage adapter (AWS S3, Cloudflare R2, MinIO)."""

import asyncio
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.errors import ExternalServiceError, NotFoundError
from app.providers.storage.base import ObjectStorage
from app.providers.storage.local import LocalObjectStorage
from app.providers.storage.vercel_blob import VercelBlobObjectStorage


class S3ObjectStorage:
    """Boto3-backed S3 object storage with bounded timeouts and retries."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str | None,
        access_key: str | None,
        secret_key: str | None,
        region: str,
    ) -> None:
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(
                connect_timeout=5,
                read_timeout=20,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        try:
            await asyncio.to_thread(
                self.client.put_object,
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        except (BotoCoreError, ClientError) as exc:
            raise ExternalServiceError("Failed to upload file to object storage.") from exc

    async def get_bytes(self, key: str) -> bytes:
        try:
            resp = await asyncio.to_thread(
                self.client.get_object, Bucket=self.bucket, Key=key
            )
            return bytes(await asyncio.to_thread(resp["Body"].read))
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404"}:
                raise NotFoundError("Stored document file was not found.") from exc
            raise ExternalServiceError("Failed to read file from object storage.") from exc
        except BotoCoreError as exc:
            raise ExternalServiceError("Failed to read file from object storage.") from exc

    async def delete(self, key: str) -> None:
        try:
            await asyncio.to_thread(
                self.client.delete_object, Bucket=self.bucket, Key=key
            )
        except (BotoCoreError, ClientError) as exc:
            raise ExternalServiceError("Failed to delete file from object storage.") from exc

    async def healthcheck(self) -> bool:
        try:
            await asyncio.to_thread(self.client.head_bucket, Bucket=self.bucket)
            return True
        except (BotoCoreError, ClientError):
            return False


@lru_cache(maxsize=1)
def get_object_storage() -> ObjectStorage:
    """Instantiate configured object storage adapter."""
    settings: Settings = get_settings()
    if settings.storage_backend == "vercel_blob":
        return VercelBlobObjectStorage(settings.blob_read_write_token)
    if settings.storage_backend == "s3":
        return S3ObjectStorage(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            region=settings.s3_region,
        )
    return LocalObjectStorage(settings.local_storage_dir)
