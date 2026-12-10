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


async def test_a_story_series_is_planned_with_its_genre_and_setting(settings, monkeypatch):
    prompts = []

    async def fake_call_json(config, system, prompt, schema):
        prompts.append((system, prompt))
        return PLAN

    monkeypatch.setattr(script_engine, "call_json", fake_call_json)
    app = FastAPI()
    app.include_router(plans.router)
    async with _client(app) as c:
        r = await c.post("/api/plan", json={
            "topic": "Kocam her gece 3'te mutfağa iniyor", "format": "story",
            "language": "tr", "genre": "thriller", "setting": "Kadıköy"})
    assert r.status_code == 200
    system, prompt = prompts[0]
    assert "cliffhanger" in system
    assert "Kadıköy" in prompt


async def test_a_story_series_keeps_its_plan(projects_app):
    async with _client(projects_app) as c:
        first = await c.post("/api/projects", json={
            "topic": "t", "script_format": "story", "story_plan": PLAN})
    assert first.json()["config"]["story_plan"]["title"] == PLAN["title"]


def test_the_writer_is_given_the_approved_cast_exactly():
    renamed = {
        **PLAN,
        "characters": [{**PLAN["characters"][0], "name": "Zeynep"}, *PLAN["characters"][1:]],
    }
    text = script_engine.approved_plan(renamed)
    assert "Zeynep" in text
    assert PLAN["title"] in text
    assert PLAN["story"]["turn"] in text


async def test_the_story_writer_reads_the_plan_only_for_a_first_episode(monkeypatch):
    prompts = []

    async def fake_once(topic, config, raw, length, lang, mode, fmt, previous, brief, plan=None):
        prompts.append(plan)
        raise script_engine.ScriptGenerationError("stop")

    monkeypatch.setattr(script_engine, "_generate_script_once", fake_once)
    with pytest.raises(script_engine.ScriptGenerationError):
        await script_engine.generate_script(
            "t", LLMConfig(provider=LLMProvider.OPENAI, model="m"),
            script_format="story", plan=PLAN, max_attempts=1,
        )
    with pytest.raises(script_engine.ScriptGenerationError):
        await script_engine.generate_script(
            "t", LLMConfig(provider=LLMProvider.OPENAI, model="m"),
            script_format="free", plan=PLAN, max_attempts=1,
        )
    assert prompts == [PLAN, None]


async def test_a_preview_needs_an_account_and_an_approved_animated_plan(projects_app):
    async with _client(projects_app) as c:
        r = await c.post("/api/projects", json={
            "topic": "t", "structured_story": True, "story_plan": PLAN,
            "visual_mode": "ai_video", "preview": True})
    # No database here, so no account: never a free render.
    assert r.status_code == 422 and r.json()["detail"]["error"] == "preview_unavailable"


async def test_a_preview_is_the_opening_only(monkeypatch):
    from app.schemas.project import ProjectConfig
    from app.services import credits, render_manager
    from tests.test_story_plan import _beats

    script = story_plan.to_script("t", PLAN, _beats(10), VideoLength.SHORT, "free")

    async def fake_generate(**kwargs):
        return script

    monkeypatch.setattr(script_engine, "generate_script", fake_generate)
    config = ProjectConfig(topic="t", structured_story=True, visual_mode="ai_video", preview=True)
    out = await render_manager._write_script(config, None, render_manager.StageTimings())
    assert len(out.scenes) == credits.PREVIEW_BEATS
    assert not any(s.is_outro for s in out.scenes)
