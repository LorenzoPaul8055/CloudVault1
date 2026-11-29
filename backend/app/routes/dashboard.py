"""A small, authenticated storage report for a local-development portfolio project.

Size lookup performs at most 100 S3 HEAD requests per refresh. These can incur AWS
request charges. This route does not measure the full size of unscanned files.
"""

from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.database.database import SessionLocal
from app.models.file import File as FileModel
from app.services.storage_service import get_local_path, get_s3_client, parse_s3_path

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
SIZE_SCAN_LIMIT = 100


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/stats")
def get_dashboard_stats(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    files = db.query(FileModel).filter(
        FileModel.owner_email == current_user
    ).order_by(FileModel.id.desc()).all()

    s3_count = sum(1 for file in files if file.filepath.startswith("s3://"))
    scan = files[:SIZE_SCAN_LIMIT]
    unknown = len(files) - len(scan)
    measured = 0
    measured_bytes = 0
    s3_client = None

    for file in scan:
        try:
            if file.filepath.startswith("s3://"):
                bucket, key = parse_s3_path(file.filepath)
                if s3_client is None:
                    s3_client = get_s3_client()
                size = int(s3_client.head_object(Bucket=bucket, Key=key)["ContentLength"])
            else:
                path: Path = get_local_path(file.filepath)
                if not path.is_file():
                    unknown += 1
                    continue
                size = path.stat().st_size
            measured += 1
            measured_bytes += size
        except (OSError, ValueError, KeyError, ClientError, BotoCoreError, HTTPException):
            unknown += 1

    return {
        "total_files": len(files),
        "s3_files": s3_count,
        "local_files": len(files) - s3_count,
        "total_measured_bytes": measured_bytes,
        "measured_files": measured,
        "unknown_size_files": unknown,
        "size_scan_limit": SIZE_SCAN_LIMIT,
    }
