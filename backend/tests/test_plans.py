"""The studio's plan: made before anything is spent, and made from once approved."""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI

from app.api.routes import plans
from app.api.routes import projects as projects_route
from app.core import config as core_config
from app.engines import script_engine, story_plan, visual_engine
from app.schemas.project import LLMConfig, LLMProvider, VideoLength
from app.services import project_store
from tests.test_story_plan import PLAN, _beats


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


@pytest.fixture
def settings(monkeypatch):
    settings = core_config.get_settings()
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    return settings


async def test_the_plan_is_the_first_call_only_in_the_videos_language(settings, monkeypatch):
    calls = []

    async def fake_call_json(config, system, prompt, schema):
        calls.append((schema["name"], system))
        return PLAN

    monkeypatch.setattr(script_engine, "call_json", fake_call_json)
    app = FastAPI()
    app.include_router(plans.router)
    async with _client(app) as c:
        r = await c.post("/api/plan", json={"topic": "Fırıncının sırrı", "language": "tr"})
    assert r.status_code == 200
    assert r.json()["plan"]["characters"] == PLAN["characters"]
    assert [name for name, _ in calls] == ["story_plan"]
    assert "Turkish" in calls[0][1]


async def test_a_broken_plan_is_a_503(settings, monkeypatch):
    async def fake_call_json(*args):
        return {"title": "x"}

    monkeypatch.setattr(script_engine, "call_json", fake_call_json)
    app = FastAPI()
    app.include_router(plans.router)
    async with _client(app) as c:
        r = await c.post("/api/plan", json={"topic": "anything at all"})
    assert r.status_code == 503


async def test_an_approved_plan_is_written_from_not_planned_again(monkeypatch):
    calls = []
    edited = {**PLAN, "title": "Approved"}

    async def fake_call_json(config, system, prompt, schema):
        calls.append(schema["name"])
        assert "Approved" in prompt
        return _beats(11)

    monkeypatch.setattr(script_engine, "call_json", fake_call_json)
    plan, _ = await story_plan.plan_video(
        "t", LLMConfig(provider=LLMProvider.OPENAI, model="m"),
        language_name="English", video_length=VideoLength.SHORT, script_format="free",
        art_style="flat", plan=edited,
    )
    assert calls == ["story_beats"] and plan["title"] == "Approved"


@pytest.fixture
def projects_app(settings, monkeypatch):
    monkeypatch.setattr(visual_engine, "unavailable_reason", lambda mode, settings: None)
    monkeypatch.setattr(settings, "replicate_api_token", "r8_test")
    project_store.configure(None)
    app = FastAPI()
    app.include_router(projects_route.router)
    app.state.db_pool = None

    class _Queue:
        async def submit(self, project):
            pass

    app.state.render_queue = _Queue()
    return app


async def test_the_plan_is_kept_only_on_a_planned_story(projects_app):
    async with _client(projects_app) as c:
        kept = await c.post("/api/projects", json={
            "topic": "t", "structured_story": True, "story_plan": PLAN})
        dropped = await c.post("/api/projects", json={
            "topic": "t", "structured_story": False, "story_plan": PLAN})
        huge = await c.post("/api/projects", json={
            "topic": "t", "structured_story": True,
            "story_plan": {**PLAN, "padding": "x" * 30_000}})
    assert kept.json()["config"]["story_plan"]["title"] == PLAN["title"]
    assert dropped.json()["config"]["story_plan"] is None
    assert huge.status_code == 422
