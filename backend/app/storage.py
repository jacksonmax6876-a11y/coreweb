import logging
from urllib.parse import quote

import httpx

from .config import settings

PROPERTY_IMAGE_BUCKET = "property-images"
PRIVATE_RECEIPT_BUCKET = "private-receipts"
_TIMEOUT_SECONDS = 20
_logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


class StorageObjectNotFound(StorageError):
    pass


def _object_url(bucket: str, object_key: str | None = None) -> str:
    if not settings.supabase_storage_enabled:
        raise StorageError("Supabase Storage is not configured")
    url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{quote(bucket, safe='')}"
    if object_key is not None:
        url += f"/{quote(object_key, safe='/')}"
    return url


def _auth_headers(content_type: str | None = None, *, upload: bool = False) -> dict[str, str]:
    key = settings.supabase_service_role_key.get_secret_value()
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    if content_type:
        headers["Content-Type"] = content_type
    if upload:
        headers["x-upsert"] = "false"
    return headers


def public_object_url(bucket: str, object_key: str) -> str:
    url = _object_url(bucket, object_key)
    return url.replace("/storage/v1/object/", "/storage/v1/object/public/", 1)


def _request(
    method: str,
    bucket: str,
    object_key: str | None = None,
    *,
    content: bytes | None = None,
    content_type: str | None = None,
    json_body: dict | None = None,
    not_found_is_error: bool = False,
) -> httpx.Response:
    kwargs = {}
    if content is not None:
        kwargs["content"] = content
    if json_body is not None:
        kwargs["json"] = json_body
    try:
        response = httpx.request(
            method,
            _object_url(bucket, object_key),
            headers=_auth_headers(content_type, upload=content is not None),
            timeout=_TIMEOUT_SECONDS,
            **kwargs,
        )
    except httpx.RequestError as exc:
        _logger.error("Supabase Storage request failed: %s", exc)
        raise StorageError("Supabase Storage could not be reached") from exc

    if response.status_code == 404 and not_found_is_error:
        raise StorageObjectNotFound("The stored file does not exist")
    if not response.is_success:
        _logger.error("Supabase Storage returned HTTP %s", response.status_code)
        raise StorageError(f"Supabase Storage returned HTTP {response.status_code}")
    return response


async def upload_object(bucket: str, object_key: str, content: bytes, content_type: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(
                _object_url(bucket, object_key),
                headers=_auth_headers(content_type, upload=True),
                content=content,
            )
    except httpx.RequestError as exc:
        _logger.error("Supabase Storage upload failed: %s", exc)
        raise StorageError("Supabase Storage could not be reached") from exc
    if not response.is_success:
        _logger.error("Supabase Storage upload returned HTTP %s", response.status_code)
        raise StorageError(f"Supabase Storage returned HTTP {response.status_code}")


def download_object(bucket: str, object_key: str) -> bytes:
    return _request("GET", bucket, object_key, not_found_is_error=True).content


def delete_object(bucket: str, object_key: str) -> None:
    _request("DELETE", bucket, json_body={"prefixes": [object_key]})
