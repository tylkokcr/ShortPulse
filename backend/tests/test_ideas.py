"""The ✨ button: one fresh topic, fitted to the format, in the video's language."""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI

from app.api.routes import ideas
from app.core import config as core_config
from app.engines import script_engine


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(core_config.get_settings(), "llm_provider", "ollama")
    application = FastAPI()
    application.include_router(ideas.router)
    return application


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def test_an_idea_in_the_videos_language_for_its_format(app, monkeypatch):
    seen = {}

    async def complete(config, system, prompt):
        seen.update(system=system, prompt=prompt, temperature=config.temperature)
        return {"topic": '  "Komşum her gece saat üçte balkonda birini bekliyor"  '}

    monkeypatch.setattr(script_engine, "complete_json", complete)
    async with _client(app) as client:
        body = {"format": "what_if", "language": "tr", "flavour": "science"}
        r = await client.post("/api/ideas", json=body)
    assert r.status_code == 200
    assert r.json()["topic"] == "Komşum her gece saat üçte balkonda birini bekliyor"
    assert "Turkish" in seen["system"] and "'what if" in seen["prompt"] and "science" in seen["prompt"]
    assert seen["temperature"] == 1.0


async def test_no_idea_is_a_503_not_an_empty_box(app, monkeypatch):
    async def empty(*args):
        return {"topic": ""}

    monkeypatch.setattr(script_engine, "complete_json", empty)
    async with _client(app) as client:
        r = await client.post("/api/ideas", json={})
    assert r.status_code == 503


async def test_a_story_idea_can_start_from_a_kept_trend_never_a_person(app, monkeypatch):
    from app.services import trends

    trends.configure(None)
    await trends._store.save_report("TR", "tr", 1, {"trends": [
        {"name": "Ünlü Şarkıcı", "kind": "person", "fits": "both", "status": "rising", "why": "x"},
        {"name": "Gece pazarları", "kind": "topic", "fits": "generate", "status": "rising",
         "why": "Herkes gece pazarı videosu çekiyor"},
    ]})
    assert await trends.idea_seeds("tr") == ["Gece pazarları — Herkes gece pazarı videosu çekiyor"]

    seen = {}

    async def complete(config, system, prompt):
        seen["prompt"] = prompt
        return {"topic": "Gece pazarında kaybolan bir anahtar"}

    monkeypatch.setattr(script_engine, "complete_json", complete)
    monkeypatch.setattr(ideas, "TREND_SHARE", 1.0)
    async with _client(app) as client:
        r = await client.post("/api/ideas", json={"format": "story", "language": "tr"})
    assert r.json()["trend"] == "Gece pazarları"
    assert "Gece pazarları" in seen["prompt"] and "Ünlü" not in seen["prompt"]
    trends.configure(None)


async def test_without_kept_trends_an_idea_is_an_angle(app, monkeypatch):
    from app.services import trends

    trends.configure(None)
    monkeypatch.setattr(ideas, "TREND_SHARE", 1.0)

    async def complete(config, system, prompt):
        return {"topic": "Bir fikir"}

    monkeypatch.setattr(script_engine, "complete_json", complete)
    async with _client(app) as client:
        r = await client.post("/api/ideas", json={"format": "free", "language": "pl"})
    assert r.status_code == 200 and r.json()["trend"] is None
