"""Folders: a name and a colour a user files their videos under.

Every query is scoped by user_id, the folder's and the project's both, so
nobody can see, rename or fill a folder that is not theirs, nor move a
video that is not theirs into one of their own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import asyncpg

# The colours the picker offers; anything else is refused, so the client can
# map each one to a class instead of putting a stored string into a style.
COLORS = ("slate", "red", "orange", "amber", "green", "teal", "blue", "violet", "pink")
MAX_FOLDERS = 50


@dataclass
class Folder:
    id: str
    name: str
    color: str
    count: int


def _folder(row: Any) -> Folder:
    return Folder(id=str(row["id"]), name=row["name"], color=row["color"], count=row["count"])


async def list_folders(pool: asyncpg.Pool, user_id: str) -> list[Folder]:
    rows = await pool.fetch(
        """
        select f.id, f.name, f.color,
               (select count(*) from projects p where p.folder_id = f.id)::int as count
        from folders f where f.user_id = $1 order by f.created_at
        """,
        user_id,
    )
    return [_folder(r) for r in rows]


async def create_folder(pool: asyncpg.Pool, user_id: str, name: str, color: str) -> Folder | None:
    """None when the account already has MAX_FOLDERS."""
    row = await pool.fetchrow(
        """
        insert into folders (user_id, name, color)
        select $1, $2, $3
        where (select count(*) from folders where user_id = $1) < $4
        returning id, name, color, 0 as count
        """,
        user_id,
        name,
        color,
        MAX_FOLDERS,
    )
    return _folder(row) if row else None


async def update_folder(
    pool: asyncpg.Pool, user_id: str, folder_id: str, name: str | None, color: str | None
) -> Folder | None:
    row = await pool.fetchrow(
        """
        update folders set name = coalesce($3, name), color = coalesce($4, color)
        where id::text = $2 and user_id = $1
        returning id, name, color,
                  (select count(*) from projects p where p.folder_id = folders.id)::int as count
        """,
        user_id,
        folder_id,
        name,
        color,
    )
    return _folder(row) if row else None


async def delete_folder(pool: asyncpg.Pool, user_id: str, folder_id: str) -> bool:
    """The folder only; its videos go back to having none (on delete set null)."""
    result = await pool.execute(
        "delete from folders where id::text = $2 and user_id = $1", user_id, folder_id
    )
    return result.endswith(" 1")


async def move_projects(
    pool: asyncpg.Pool, user_id: str, project_ids: list[str], folder_id: str | None
) -> int | None:
    """Put the user's own projects in one of their folders, or in none.
    None when the folder is not theirs; otherwise how many moved."""
    if folder_id is not None:
        mine = await pool.fetchval(
            "select true from folders where id::text = $2 and user_id = $1", user_id, folder_id
        )
        if not mine:
            return None
    result = await pool.execute(
        """
        update projects set folder_id = $3::uuid
        where user_id = $1 and id::text = any($2::text[])
        """,
        user_id,
        project_ids,
        folder_id,
    )
    return int(result.rsplit(" ", 1)[-1])
