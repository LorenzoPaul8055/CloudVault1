
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.database.database import SessionLocal
from app.models.file import File as FileModel
from app.models.folder import Folder as FolderModel
from app.schemas.folder import FolderCreate, FolderMove, FolderRename


router = APIRouter(prefix="/folders", tags=["Folders"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def owned_folder(db: Session, email: str, folder_id: int) -> FolderModel:
    folder = db.query(FolderModel).filter(
        FolderModel.id == folder_id,
        FolderModel.owner_email == email,
    ).first()

    if folder is None:
        raise HTTPException(status_code=404, detail="Folder not found")

    return folder


def ensure_unique_name(
    db: Session,
    email: str,
    parent_id: int | None,
    name: str,
    exclude_id: int | None = None,
):
    query = db.query(FolderModel).filter(
        FolderModel.owner_email == email,
        FolderModel.parent_id == parent_id,
        FolderModel.name == name,
    )

    if exclude_id is not None:
        query = query.filter(FolderModel.id != exclude_id)

    if query.first() is not None:
        raise HTTPException(
            status_code=409,
            detail="A folder with this name already exists here",
        )


def folder_result(folder: FolderModel) -> dict:
    return {
        "id": folder.id,
        "name": folder.name,
        "parent_id": folder.parent_id,
    }


def list_contents(db: Session, email: str, parent_id: int | None) -> dict:
    subfolders = db.query(FolderModel).filter(
        FolderModel.owner_email == email,
        FolderModel.parent_id == parent_id,
    ).order_by(FolderModel.name, FolderModel.id).all()

    files = db.query(FileModel).filter(
        FileModel.owner_email == email,
        FileModel.folder_id == parent_id,
    ).order_by(FileModel.filename, FileModel.id).all()

    return {
        "folders": [folder_result(item) for item in subfolders],
        "files": [
            {
                "id": item.id,
                "filename": item.filename,
                "folder_id": item.folder_id,
            }
            for item in files
        ],
    }


@router.post("", status_code=201)
def create_folder(
    data: FolderCreate,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if data.parent_id is not None:
        owned_folder(db, current_user, data.parent_id)

    ensure_unique_name(db, current_user, data.parent_id, data.name)

    folder = FolderModel(
        name=data.name,
        owner_email=current_user,
        parent_id=data.parent_id,
    )

    db.add(folder)

    try:
        db.commit()
        db.refresh(folder)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Folder name already exists here",
        )

    return {
        "message": "Folder created",
        "folder": folder_result(folder),
    }


@router.get("/root")
def get_root_contents(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {
        "location": "root",
        **list_contents(db, current_user, None),
    }


@router.get("/tree")
def get_folder_tree(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folders = db.query(FolderModel).filter(
        FolderModel.owner_email == current_user,
    ).order_by(FolderModel.name, FolderModel.id).all()

    nodes = {
        folder.id: {
            **folder_result(folder),
            "children": [],
        }
        for folder in folders
    }

    roots = []

    for folder in folders:
        if folder.parent_id is None:
            roots.append(nodes[folder.id])
        elif folder.parent_id in nodes:
            nodes[folder.parent_id]["children"].append(
                nodes[folder.id]
            )

    return roots


@router.get("/{folder_id}/contents")
def get_folder_contents(
    folder_id: int,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = owned_folder(db, current_user, folder_id)

    return {
        "location": folder_result(folder),
        **list_contents(db, current_user, folder_id),
    }


@router.patch("/{folder_id}/rename")
def rename_folder(
    folder_id: int,
    data: FolderRename,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = owned_folder(db, current_user, folder_id)

    ensure_unique_name(
        db, current_user, folder.parent_id, data.name, folder.id
    )

    folder.name = data.name

    try:
        db.commit()
        db.refresh(folder)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Folder name already exists here",
        )

    return {
        "message": "Folder renamed",
        "folder": folder_result(folder),
    }


@router.patch("/{folder_id}/move")
def move_folder(
    folder_id: int,
    data: FolderMove,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = owned_folder(db, current_user, folder_id)

    if data.parent_id is not None:
        destination = owned_folder(
            db, current_user, data.parent_id
        )

        visited = set()

        while destination is not None:
            if destination.id == folder.id:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Cannot move a folder inside itself "
                        "or its descendants"
                    ),
                )

            if destination.id in visited:
                raise HTTPException(
                    status_code=409,
                    detail="Invalid folder hierarchy",
                )

            visited.add(destination.id)

            if destination.parent_id is None:
                break

            destination = owned_folder(
                db, current_user, destination.parent_id
            )

    ensure_unique_name(
        db, current_user, data.parent_id, folder.name, folder.id
    )

    folder.parent_id = data.parent_id

    try:
        db.commit()
        db.refresh(folder)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Unable to move folder here",
        )

    return {
        "message": "Folder moved",
        "folder": folder_result(folder),
    }


@router.delete("/{folder_id}")
def delete_empty_folder(
    folder_id: int,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = owned_folder(db, current_user, folder_id)

    has_subfolders = db.query(FolderModel.id).filter(
        FolderModel.parent_id == folder_id,
        FolderModel.owner_email == current_user,
    ).first() is not None

    has_files = db.query(FileModel.id).filter(
        FileModel.folder_id == folder_id,
        FileModel.owner_email == current_user,
    ).first() is not None

    if has_subfolders or has_files:
        raise HTTPException(
            status_code=409,
            detail=(
                "Folder is not empty. "
                "Move or delete its contents first"
            ),
        )

    db.delete(folder)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Folder is not empty",
        )

    return {
        "message": "Empty folder deleted",
        "id": folder_id,
    }
