
from pathlib import Path
from tempfile import SpooledTemporaryFile
from uuid import uuid4
import zipfile

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.database.database import SessionLocal
from app.models.file import File as FileModel
from app.models.folder import Folder as FolderModel
from app.core.auth import get_current_user
from app.schemas.folder import FileMove

from app.services.storage_service import (
    STORAGE_BACKEND,
    LOCAL_STORAGE,
    upload_to_s3,
    delete_stored_file,
    get_download_response,
)


router = APIRouter(
    prefix="/files",
    tags=["Files"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".txt",
    ".docx",
    ".xlsx",
    ".pptx",
    ".zip",
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def find_owned_file(file_id, email, db):
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_email == email,
    ).first()

    if db_file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found",
        )

    return db_file


def validate_folder(folder_id, email, db):
    if folder_id is None:
        return

    folder = db.query(FolderModel).filter(
        FolderModel.id == folder_id,
        FolderModel.owner_email == email,
    ).first()

    if folder is None:
        raise HTTPException(
            status_code=404,
            detail="Destination folder not found",
        )


def validate_content(file_object, extension):
    file_object.seek(0)
    header = file_object.read(8)
    file_object.seek(0)

    if extension == ".pdf":
        return header.startswith(b"%PDF-")

    if extension == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")

    if extension in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")

    if extension == ".txt":
        try:
            file_object.read().decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
        finally:
            file_object.seek(0)

    if extension in {".zip", ".docx", ".xlsx", ".pptx"}:
        if not zipfile.is_zipfile(file_object):
            return False

        if extension == ".zip":
            return True

        required = {
            ".docx": "word/document.xml",
            ".xlsx": "xl/workbook.xml",
            ".pptx": "ppt/presentation.xml",
        }

        try:
            with zipfile.ZipFile(file_object) as archive:
                return required[extension] in archive.namelist()
        except (zipfile.BadZipFile, OSError):
            return False
        finally:
            file_object.seek(0)

    return False


# ----------------------------------
# UPLOAD FILE TO AWS S3
# ----------------------------------

@router.post("/upload", status_code=201)
def upload_file(
    file: UploadFile = File(...),
    folder_id: int | None = Query(default=None, gt=0),
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    validate_folder(folder_id, current_user, db)

    filename = (
        (file.filename or "")
        .replace("\\", "/")
        .split("/")[-1]
        .strip()
    )

    if (
        not filename
        or filename in {".", ".."}
        or len(filename) > 200
        or any(ord(c) < 32 for c in filename)
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid filename",
        )

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="File type is not allowed",
        )

    unique_name = f"{uuid4().hex}{extension}"
    uploaded_location = None
    file_size = 0

    try:
        with SpooledTemporaryFile(
            max_size=2 * 1024 * 1024,
            mode="w+b",
        ) as temporary_file:

            while True:
                chunk = file.file.read(CHUNK_SIZE)

                if not chunk:
                    break

                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Maximum file size is 10 MB",
                    )

                temporary_file.write(chunk)

            if file_size == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Empty files are not allowed",
                )

            temporary_file.seek(0)

            if not validate_content(
                temporary_file,
                extension,
            ):
                raise HTTPException(
                    status_code=400,
                    detail="File content does not match its type",
                )

            temporary_file.seek(0)

            if STORAGE_BACKEND == "s3":
                key = f"uploads/{unique_name}"

                uploaded_location = upload_to_s3(
                    temporary_file,
                    key,
                    file_size,
                    filename,
                )

            elif STORAGE_BACKEND == "local":
                LOCAL_STORAGE.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                destination = LOCAL_STORAGE / unique_name

                with destination.open("xb") as output:
                    while True:
                        chunk = temporary_file.read(CHUNK_SIZE)

                        if not chunk:
                            break

                        output.write(chunk)

                uploaded_location = str(destination)

            else:
                raise HTTPException(
                    status_code=500,
                    detail="Unknown storage backend",
                )

        new_file = FileModel(
            filename=filename,
            filepath=uploaded_location,
            owner_email=current_user,
            folder_id=folder_id,
        )

        db.add(new_file)
        db.commit()
        db.refresh(new_file)

        return {
            "message": "File uploaded successfully",
            "id": new_file.id,
            "filename": filename,
            "folder_id": folder_id,
            "size_bytes": file_size,
            "storage": STORAGE_BACKEND,
            "owner": current_user,
        }

    except Exception:
        db.rollback()

        if uploaded_location is not None:
            try:
                delete_stored_file(uploaded_location)
            except Exception:
                pass

        raise

    finally:
        file.file.close()


# ----------------------------------
# LIST MY FILES
# ----------------------------------

@router.get("/my-files")
def get_my_files(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    files = db.query(FileModel).filter(
        FileModel.owner_email == current_user,
    ).order_by(FileModel.id.desc()).all()

    return [
        {
            "id": item.id,
            "filename": item.filename,
            "folder_id": item.folder_id,
            "storage": (
                "s3"
                if item.filepath.startswith("s3://")
                else "local"
            ),
        }
        for item in files
    ]


# ----------------------------------
# DOWNLOAD FILE
# ----------------------------------

@router.get("/{file_id}/download")
def download_file(
    file_id: int,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_file = find_owned_file(
        file_id,
        current_user,
        db,
    )

    return get_download_response(
        db_file.filepath,
        db_file.filename,
    )


# ----------------------------------
# MOVE FILE TO FOLDER
# ----------------------------------

@router.patch("/{file_id}/move")
def move_file(
    file_id: int,
    data: FileMove,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_file = find_owned_file(
        file_id,
        current_user,
        db,
    )

    validate_folder(
        data.folder_id,
        current_user,
        db,
    )

    db_file.folder_id = data.folder_id

    db.commit()
    db.refresh(db_file)

    return {
        "message": "File moved successfully",
        "id": db_file.id,
        "filename": db_file.filename,
        "folder_id": db_file.folder_id,
    }


# ----------------------------------
# DELETE FILE
# ----------------------------------

@router.delete("/{file_id}")
def delete_file(
    file_id: int,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_file = find_owned_file(
        file_id,
        current_user,
        db,
    )

    other_reference = db.query(FileModel.id).filter(
        FileModel.filepath == db_file.filepath,
        FileModel.id != db_file.id,
    ).first()

    if other_reference:
        raise HTTPException(
            status_code=409,
            detail="Storage path is shared by another record",
        )

    filename = db_file.filename
    filepath = db_file.filepath

    try:
        db.delete(db_file)
        db.flush()

        delete_stored_file(filepath)

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "File deleted successfully",
        "id": file_id,
        "filename": filename,
    }
