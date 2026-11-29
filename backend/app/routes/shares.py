
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import secrets

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)
from fastapi.responses import FileResponse
from pwdlib import PasswordHash
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.database.database import SessionLocal
from app.models.file import File as FileModel
from app.models.share import FileShare
from app.models.user import User
from app.schemas.share import (
    LinkShareCreate,
    SharedDownloadRequest,
    UserShareCreate,
)


router = APIRouter(tags=["Sharing"])

password_hasher = PasswordHash.recommended()

BASE_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = (BASE_DIR / "storage").resolve()


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def get_owned_file(
    db: Session,
    user_email: str,
    file_id: int,
):
    file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_email == user_email,
    ).first()

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found",
        )

    return file


def get_storage_path(file: FileModel) -> Path:
    path = Path(file.filepath)

    if not path.is_absolute():
        path = BASE_DIR / path

    path = path.resolve()

    if not path.is_relative_to(STORAGE_DIR):
        raise HTTPException(
            status_code=500,
            detail="Invalid file storage path",
        )

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored file is missing",
        )

    return path


def is_active(share: FileShare) -> bool:
    return (
        share.revoked_at is None
        and share.expires_at > datetime.now(timezone.utc)
        and share.download_count < share.max_downloads
    )


def require_active(share: FileShare):
    if not is_active(share):
        raise HTTPException(
            status_code=404,
            detail="Shared file is unavailable",
        )


def share_summary(
    share: FileShare,
    file: FileModel | None = None,
) -> dict:
    return {
        "id": share.id,
        "file_id": share.file_id,
        "filename": file.filename if file else None,
        "type": share.share_type,
        "recipient_email": share.recipient_email,
        "created_at": share.created_at,
        "expires_at": share.expires_at,
        "max_downloads": share.max_downloads,
        "download_count": share.download_count,
        "revoked": share.revoked_at is not None,
        "active": is_active(share),
        "password_protected": share.password_hash is not None,
    }


def fetch_link_share(
    db: Session,
    token: str,
) -> FileShare:
    if len(token) > 100 or len(token) < 20:
        raise HTTPException(
            status_code=404,
            detail="Shared file is unavailable",
        )

    digest = sha256(
        token.encode("utf-8")
    ).hexdigest()

    share = db.query(FileShare).filter(
        FileShare.share_type == "link",
        FileShare.token_hash == digest,
    ).first()

    if share is None:
        raise HTTPException(
            status_code=404,
            detail="Shared file is unavailable",
        )

    require_active(share)

    return share


def claim_download(
    db: Session,
    share_id: int,
):
    now = datetime.now(timezone.utc)

    new_count = db.execute(
        update(FileShare)
        .where(
            FileShare.id == share_id,
            FileShare.revoked_at.is_(None),
            FileShare.expires_at > now,
            FileShare.download_count < FileShare.max_downloads,
        )
        .values(
            download_count=FileShare.download_count + 1
        )
        .returning(FileShare.download_count)
        .execution_options(synchronize_session=False)
    ).scalar_one_or_none()

    if new_count is None:
        db.rollback()

        raise HTTPException(
            status_code=404,
            detail="Shared file is unavailable",
        )

    db.commit()


def create_download_response(
    file: FileModel,
    path: Path,
):
    return FileResponse(
        str(path),
        filename=file.filename,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )


# ----------------------------------
# CREATE PUBLIC SHARE LINK
# ----------------------------------

@router.post("/shares/links", status_code=201)
def create_link_share(
    data: LinkShareCreate,
    request: Request,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    file = get_owned_file(
        db,
        current_user,
        data.file_id,
    )

    get_storage_path(file)

    token = secrets.token_urlsafe(32)

    share = FileShare(
        file_id=file.id,
        owner_email=current_user,
        share_type="link",
        token_hash=sha256(
            token.encode("utf-8")
        ).hexdigest(),
        password_hash=(
            password_hasher.hash(data.password)
            if data.password
            else None
        ),
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(hours=data.expires_in_hours)
        ),
        max_downloads=data.max_downloads,
        download_count=0,
    )

    db.add(share)
    db.commit()
    db.refresh(share)

    link = (
        f"{str(request.base_url).rstrip('/')}"
        f"/public/shares/{token}"
    )

    return {
        "message": (
            "Share link created. Copy it now; "
            "the token is not stored in readable form."
        ),
        "share": share_summary(share, file),
        "share_api_url": link,
        "share_token": token,
        "instructions": (
            "GET the URL for link information; "
            "POST /public/shares/{token}/download "
            "to download"
        ),
    }


# ----------------------------------
# SHARE WITH REGISTERED USER
# ----------------------------------

@router.post("/shares/users", status_code=201)
def create_user_share(
    data: UserShareCreate,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    file = get_owned_file(
        db,
        current_user,
        data.file_id,
    )

    get_storage_path(file)

    recipient = db.query(User).filter(
        func.lower(User.email)
        == str(data.recipient_email).lower()
    ).first()

    if recipient is None:
        raise HTTPException(
            status_code=404,
            detail="Recipient must have a CloudVault account",
        )

    if recipient.email.lower() == current_user.lower():
        raise HTTPException(
            status_code=400,
            detail="You already own this file",
        )

    share = FileShare(
        file_id=file.id,
        owner_email=current_user,
        share_type="user",
        recipient_email=recipient.email,
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(hours=data.expires_in_hours)
        ),
        max_downloads=data.max_downloads,
        download_count=0,
    )

    db.add(share)
    db.commit()
    db.refresh(share)

    return {
        "message": "File shared with registered user",
        "share": share_summary(share, file),
    }


# ----------------------------------
# VIEW LINKS AND SHARES I CREATED
# ----------------------------------

@router.get("/shares/mine")
def my_shares(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    shares = db.query(FileShare).filter(
        FileShare.owner_email == current_user
    ).order_by(FileShare.id.desc()).all()

    results = []

    for share in shares:
        file = db.query(FileModel).filter(
            FileModel.id == share.file_id
        ).first()

        results.append(
            share_summary(share, file)
        )

    return results


# ----------------------------------
# REVOKE A SHARE
# ----------------------------------

@router.delete("/shares/{share_id}")
def revoke_share(
    share_id: int,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share = db.query(FileShare).filter(
        FileShare.id == share_id,
        FileShare.owner_email == current_user,
    ).first()

    if share is None:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if share.revoked_at is None:
        share.revoked_at = datetime.now(timezone.utc)
        db.commit()

    return {
        "message": "Sharing access revoked",
        "share_id": share_id,
    }


# ----------------------------------
# VIEW FILES SHARED WITH ME
# ----------------------------------

@router.get("/shares/received")
def received_shares(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    shares = db.query(FileShare).filter(
        FileShare.share_type == "user",
        func.lower(FileShare.recipient_email)
        == current_user.lower(),
    ).order_by(FileShare.id.desc()).all()

    results = []

    for share in shares:
        file = db.query(FileModel).filter(
            FileModel.id == share.file_id
        ).first()

        results.append(
            share_summary(share, file)
        )

    return results


# ----------------------------------
# DOWNLOAD FILE SHARED WITH ME
# ----------------------------------

@router.get("/shares/received/{share_id}/download")
def download_received_share(
    share_id: int,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share = db.query(FileShare).filter(
        FileShare.id == share_id,
        FileShare.share_type == "user",
        func.lower(FileShare.recipient_email)
        == current_user.lower(),
    ).first()

    if share is None:
        raise HTTPException(
            status_code=404,
            detail="Shared file is unavailable",
        )

    require_active(share)

    file = db.query(FileModel).filter(
        FileModel.id == share.file_id
    ).first()

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="Stored file is unavailable",
        )

    path = get_storage_path(file)

    claim_download(db, share.id)

    return create_download_response(file, path)


# ----------------------------------
# PUBLIC SHARE INFORMATION
# ----------------------------------

@router.get("/public/shares/{token}")
def link_share_details(
    token: str,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"

    share = fetch_link_share(db, token)

    info = {
        "password_required": share.password_hash is not None,
        "downloads_remaining": max(
            0,
            share.max_downloads - share.download_count,
        ),
        "expires_at": share.expires_at,
    }

    if share.password_hash is None:
        file = db.query(FileModel).filter(
            FileModel.id == share.file_id
        ).first()

        if file is None:
            raise HTTPException(
                status_code=404,
                detail="Shared file is unavailable",
            )

        info["filename"] = file.filename

    return info


# ----------------------------------
# PUBLIC SHARE DOWNLOAD
# ----------------------------------

@router.post("/public/shares/{token}/download")
def download_link_share(
    token: str,
    data: SharedDownloadRequest,
    db: Session = Depends(get_db),
):
    share = fetch_link_share(db, token)

    if share.password_hash is not None:
        if (
            not data.password
            or not password_hasher.verify(
                data.password,
                share.password_hash,
            )
        ):
            raise HTTPException(
                status_code=403,
                detail="Incorrect or missing sharing password",
            )

    file = db.query(FileModel).filter(
        FileModel.id == share.file_id
    ).first()

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="Shared file is unavailable",
        )

    path = get_storage_path(file)

    claim_download(db, share.id)

    return create_download_response(file, path)
