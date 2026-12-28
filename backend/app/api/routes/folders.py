"""Folders for the library and the series. See services/folders."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.api.deps import db_pool, require_user_id
from app.services import folders

router = APIRouter(prefix="/api/folders", tags=["folders"])


class FolderOut(BaseModel):
    id: str
    name: str
    color: str
    count: int


def _name(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    if not value:
        raise ValueError("A folder needs a name")
    return value


def _color(value: str | None) -> str | None:
    if value is not None and value not in folders.COLORS:
        raise ValueError(f"Colour must be one of {', '.join(folders.COLORS)}")
    return value


class FolderPatch(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    color: str | None = None

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return _name(value)

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str | None) -> str | None:
        return _color(value)


class FolderIn(FolderPatch):
    name: str = Field(max_length=40)
    color: str = "slate"


class MoveIn(BaseModel):
    project_ids: list[str] = Field(min_length=1, max_length=200)
    # None takes them out of any folder.
    folder_id: str | None = None


def _pool(request: Request):
    pool = db_pool(request)
    if pool is None:
        # A self-hosted install without a database has no accounts to file for.
        raise HTTPException(status_code=404, detail="Folders need the database")
    return pool


@router.get("", response_model=list[FolderOut])
async def list_folders(request: Request, user_id: str = Depends(require_user_id)) -> list[FolderOut]:
    return [FolderOut(**f.__dict__) for f in await folders.list_folders(_pool(request), user_id)]


@router.post("", response_model=FolderOut, status_code=201)
async def create_folder(
    body: FolderIn, request: Request, user_id: str = Depends(require_user_id)
) -> FolderOut:
    folder = await folders.create_folder(_pool(request), user_id, body.name, body.color)
    if folder is None:
        raise HTTPException(status_code=409, detail=f"At most {folders.MAX_FOLDERS} folders")
    return FolderOut(**folder.__dict__)


@router.patch("/{folder_id}", response_model=FolderOut)
async def update_folder(
    folder_id: str, body: FolderPatch, request: Request, user_id: str = Depends(require_user_id)
) -> FolderOut:
    folder = await folders.update_folder(_pool(request), user_id, folder_id, body.name, body.color)
    if folder is None:
        raise HTTPException(status_code=404, detail="Folder not found")
    return FolderOut(**folder.__dict__)


@router.delete("/{folder_id}", status_code=204)
async def delete_folder(
    folder_id: str, request: Request, user_id: str = Depends(require_user_id)
) -> Response:
    if not await folders.delete_folder(_pool(request), user_id, folder_id):
        raise HTTPException(status_code=404, detail="Folder not found")
    return Response(status_code=204)


@router.post("/move")
async def move_projects(
    body: MoveIn, request: Request, user_id: str = Depends(require_user_id)
) -> dict:
    moved = await folders.move_projects(_pool(request), user_id, body.project_ids, body.folder_id)
    if moved is None:
        raise HTTPException(status_code=404, detail="Folder not found")
    return {"moved": moved}
