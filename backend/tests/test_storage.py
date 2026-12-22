import asyncio
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from app.config import settings
from app.storage import (
    PRIVATE_RECEIPT_BUCKET,
    PROPERTY_IMAGE_BUCKET,
    StorageObjectNotFound,
    download_object,
    public_object_url,
    upload_object,
)


class _AsyncClientStub:
    def __init__(self, response: httpx.Response):
        self.response = response
        self.request = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, **kwargs):
        self.request = (url, kwargs)
        return self.response


class SupabaseStorageTests(unittest.TestCase):
    def setUp(self):
        self.url_patch = patch.object(settings, "supabase_url", "https://project.supabase.co")
        self.key_patch = patch.object(settings, "supabase_service_role_key", SecretStr("server-only-key"))
        self.url_patch.start()
        self.key_patch.start()
        self.addCleanup(self.url_patch.stop)
        self.addCleanup(self.key_patch.stop)

    def test_public_image_url_uses_public_bucket_endpoint(self):
        url = public_object_url(PROPERTY_IMAGE_BUCKET, "listing.jpg")
        self.assertEqual(
            url,
            "https://project.supabase.co/storage/v1/object/public/property-images/listing.jpg",
        )

    def test_upload_uses_service_credentials_and_content_type(self):
        client = _AsyncClientStub(httpx.Response(201))
        with patch("app.storage.httpx.AsyncClient", return_value=client):
            asyncio.run(upload_object(PROPERTY_IMAGE_BUCKET, "listing.jpg", b"image", "image/jpeg"))

        url, request = client.request
        self.assertEqual(
            url,
            "https://project.supabase.co/storage/v1/object/property-images/listing.jpg",
        )
        self.assertEqual(request["headers"]["apikey"], "server-only-key")
        self.assertEqual(request["headers"]["Authorization"], "Bearer server-only-key")
        self.assertEqual(request["headers"]["Content-Type"], "image/jpeg")
        self.assertEqual(request["headers"]["x-upsert"], "false")
        self.assertEqual(request["content"], b"image")

    def test_private_receipt_download_authenticates_and_maps_missing_file(self):
        with patch(
            "app.storage.httpx.request",
            return_value=httpx.Response(200, content=b"%PDF-1.7"),
        ) as request:
            content = download_object(PRIVATE_RECEIPT_BUCKET, "receipt.pdf")

        self.assertEqual(content, b"%PDF-1.7")
        args, kwargs = request.call_args
        self.assertEqual(args[0], "GET")
        self.assertIn("/object/private-receipts/receipt.pdf", args[1])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer server-only-key")

        with patch("app.storage.httpx.request", return_value=httpx.Response(404)):
            with self.assertRaises(StorageObjectNotFound):
                download_object(PRIVATE_RECEIPT_BUCKET, "missing.pdf")


if __name__ == "__main__":
    unittest.main()
