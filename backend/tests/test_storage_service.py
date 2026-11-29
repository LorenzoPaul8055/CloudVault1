
from io import BytesIO
from unittest.mock import MagicMock

import pytest

from fastapi import HTTPException

from app.services import storage_service as storage


# ---------------------------------
# TEST 1: VALID S3 OBJECT LOCATION
# ---------------------------------

def test_valid_s3_path(monkeypatch):
    monkeypatch.setattr(
        storage,
        "S3_BUCKET_NAME",
        "cloudvault-test-bucket"
    )

    result = storage.parse_s3_path(
        "s3://cloudvault-test-bucket/uploads/test.pdf"
    )

    assert result == (
        "cloudvault-test-bucket",
        "uploads/test.pdf"
    )


# ---------------------------------
# TEST 2: REJECT ANOTHER S3 BUCKET
# ---------------------------------

def test_wrong_bucket_rejected(monkeypatch):
    monkeypatch.setattr(
        storage,
        "S3_BUCKET_NAME",
        "cloudvault-test-bucket"
    )

    with pytest.raises(HTTPException) as exc:
        storage.parse_s3_path(
            "s3://unknown-bucket/uploads/test.pdf"
        )

    assert exc.value.status_code == 500


# ---------------------------------
# TEST 3: REJECT INVALID S3 PREFIX
# ---------------------------------

def test_invalid_prefix_rejected(monkeypatch):
    monkeypatch.setattr(
        storage,
        "S3_BUCKET_NAME",
        "cloudvault-test-bucket"
    )

    with pytest.raises(HTTPException):
        storage.parse_s3_path(
            "s3://cloudvault-test-bucket/private/test.pdf"
        )


# ---------------------------------
# TEST 4: BLOCK LOCAL PATH TRAVERSAL
# ---------------------------------

def test_local_path_protection(
    monkeypatch,
    tmp_path
):
    storage_directory = tmp_path / "storage"

    storage_directory.mkdir()

    monkeypatch.setattr(
        storage,
        "BASE_DIR",
        tmp_path
    )

    monkeypatch.setattr(
        storage,
        "LOCAL_STORAGE",
        storage_directory.resolve()
    )

    outside_file = tmp_path / "secret.txt"

    with pytest.raises(HTTPException) as exc:
        storage.get_local_path(
            str(outside_file)
        )

    assert exc.value.status_code == 500


# ---------------------------------
# TEST 5: MOCK AWS S3 UPLOAD
# ---------------------------------

def test_s3_upload(monkeypatch):
    fake_client = MagicMock()

    monkeypatch.setattr(
        storage,
        "get_s3_client",
        lambda: fake_client
    )

    monkeypatch.setattr(
        storage,
        "S3_BUCKET_NAME",
        "cloudvault-test-bucket"
    )

    content = b"%PDF-1.7 test content"

    file_object = BytesIO(content)

    result = storage.upload_to_s3(
        file_object,
        "uploads/test.pdf",
        len(content),
        "test.pdf"
    )

    assert result == (
        "s3://cloudvault-test-bucket/uploads/test.pdf"
    )

    fake_client.put_object.assert_called_once()

    arguments = (
        fake_client.put_object.call_args.kwargs
    )

    assert arguments["Bucket"] == (
        "cloudvault-test-bucket"
    )

    assert arguments["Key"] == (
        "uploads/test.pdf"
    )

    assert arguments["ContentLength"] == (
        len(content)
    )

    assert arguments["ServerSideEncryption"] == (
        "AES256"
    )


# ---------------------------------
# TEST 6: MOCK AWS S3 DELETE
# ---------------------------------

def test_s3_delete(monkeypatch):
    fake_client = MagicMock()

    monkeypatch.setattr(
        storage,
        "get_s3_client",
        lambda: fake_client
    )

    monkeypatch.setattr(
        storage,
        "S3_BUCKET_NAME",
        "cloudvault-test-bucket"
    )

    storage.delete_stored_file(
        "s3://cloudvault-test-bucket/uploads/test.pdf"
    )

    fake_client.delete_object.assert_called_once_with(
        Bucket="cloudvault-test-bucket",
        Key="uploads/test.pdf"
    )
