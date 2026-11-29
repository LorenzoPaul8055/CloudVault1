
import os
import mimetypes
from pathlib import Path
from urllib.parse import quote, urlsplit

import boto3

from botocore.config import Config
from botocore.exceptions import (
    ClientError,
    BotoCoreError,
    NoCredentialsError,
    PartialCredentialsError,
    ProfileNotFound,
)

from dotenv import load_dotenv

from fastapi import HTTPException
from fastapi.responses import FileResponse, StreamingResponse


# ---------------------------------
# PROJECT CONFIGURATION
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")

STORAGE_BACKEND = os.getenv(
    "STORAGE_BACKEND", "local"
).strip().lower()

S3_BUCKET_NAME = os.getenv(
    "S3_BUCKET_NAME", ""
).strip()

AWS_REGION = os.getenv(
    "AWS_REGION", "ap-south-1"
).strip()

AWS_PROFILE = os.getenv(
    "AWS_PROFILE", "cloudvault"
).strip()

LOCAL_STORAGE = (BASE_DIR / "storage").resolve()

CHUNK_SIZE = 1024 * 1024


# ---------------------------------
# CREATE AWS S3 CLIENT
# ---------------------------------

def get_s3_client():

    if not S3_BUCKET_NAME:
        raise HTTPException(
            status_code=503,
            detail="S3 bucket is not configured"
        )

    try:
        session = boto3.Session(
            profile_name=AWS_PROFILE or None,
            region_name=AWS_REGION
        )

        return session.client(
            "s3",
            config=Config(
                connect_timeout=10,
                read_timeout=60,
                retries={"max_attempts": 3}
            )
        )

    except (
        ProfileNotFound,
        NoCredentialsError,
        PartialCredentialsError
    ):
        raise HTTPException(
            status_code=503,
            detail="AWS credentials are not configured"
        )


# ---------------------------------
# HANDLE S3 ERRORS
# ---------------------------------

def handle_s3_error(error):

    code = error.response.get(
        "Error", {}
    ).get("Code", "Unknown")

    if code in {
        "404",
        "NoSuchKey",
        "NotFound"
    }:
        raise HTTPException(
            status_code=404,
            detail="File not found in AWS S3"
        )

    raise HTTPException(
        status_code=502,
        detail=f"AWS S3 operation failed: {code}"
    )


# ---------------------------------
# VALIDATE S3 OBJECT LOCATION
# ---------------------------------

def parse_s3_path(filepath):

    parsed = urlsplit(filepath)

    bucket = parsed.netloc
    key = parsed.path.lstrip("/")

    if (
        parsed.scheme != "s3"
        or bucket != S3_BUCKET_NAME
        or not key.startswith("uploads/")
        or key == "uploads/"
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(
            status_code=500,
            detail="Invalid stored S3 path"
        )

    return bucket, key


# ---------------------------------
# VALIDATE LOCAL FILE LOCATION
# ---------------------------------

def get_local_path(filepath):

    path = Path(filepath)

    if not path.is_absolute():
        path = BASE_DIR / path

    path = path.resolve()

    if not path.is_relative_to(LOCAL_STORAGE):
        raise HTTPException(
            status_code=500,
            detail="Invalid local storage path"
        )

    return path


# ---------------------------------
# UPLOAD FILE TO AWS S3
# ---------------------------------

def upload_to_s3(
    file_object,
    key,
    size,
    filename
):

    client = get_s3_client()

    file_object.seek(0)

    content_type = (
        mimetypes.guess_type(filename)[0]
        or "application/octet-stream"
    )

    try:
        client.put_object(
            Bucket=S3_BUCKET_NAME,
            Key=key,
            Body=file_object,
            ContentLength=size,
            ContentType=content_type,
            ServerSideEncryption="AES256"
        )

    except ClientError as error:
        handle_s3_error(error)

    except (
        BotoCoreError,
        NoCredentialsError,
        PartialCredentialsError
    ):
        raise HTTPException(
            status_code=502,
            detail="Unable to upload file to AWS S3"
        )

    return f"s3://{S3_BUCKET_NAME}/{key}"


# ---------------------------------
# CHECK IF STORED FILE EXISTS
# ---------------------------------

def ensure_file_exists(filepath):

    if filepath.startswith("s3://"):

        bucket, key = parse_s3_path(filepath)

        try:
            get_s3_client().head_object(
                Bucket=bucket,
                Key=key
            )

        except ClientError as error:
            handle_s3_error(error)

        except BotoCoreError:
            raise HTTPException(
                status_code=502,
                detail="Unable to check AWS S3 file"
            )

    else:

        path = get_local_path(filepath)

        if not path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Local file not found"
            )


# ---------------------------------
# DELETE FILE FROM STORAGE
# ---------------------------------

def delete_stored_file(filepath):

    if filepath.startswith("s3://"):

        bucket, key = parse_s3_path(filepath)

        try:
            get_s3_client().delete_object(
                Bucket=bucket,
                Key=key
            )

        except ClientError as error:
            handle_s3_error(error)

        except BotoCoreError:
            raise HTTPException(
                status_code=502,
                detail="Unable to delete AWS S3 file"
            )

    else:

        path = get_local_path(filepath)

        if path.exists():

            if not path.is_file():
                raise HTTPException(
                    status_code=500,
                    detail="Invalid local file path"
                )

            path.unlink()


# ---------------------------------
# DOWNLOAD FILE FROM STORAGE
# ---------------------------------

def get_download_response(
    filepath,
    filename
):

    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer"
    }

    # Handle older local files
    if not filepath.startswith("s3://"):

        path = get_local_path(filepath)

        if not path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Local file not found"
            )

        return FileResponse(
            path=str(path),
            filename=filename,
            media_type="application/octet-stream",
            headers=headers
        )

    # Handle AWS S3 files
    bucket, key = parse_s3_path(filepath)

    try:
        result = get_s3_client().get_object(
            Bucket=bucket,
            Key=key
        )

    except ClientError as error:
        handle_s3_error(error)

    except BotoCoreError:
        raise HTTPException(
            status_code=502,
            detail="Unable to download from AWS S3"
        )

    body = result["Body"]

    def stream_file():

        try:
            for chunk in body.iter_chunks(
                chunk_size=CHUNK_SIZE
            ):
                if chunk:
                    yield chunk

        finally:
            body.close()

    headers["Content-Disposition"] = (
        "attachment; filename*=UTF-8''"
        + quote(filename, safe="")
    )

    if "ContentLength" in result:
        headers["Content-Length"] = str(
            result["ContentLength"]
        )

    return StreamingResponse(
        stream_file(),
        media_type="application/octet-stream",
        headers=headers
    )
