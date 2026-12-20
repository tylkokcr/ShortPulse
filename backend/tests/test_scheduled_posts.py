"""The planner: posts that wait for their time, then go out.

The release is the part that matters. A planned post released twice is a
video on somebody's channel twice; one never released is a promise to post
that silently isn't kept. Both are asserted against a real database,
because the guarantee lives in one SQL statement.

Needs the test Postgres (`docker start shortpulse-pg`); skips without it.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import asyncpg
import pytest
from fastapi import HTTPException

from app.api.routes import social as social_route
from app.schemas.project import ProjectConfig, ProjectStatus
from app.services import db, project_store, social_store

TEST_DSN = os.environ.get(
    "SHORTPULSE_TEST_DATABASE_URL",
    "postgresql://postgres:shortpulse@localhost:55432/shortpulse",
)


# --- checking the time asked for ---------------------------------------------


def test_now_is_no_time_at_all():
    assert social_route._plan_time(None) is None


def test_a_time_without_a_zone_is_refused():
    """19:00 on its own is the server's 19:00, which is nobody's."""
    with pytest.raises(HTTPException) as exc:
        social_route._plan_time(datetime.now() + timedelta(days=1))
    assert exc.value.status_code == 422


def test_the_past_and_the_far_future_are_refused():
    for when in (
        datetime.now(UTC) - timedelta(minutes=5),
        datetime.now(UTC) + timedelta(days=91),
    ):
        with pytest.raises(HTTPException):
            social_route._plan_time(when)


def test_a_local_time_is_kept_as_the_same_moment():
    from zoneinfo import ZoneInfo

    local = (datetime.now(UTC) + timedelta(days=2)).astimezone(ZoneInfo("Europe/Warsaw"))
    planned = social_route._plan_time(local)
    assert planned is not None and planned == local and planned.tzinfo == UTC


# --- against the database ----------------------------------------------------


@pytest.fixture(scope="module")
async def pool():
    try:
        p = await db.connect(TEST_DSN, min_size=1, max_size=5)
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.skip(f"no test Postgres at {TEST_DSN}: {exc}")
    await db.apply_migrations(p)
    yield p
    await db.disconnect()


@pytest.fixture(autouse=True)
def _postgres_backend(request):
    if "pool" not in request.fixturenames:
        yield
        return
    pool = request.getfixturevalue("pool")
    project_store.configure(pool)
    yield
    project_store.configure(None)


async def _setup(pool) -> tuple[str, str, str]:
    """A user with one finished video and one connected account."""
    user_id = str(
        await pool.fetchval(
            "insert into app_users (email) values ($1) returning id",
            f"{uuid.uuid4()}@example.test",
        )
    )
    config = ProjectConfig(topic="the moon")
    await project_store.create_project(config, user_id)
    await project_store.update_project(
        config.id, status=ProjectStatus.COMPLETE, output_path="/v.mp4"
    )
    connection_id = str(
        await pool.fetchval(
            """
            insert into social_connections
                (user_id, platform, external_account_id, display_name, access_token_enc)
            values ($1, 'youtube', $2, 'My channel', '\\x00')
            returning id
            """,
            user_id,
            uuid.uuid4().hex,
        )
    )
    return user_id, config.id, connection_id


async def _plan(pool, user_id, project_id, connection_id, when) -> str:
    post_id = await social_store.create_post(
        pool,
        project_id=project_id,
        connection_id=connection_id,
        user_id=user_id,
        title="t",
        description="d",
        hashtags=[],
        privacy="public",
        status="scheduled",
        scheduled_at=when,
    )
    assert post_id
    return post_id


async def test_a_planned_post_waits_until_its_time_and_is_released_once(pool):
    user_id, project_id, connection_id = await _setup(pool)
    when = datetime.now(UTC) + timedelta(hours=1)
    post_id = await _plan(pool, user_id, project_id, connection_id, when)

    assert post_id not in await social_store.release_due(pool, when - timedelta(minutes=1))
    # Not reloaded into the worker queue at startup, either.
    assert post_id not in await social_store.queued_post_ids(pool)

    assert post_id in await social_store.release_due(pool, when)
    assert post_id not in await social_store.release_due(pool, when + timedelta(minutes=5))
    post = await social_store.get_post(pool, post_id)
    assert post is not None and post.status == "queued"


async def test_the_planner_lists_it_with_its_account_and_time(pool):
    user_id, project_id, connection_id = await _setup(pool)
    when = datetime.now(UTC) + timedelta(days=3)
    post_id = await _plan(pool, user_id, project_id, connection_id, when)

    posts = await social_store.list_posts_for_user(
        pool, user_id, since=datetime.now(UTC) - timedelta(days=30)
    )
    planned = next(p for p in posts if p.id == post_id)
    assert planned.account_name == "My channel"
    assert planned.scheduled_at == when


async def test_moving_and_cancelling_only_touch_a_post_still_waiting(pool):
    user_id, project_id, connection_id = await _setup(pool)
    when = datetime.now(UTC) + timedelta(hours=2)
    post_id = await _plan(pool, user_id, project_id, connection_id, when)

    later = when + timedelta(days=1)
    assert await social_store.reschedule_post(pool, post_id, user_id, later)
    # Somebody else's post is not theirs to move or cancel.
    stranger = str(uuid.uuid4())
    assert not await social_store.reschedule_post(pool, post_id, stranger, when)
    assert not await social_store.cancel_post(pool, post_id, stranger)

    await social_store.release_due(pool, later)
    # Released: a worker may have it, so it can no longer be moved or dropped.
    assert not await social_store.reschedule_post(pool, post_id, user_id, later)
    assert not await social_store.cancel_post(pool, post_id, user_id)


async def test_one_video_cannot_be_planned_twice_for_one_account(pool):
    user_id, project_id, connection_id = await _setup(pool)
    assert not await social_store.has_pending_post(pool, project_id, connection_id)
    post_id = await _plan(
        pool, user_id, project_id, connection_id, datetime.now(UTC) + timedelta(hours=1)
    )
    assert await social_store.has_pending_post(pool, project_id, connection_id)

    # Cancelled, it can be planned again.
    assert await social_store.cancel_post(pool, post_id, user_id)
    assert not await social_store.has_pending_post(pool, project_id, connection_id)


async def test_the_queue_hands_released_posts_to_its_workers(pool, monkeypatch):
    from app.services.publish_manager import PublishQueue

    user_id, project_id, connection_id = await _setup(pool)
    when = datetime.now(UTC) + timedelta(minutes=30)
    post_id = await _plan(pool, user_id, project_id, connection_id, when)

    monkeypatch.setattr(db, "optional_pool", lambda: pool)
    queue = PublishQueue(SimpleNamespace(max_concurrent_publishes=1), {}, None)
    released = await queue.release_due(when)

    assert post_id in released
    assert queue._queue.qsize() >= 1
