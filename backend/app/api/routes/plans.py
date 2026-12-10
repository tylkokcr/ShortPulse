"""The plan a video is made from, shown to its owner before anything is spent.

The studio used to go from a topic straight to a render: the first time
somebody saw who was in their story was when it was finished and paid
for. Now "make a plan" writes the first of the story planner's two calls
— the people, the places, what happens — and the studio shows it as a
card. Only the owner's "yes" creates the project, which carries this plan
(`ProjectConfig.story_plan`) so the render writes its shots from exactly
what was approved instead of planning again.

Free to call (one model call, two for a "what if?", which gathers its facts
first) and throttled by the API's rate limit like every other route.
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import current_user_id
from app.api.routes.projects import server_llm
from app.core.config import get_settings
from app.engines import script_engine, story_plan
from app.schemas.project import VideoLength
from app.services import art_styles, content_policy

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/plan", tags=["plan"])


class PlanRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=2000)
    format: Literal["free", "what_if", "story"] = "free"
    language: str = Field(default="en", max_length=12)
    video_length: VideoLength = VideoLength.SHORT
    art_style: str = Field(default="", max_length=40)
    # A story series' genre and setting, as typed on its form.
    genre: str | None = Field(default=None, max_length=80)
    setting: str | None = Field(default=None, max_length=80)


class PlanOut(BaseModel):
    plan: dict


@router.post("", response_model=PlanOut)
async def make_plan(
    request: PlanRequest,
    _user_id: str | None = Depends(current_user_id),
) -> PlanOut:
    try:
        content_policy.check_topic(request.topic, request.setting or "")
    except content_policy.Refused as refusal:
        raise HTTPException(
            status_code=422, detail={"error": refusal.code, "reason": refusal.reason}
        ) from refusal

    settings = get_settings()
    factual = request.format == "what_if"
    llm = await server_llm(settings, strong=True, factual=factual, temperature=0.8)
    lang = (request.language or "en").split("-")[0]
    try:
        facts = await script_engine.collect_facts(request.topic, llm) if factual else []
        plan = await story_plan.make_plan(
            story_plan.plan_request(
                request.topic,
                brief=script_engine.series_brief(request.genre, request.setting)
                if request.format == "story"
                else None,
                facts=facts,
            ),
            llm,
            format_brief=story_plan.format_brief(request.format),
            language_name=script_engine.LANGUAGE_NAMES.get(lang, lang),
            art_style=(
                art_styles.by_id(request.art_style).name
                if request.art_style
                else "the user's chosen style"
            ),
        )
    except Exception as exc:
        logger.warning("Planning failed", exc_info=True)
        raise HTTPException(status_code=503, detail="The plan could not be made. Try again.") from exc
    if not story_plan.usable_plan(plan):
        raise HTTPException(status_code=503, detail="The plan came back incomplete. Try again.")
    return PlanOut(plan=plan)
