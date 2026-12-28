"""Folders: a user's own, and only their own.

Needs the test Postgres (`docker start shortpulse-pg`); skips without it.
"""

from __future__ import annotations

import os
import uuid

import asyncpg
import pytest
from pydantic import ValidationError

from app.api.routes.folders import FolderIn, FolderPatch
from app.schemas.project import ProjectConfig
from app.services import db, folders, project_store

TEST_DSN = os.environ.get(
    "SHORTPULSE_TEST_DATABASE_URL",
    "postgresql://postgres:shortpulse@localhost:55432/shortpulse",
)


def test_a_name_is_trimmed_and_a_colour_comes_from_the_palette():
    assert FolderIn(name="  Tatil   videoları ").name == "Tatil videoları"
    with pytest.raises(ValidationError):
        FolderIn(name="   ")
    with pytest.raises(ValidationError):
        FolderIn(name="x", color="url(evil)")
    assert FolderPatch(color="teal").name is None


@pytest.fixture(scope="module")
async def pool():
    try:
        p = await db.connect(TEST_DSN, min_size=1, max_size=5)
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.skip(f"no test Postgres at {TEST_DSN}: {exc}")
    await db.apply_migrations(p)
    project_store.configure(p)
    yield p
    project_store.configure(None)
    await db.disconnect()


async def _user(pool) -> str:
    return str(
        await pool.fetchval(
            "insert into app_users (email) values ($1) returning id", f"{uuid.uuid4()}@example.test"
        )
    )


async def _video(user_id: str) -> str:
    config = ProjectConfig(topic="the moon")
    await project_store.create_project(config, user_id)
    return config.id


async def test_filing_a_video_and_deleting_the_folder_keeps_the_video(pool):
    me = await _user(pool)
    video = await _video(me)
    folder = await folders.create_folder(pool, me, "Kediler", "teal")
    assert folder is not None

    assert await folders.move_projects(pool, me, [video], folder.id) == 1
    listed = await project_store.list_projects(me)
    assert listed[0].folder_id == folder.id
    assert (await folders.list_folders(pool, me))[0].count == 1

    assert await folders.delete_folder(pool, me, folder.id)
    project = await project_store.get_project(video)
    assert project is not None and project.folder_id is None


async def test_nobody_touches_another_accounts_folders_or_videos(pool):
    me, stranger = await _user(pool), await _user(pool)
    mine = await folders.create_folder(pool, me, "Benim", "slate")
    theirs = await folders.create_folder(pool, stranger, "Onların", "red")
    assert mine and theirs
    my_video, their_video = await _video(me), await _video(stranger)

    # Into someone else's folder: refused.
    assert await folders.move_projects(pool, me, [my_video], theirs.id) is None
    # Someone else's video into my folder: nothing moves.
    assert await folders.move_projects(pool, me, [their_video], mine.id) == 0
    assert await folders.update_folder(pool, me, theirs.id, "x", None) is None
    assert not await folders.delete_folder(pool, me, theirs.id)
    assert [f.name for f in await folders.list_folders(pool, me)] == ["Benim"]


async def test_an_account_has_a_ceiling(pool, monkeypatch):
    me = await _user(pool)
    monkeypatch.setattr(folders, "MAX_FOLDERS", 2)
    assert await folders.create_folder(pool, me, "a", "slate")
    assert await folders.create_folder(pool, me, "b", "slate")
    assert await folders.create_folder(pool, me, "c", "slate") is None
