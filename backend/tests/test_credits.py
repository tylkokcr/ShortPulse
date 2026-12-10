"""Credit ledger tests, run against a real Postgres.

These deliberately do not mock the database. The whole correctness claim of
the ledger — that concurrent debits cannot overspend — lives in Postgres
locking semantics, and a mock would assert nothing about it.

Start a database with:

    docker run -d --name shortpulse-pg \
        -e POSTGRES_PASSWORD=shortpulse -e POSTGRES_DB=shortpulse \
        -p 55432:5432 postgres:17-alpine

Tests skip (rather than fail) when no database is reachable, so the rest of
the suite still runs on a machine without Docker.
"""

from __future__ import annotations

import asyncio
import os
import uuid

import asyncpg
import pytest

from app.schemas.project import ProjectConfig, VideoLength, VisualMode
from app.services import credits, db

TEST_DSN = os.environ.get(
    "SHORTPULSE_TEST_DATABASE_URL",
    "postgresql://postgres:shortpulse@localhost:55432/shortpulse",
)


@pytest.fixture(scope="module")
async def pool():
    try:
        p = await asyncpg.create_pool(TEST_DSN, min_size=1, max_size=12)
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.skip(f"no test Postgres at {TEST_DSN}: {exc}")
    await db.apply_migrations(p)
    yield p
    await p.close()


@pytest.fixture
async def user(pool):
    """A fresh user per test, so balances never bleed between tests."""
    user_id = await pool.fetchval(
        "insert into app_users (email) values ($1) returning id",
        f"{uuid.uuid4()}@test.local",
    )
    yield str(user_id)
    await pool.execute("delete from app_users where id = $1", user_id)


async def _project(pool, user_id: str, cost: int = 0) -> str:
    pid = uuid.uuid4()
    await pool.execute(
        """
        insert into projects (id, user_id, status, config, credits_cost)
        values ($1, $2, 'draft', '{}'::jsonb, $3)
        """,
        pid,
        uuid.UUID(user_id),
        cost,
    )
    return str(pid)


# --- balances and grants ------------------------------------------------


async def test_new_user_starts_at_zero(pool, user):
    assert await credits.balance(pool, user) == 0


async def test_grant_then_spend_moves_balance(pool, user):
    await credits.grant(pool, user, 10)
    assert await credits.balance(pool, user) == 10

    remaining = await credits.spend(pool, user, 3)
    assert remaining == 7
    assert await credits.balance(pool, user) == 7


async def test_grant_is_idempotent_under_the_same_key(pool, user):
    # A payment webhook delivered twice must not double-credit.
    for _ in range(3):
        await credits.grant(pool, user, 100, reason="purchase", idempotency_key="stripe_evt_1")
    assert await credits.balance(pool, user) == 100


async def test_spending_more_than_the_balance_is_refused(pool, user):
    await credits.grant(pool, user, 5)
    with pytest.raises(credits.InsufficientCredits):
        await credits.spend(pool, user, 6)
    assert await credits.balance(pool, user) == 5


async def test_spend_is_idempotent_under_the_same_key(pool, user):
    await credits.grant(pool, user, 10)
    first = await credits.spend(pool, user, 4, idempotency_key="render_1")
    second = await credits.spend(pool, user, 4, idempotency_key="render_1")
    assert first == second == 6
    assert await credits.balance(pool, user) == 6


# --- the property that actually matters ---------------------------------


async def test_debits_for_one_user_serialize(pool, user):
    """A second debit for the same user must wait for the first to commit.

    This is the load-bearing test for double-spend safety, and it asserts
    the serialization directly instead of hoping a race shows up: while one
    transaction holds the per-user advisory lock, a second debit is made to
    block, and is only allowed to proceed once the first commits.

    An earlier version of this test just fired N concurrent debits and
    checked the balance. That version passed even with the advisory lock
    removed — without an artificial delay the read-check-write window is
    microseconds wide, so the race almost never materialises and the test
    silently proved nothing.
    """
    await credits.grant(pool, user, 5)

    async with pool.acquire() as holder, pool.acquire() as waiter:
        tx = holder.transaction()
        await tx.start()
        # Takes the advisory lock and holds it for the open transaction.
        await credits.spend(holder, user, 1, idempotency_key="holder")

        # Let Postgres abort the blocked wait server-side (SQLSTATE 57014)
        # rather than cancelling from the client, which leaves the
        # connection in a state the pool can't safely reuse.
        await waiter.execute("set statement_timeout = '500ms'")
        with pytest.raises(asyncpg.QueryCanceledError):
            await credits.spend(waiter, user, 1, idempotency_key="waiter")
        await waiter.execute("set statement_timeout = 0")

        await tx.commit()

    # Only the first debit ever committed.
    assert await credits.balance(pool, user) == 4


async def test_debits_for_different_users_do_not_block_each_other(pool):
    """Locking is per user, so unrelated users must stay parallel.

    Guards against 'fixing' the race with a global lock, which would be
    correct but would serialize every customer behind every other.
    """
    ids = []
    for _ in range(4):
        uid = await pool.fetchval(
            "insert into app_users (email) values ($1) returning id",
            f"{uuid.uuid4()}@test.local",
        )
        ids.append(str(uid))
        await credits.grant(pool, str(uid), 1)

    async with pool.acquire() as holder:
        tx = holder.transaction()
        await tx.start()
        await credits.spend(holder, ids[0], 1)  # holds ids[0]'s lock

        # Everyone else must get through while that lock is held.
        await asyncio.wait_for(
            asyncio.gather(*(credits.spend(pool, uid, 1) for uid in ids[1:])),
            timeout=5.0,
        )
        await tx.commit()

    for uid in ids:
        assert await credits.balance(pool, uid) == 0
        await pool.execute("delete from app_users where id = $1", uuid.UUID(uid))


async def test_parallel_debits_never_overspend(pool, user):
    """Smoke test: many concurrent debits, balance must not go negative.

    Weaker than the serialization test above (it can pass by luck), but it
    exercises the real concurrent path end to end.
    """
    await credits.grant(pool, user, 5)

    async def try_spend(n: int) -> bool:
        try:
            await credits.spend(pool, user, 1, idempotency_key=f"concurrent_{n}")
            return True
        except credits.InsufficientCredits:
            return False

    results = await asyncio.gather(*(try_spend(i) for i in range(20)))

    assert sum(results) == 5
    assert await credits.balance(pool, user) == 0


# --- refunds ------------------------------------------------------------


async def test_failed_render_is_refunded_once(pool, user):
    await credits.grant(pool, user, 10)
    project_id = await _project(pool, user, cost=3)
    await credits.spend(pool, user, 3, project_id=project_id)
    assert await credits.balance(pool, user) == 7

    assert await credits.refund_project(pool, project_id) == 3
    assert await credits.balance(pool, user) == 10

    # The failure handler and a reconciler may both call this.
    assert await credits.refund_project(pool, project_id) == 0
    assert await credits.balance(pool, user) == 10


async def test_concurrent_refunds_pay_out_once(pool, user):
    await credits.grant(pool, user, 10)
    project_id = await _project(pool, user, cost=4)
    await credits.spend(pool, user, 4, project_id=project_id)

    results = await asyncio.gather(
        *(credits.refund_project(pool, project_id) for _ in range(8))
    )

    assert sum(results) == 4, "a project must only ever be refunded once"
    assert await credits.balance(pool, user) == 10


async def test_refunding_an_uncharged_project_is_a_noop(pool, user):
    project_id = await _project(pool, user)
    assert await credits.refund_project(pool, project_id) == 0
    assert await credits.balance(pool, user) == 0


# --- charge corrections -------------------------------------------------
#
# For a render that finished but delivered less than was bought: the paid
# visual mode couldn't run and the pipeline fell back to stock footage.
# The video exists, so the price is corrected rather than refunded.


async def test_a_downgraded_render_is_charged_the_lower_price(pool, user):
    await credits.grant(pool, user, 10)
    project_id = await _project(pool, user, cost=3)
    await credits.spend(pool, user, 3, project_id=project_id)

    # fast_hybrid (3) delivered as stock_media (1).
    assert await credits.correct_charge(pool, project_id, 2) == 2
    assert await credits.balance(pool, user) == 9


async def test_a_correction_is_not_paid_twice(pool, user):
    await credits.grant(pool, user, 10)
    project_id = await _project(pool, user, cost=3)
    await credits.spend(pool, user, 3, project_id=project_id)

    for _ in range(4):
        await credits.correct_charge(pool, project_id, 2)

    assert await credits.balance(pool, user) == 9


async def test_a_corrected_render_that_then_fails_refunds_what_is_left(pool, user):
    """The interaction that makes the reason field matter.

    Writing the correction as a 'refund' would take the one-refund-per-
    project slot, and the real failure refund afterwards would silently
    pay out nothing — the user would be left paying for a video they never
    received. Writing it against the charge instead means the failure path
    returns exactly what is still held.
    """
    await credits.grant(pool, user, 10)
    project_id = await _project(pool, user, cost=3)
    await credits.spend(pool, user, 3, project_id=project_id)

    await credits.correct_charge(pool, project_id, 2)  # balance 9, holding 1
    assert await credits.refund_project(pool, project_id) == 1
    assert await credits.balance(pool, user) == 10, "the user must end up whole"


async def test_correcting_an_unknown_project_pays_nothing(pool, user):
    assert await credits.correct_charge(pool, str(uuid.uuid4()), 5) == 0
    assert await credits.balance(pool, user) == 0


# --- pricing ------------------------------------------------------------


def test_cost_scales_with_mode_and_length():
    def cfg(mode: VisualMode, length: VideoLength) -> ProjectConfig:
        return ProjectConfig(topic="t", visual_mode=mode, video_length=length)

    stock_short = credits.cost_for(cfg(VisualMode.STOCK_MEDIA, VideoLength.SHORT))
    hybrid_short = credits.cost_for(cfg(VisualMode.FAST_HYBRID, VideoLength.SHORT))
    hybrid_long = credits.cost_for(cfg(VisualMode.FAST_HYBRID, VideoLength.LONG))
    ai_short = credits.cost_for(cfg(VisualMode.AI_VIDEO, VideoLength.SHORT))

    # Ordering follows measured compute: stock < hybrid < ai_video.
    assert stock_short < hybrid_short < ai_short
    # Longer presets render more scenes, so they cost more.
    assert hybrid_long > hybrid_short
    assert stock_short >= 1, "every render costs at least one credit"


def test_the_sale_is_dated_and_starts_from_a_price_charged_for_30_days():
    """The Omnibus rule: the struck-through price must have been the
    lowest charged in the 30 days before the reduction. The regular
    prices went up on 2026-10-07, so the sale may not start before
    2026-11-06, and it has to end."""
    from datetime import UTC, datetime, timedelta

    from app.services import credits

    raised = datetime(2026, 10, 7, tzinfo=UTC)
    assert credits.SALE.starts - raised >= timedelta(days=30)
    assert credits.SALE.ends > credits.SALE.starts

    pack = credits.pack_by_id("creator")
    assert pack is not None and pack.sale_price_cents is not None
    before = credits.SALE.starts - timedelta(seconds=1)
    during = credits.SALE.starts
    after = credits.SALE.ends
    assert pack.price_now(before) == pack.price_cents
    assert pack.price_now(during) == pack.sale_price_cents < pack.price_cents
    assert pack.price_now(after) == pack.price_cents


def test_a_story_episode_is_priced_by_its_shots():
    """Two minutes of story is ~45 pictures and voices; at the per-video
    price it would cost less than it costs to make."""
    from app.schemas.project import ProjectConfig, ScriptFormat, VideoLength, VisualMode

    def price(mode, length, fmt=ScriptFormat.STORY):
        return credits.cost_for(
            ProjectConfig(topic="x", visual_mode=mode, video_length=length, script_format=fmt)
        )

    assert price(VisualMode.FAST_HYBRID, VideoLength.MEDIUM) == 40
    assert price(VisualMode.AI_VIDEO, VideoLength.MEDIUM) == 120
    assert price(VisualMode.FAST_HYBRID, VideoLength.SHORT) == 20
    # Other formats keep the per-video price.
    assert price(VisualMode.FAST_HYBRID, VideoLength.MEDIUM, ScriptFormat.OUTBREAK) == 12


# --- the free animated preview ------------------------------------------


async def test_one_free_preview_per_account_even_after_its_project_is_deleted(pool, user):
    from app.schemas.project import ProjectConfig

    assert credits.cost_for(ProjectConfig(topic="t", preview=True, visual_mode="ai_video")) == 0
    assert await credits.preview_available(pool, user)
    first = await _project(pool, user)
    assert await credits.take_preview(pool, user, first)
    assert not await credits.preview_available(pool, user)
    await pool.execute("delete from projects where id = $1", uuid.UUID(first))
    second = await _project(pool, user)
    assert not await credits.take_preview(pool, user, second)


async def test_a_failed_preview_gives_the_preview_back(pool, user):
    project = await _project(pool, user)
    assert await credits.take_preview(pool, user, project)
    assert await credits.release_preview(pool, project)
    assert await credits.preview_available(pool, user)
    assert not await credits.release_preview(pool, project)


async def test_the_days_previews_are_capped_across_accounts(pool, user, monkeypatch):
    today = await pool.fetchval(
        "select count(*) from free_previews where created_at > now() - interval '1 day'"
    )
    monkeypatch.setattr(credits, "PREVIEW_DAILY_CAP", today)
    assert not await credits.preview_available(pool, user)
    assert not await credits.take_preview(pool, user, await _project(pool, user))
