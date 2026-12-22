import asyncio
import logging
import os
from typing import Optional
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings

logger = logging.getLogger(__name__)


class StorageService:
    """Asynchronous Storage Service for Cloudflare R2 and AWS S3 compatible buckets."""

    def __init__(self):
        self.account_id = settings.R2_ACCOUNT_ID
        self.access_key = settings.R2_ACCESS_KEY_ID
        self.secret_key = settings.R2_SECRET_ACCESS_KEY
        self.bucket_name = settings.R2_BUCKET_NAME
        self.public_url = settings.R2_PUBLIC_URL.rstrip("/") if settings.R2_PUBLIC_URL else ""

        self._client = None
        self._initialize_client()

    def _initialize_client(self):
        if not (self.access_key and self.secret_key):
            logger.warning(
                "R2/S3 credentials not configured. StorageService will operate in local fallback mode."
            )
            return

        endpoint_url = None
        if self.account_id:
            endpoint_url = f"https://{self.account_id}.r2.cloudflarestorage.com"

        try:
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
                config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
            )
            logger.info(f"StorageService initialized successfully for bucket: {self.bucket_name}")
        except Exception as exc:
            logger.error(f"Failed to initialize S3/R2 boto3 client: {exc}")
            self._client = None

    async def upload_file(
        self,
        local_path: str,
        destination_key: str,
        content_type: Optional[str] = None,
    ) -> str:
        """Uploads a local file to R2/S3 bucket asynchronously."""
        if not os.path.exists(local_path):
            raise FileNotFoundError(f"Local file not found: {local_path}")

        if not self._client:
            logger.info(f"Local mode upload: {local_path} -> {destination_key}")
            return f"file://{os.path.abspath(local_path)}"

        extra_args = {}
        if content_type:
            extra_args["ContentType"] = content_type

        def _do_upload():
            self._client.upload_file(
                Filename=local_path,
                Bucket=self.bucket_name,
                Key=destination_key,
                ExtraArgs=extra_args if extra_args else None,
            )

        try:
            await asyncio.to_thread(_do_upload)
            return self.get_file_url(destination_key)
        except ClientError as e:
            logger.error(f"Failed to upload {local_path} to S3/R2: {e}")
            raise

    async def upload_bytes(
        self,
        data: bytes,
        destination_key: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Uploads in-memory bytes to R2/S3 bucket asynchronously."""
        if not self._client:
            logger.info(f"Local mode bytes upload: {len(data)} bytes -> {destination_key}")
            fallback_dir = "/tmp/aivideo_storage"
            os.makedirs(fallback_dir, exist_ok=True)
            local_target = os.path.join(fallback_dir, os.path.basename(destination_key))
            with open(local_target, "wb") as f:
                f.write(data)
            return f"file://{local_target}"

        def _do_put():
            self._client.put_object(
                Bucket=self.bucket_name,
                Key=destination_key,
                Body=data,
                ContentType=content_type,
            )

        try:
            await asyncio.to_thread(_do_put)
            return self.get_file_url(destination_key)
        except ClientError as e:
            logger.error(f"Failed to put object {destination_key} to S3/R2: {e}")
            raise

    def get_file_url(self, destination_key: str) -> str:
        """Returns the public access URL for a stored key."""
        if self.public_url:
            return f"{self.public_url}/{destination_key}"
        return f"https://{self.bucket_name}.r2.dev/{destination_key}"

    async def delete_file(self, destination_key: str) -> bool:
        """Deletes a file from R2/S3 bucket."""
        if not self._client:
            return True

        def _do_delete():
            self._client.delete_object(Bucket=self.bucket_name, Key=destination_key)

        try:
            await asyncio.to_thread(_do_delete)
            return True
        except ClientError as e:
            logger.error(f"Failed to delete {destination_key}: {e}")
            return False


storage_service = StorageService()
