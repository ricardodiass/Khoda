from __future__ import annotations

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


class ObjectStorageUnavailable(RuntimeError):
    """Shared object storage is missing or unavailable."""


class ObjectStorageObjectNotFound(RuntimeError):
    """Requested object does not exist."""


def _client():
    if not all(
        (
            settings.object_storage_bucket,
            settings.object_storage_access_key_id,
            settings.object_storage_secret_access_key,
        )
    ):
        raise ObjectStorageUnavailable(
            "O armazenamento de imagens não está configurado."
        )

    try:
        return boto3.client(
            "s3",
            endpoint_url=settings.object_storage_endpoint_url,
            region_name=settings.object_storage_region,
            aws_access_key_id=(
                settings.object_storage_access_key_id.get_secret_value()
            ),
            aws_secret_access_key=(
                settings.object_storage_secret_access_key.get_secret_value()
            ),
            config=Config(
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )
    except (BotoCoreError, ValueError) as error:
        raise ObjectStorageUnavailable(
            "Não foi possível inicializar o armazenamento."
        ) from error


def put_product_image(
    storage_key: str,
    content: bytes,
    sha256: str,
) -> None:
    client = _client()

    try:
        client.put_object(
            Bucket=settings.object_storage_bucket,
            Key=storage_key,
            Body=content,
            ContentLength=len(content),
            ContentType="image/webp",
            Metadata={"sha256": sha256},
            CacheControl="private, max-age=31536000, immutable",
        )
    except (BotoCoreError, ClientError) as error:
        raise ObjectStorageUnavailable(
            "Não foi possível enviar a imagem ao armazenamento."
        ) from error


def get_product_image(storage_key: str):
    client = _client()

    try:
        return client.get_object(
            Bucket=settings.object_storage_bucket,
            Key=storage_key,
        )
    except ClientError as error:
        error_code = str(error.response.get("Error", {}).get("Code", ""))
        status_code = error.response.get("ResponseMetadata", {}).get(
            "HTTPStatusCode"
        )

        if error_code in {"404", "NoSuchKey", "NotFound"} or status_code == 404:
            raise ObjectStorageObjectNotFound(storage_key) from error

        raise ObjectStorageUnavailable(
            "Não foi possível recuperar a imagem."
        ) from error
    except BotoCoreError as error:
        raise ObjectStorageUnavailable(
            "Falha de comunicação com o armazenamento."
        ) from error


def delete_product_image(storage_key: str) -> None:
    client = _client()

    try:
        client.delete_object(
            Bucket=settings.object_storage_bucket,
            Key=storage_key,
        )
    except (BotoCoreError, ClientError) as error:
        raise ObjectStorageUnavailable(
            "Não foi possível remover a imagem do armazenamento."
        ) from error
