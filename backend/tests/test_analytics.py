"""The site's own visit counter: anonymous by construction, and the page
that reads it back only to the admins. DB parts run against the test
Postgres (see test_credits.py) and skip without it."""

from __future__ import annotations

import uuid

import pytest

from app.services import analytics, feedback
from tests.test_credits import _project, pool, user  # noqa: F401 - fixtures


def test_a_visitor_is_the_same_within_a_day_and_not_across_days():
    a = analytics.visitor("s", "1.2.3.4", "Firefox", day="2026-12-17")
    assert a == analytics.visitor("s", "1.2.3.4", "Firefox", day="2026-12-17")
    assert a != analytics.visitor("s", "1.2.3.4", "Firefox", day="2026-12-18")
    assert a != analytics.visitor("s", "1.2.3.5", "Firefox", day="2026-12-17")
    assert "1.2.3.4" not in a and len(a) == 16


def test_pages_are_counted_without_ids_queries_or_full_referrers():
    assert analytics.clean_path("/tr/project/8c1f8da6-dfcf-4f61-95df-b14bd6629697?x=1") == "/tr/project/:id"
    came = analytics.referrer_host("https://www.tiktok.com/@a/video/1?q=secret", "shortpulse.app")
    assert came == "tiktok.com"
    assert analytics.referrer_host("https://shortpulse.app/tr", "shortpulse.app") is None
    assert analytics.is_bot("Mozilla/5.0 (compatible; Googlebot/2.1)") and analytics.is_bot("")
    assert not analytics.is_bot("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Mobile Safari")
    assert analytics.device("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Mobile") == "mobile"


async def test_visits_steps_and_ratings_add_up(pool, user):  # noqa: F811
    me = f"admin-{uuid.uuid4()}@test.local"
    visitor = uuid.uuid4().hex[:16]
    await analytics.record_view(pool, path="/tr", visitor_id=visitor, referrer="tiktok.com",
                                source="tt", device_kind="mobile", locale="tr")
    await analytics.record_view(pool, path="/tr/login", visitor_id=visitor, referrer=None,
                                source=None, device_kind="mobile", locale="tr")
    assert await analytics.record_event(pool, name="signin_click", path="/tr", visitor_id=visitor)
    assert not await analytics.record_event(pool, name="anything", path="/tr", visitor_id=visitor)
    project = await _project(pool, user)
    await feedback.record(
        pool, project_id=project, user_id=user,
        entry=feedback.Feedback(rating="up", stars=5, note="harika"),
        visual_mode="ai_video", art_style="toon3d",
    )
    numbers = await analytics.summary(pool, 1, [me])
    assert numbers["visitors"] >= 1 and numbers["views"] >= 2 and numbers["login_visitors"] >= 1
    assert any(r["host"] == "tiktok.com" for r in numbers["referrers"])
    assert any(e["name"] == "signin_click" for e in numbers["events"])
    assert numbers["funnel"]["signups"] >= 1 and numbers["funnel"]["made_a_project"] >= 1
    assert any(c["note"] == "harika" and c["stars"] == 5 for c in numbers["comments"])
    await pool.execute("delete from page_views where visitor = $1", visitor)
    await pool.execute("delete from site_events where visitor = $1", visitor)
    mine = await feedback.for_project(pool, project, user)
    assert mine[0].stars == 5


async def test_the_counter_takes_a_visit_without_an_account():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.api.routes import analytics as route

    api = FastAPI()
    api.include_router(route.router)
    api.state.db_pool = None
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        answer = await client.post("/api/t", json={"k": "v", "p": "/tr"},
                                   headers={"user-agent": "Mozilla/5.0 Firefox"})
        stats = await client.get("/api/admin/stats")
    assert answer.status_code == 204
    assert stats.status_code in (401, 404)


@pytest.mark.parametrize("body", [{"stars": 4, "scene_index": 0}, {}])
def test_stars_are_for_the_whole_video_and_something_must_be_said(body):
    from app.api.routes.projects import FeedbackRequest

    request = FeedbackRequest(**body)
    assert request.rating is None


def test_an_email_is_shown_only_as_much_as_tells_accounts_apart():
    from app.services.analytics import mask_email

    assert mask_email("emirhan@gmail.com") == "em•••@gmail.com"
    assert mask_email(None) == "?"
    assert mask_email("not-an-email") == "?"


async def test_only_an_admin_gets_a_link_to_someone_elses_video(monkeypatch):
    """The watch button on the admin page mints a link to any user's video,
    so for anyone not in ADMIN_EMAILS the route must not exist."""
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.api.routes import analytics as route

    class Pool:
        async def fetchval(self, sql, *args):
            if "from app_users" in sql:
                return "someone@else.test"
            return True

    monkeypatch.setattr(route, "db_pool", lambda request: Pool())
    monkeypatch.setattr(route, "_admins", lambda: ["boss@test.local"])
    signer = SimpleNamespace(sign=lambda pid: ("tok", 0))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(media_signer=signer)))

    with pytest.raises(HTTPException) as exc:
        await route.admin_media("p1", request, user_id="u1")
    assert exc.value.status_code == 404

    monkeypatch.setattr(route, "_admins", lambda: ["someone@else.test"])
    media = await route.admin_media("p1", request, user_id="u1")
    assert media.url == "/api/projects/p1/download?token=tok"
