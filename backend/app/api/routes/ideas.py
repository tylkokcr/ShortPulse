"""One fresh topic, for the ✨ button beside the topic box.

The studio used to offer four fixed example topics under the box. They
were the same four for everyone and read as "pick one of ours" rather than
"say what you want", and the owner had them taken out. This writes one new
topic each press instead, fitted to the format (and its kind or genre) and
in the video's language — a nudge for someone with no idea yet, which they
can edit or press again.

Variety comes from the request, not only the temperature: each call is
given a random angle and a random twist, so ten presses are ten different
stories rather than ten wordings of the likeliest one. About half the
presses for a story start instead from something trending in the
language's country right now (services/trends.idea_seeds, read from the
analysis already kept for the trends section), told as fiction.
"""

from __future__ import annotations

import logging
import random
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.engines import script_engine
from app.schemas.project import LLMConfig, LLMProvider
from app.services import trends

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ideas", tags=["ideas"])

# Where a story can come from: drawn one per press.
ANGLES = (
    "a family secret", "a neighbour", "school or university", "a first job", "a long trip",
    "a phone or a message", "an old object found at home", "a pet", "a small town",
    "a big city at night", "a wedding or a celebration", "a hospital", "a train, bus or plane",
    "a sport or a competition", "food or a restaurant", "money or a debt", "a friendship",
    "a first love", "grandparents", "a power cut or a storm", "a mistake at work",
    "the sea or a beach", "a forest or a mountain", "the internet or a game", "a stranger",
)
TWISTS = (
    "an unexpected twist at the end", "a funny misunderstanding", "a mystery the viewer wants solved",
    "a hard choice the viewer would argue about", "a race against time", "a heartwarming turn",
    "something that should be impossible", "a secret slowly revealed",
)

_FORMAT_ASK = {
    "free": "a short vertical video told as a story with a main character",
    "what_if": "a 'what if…?' video: one change to the world and its consequences",
    "story": "the first episode of a short serialized story with a few recurring characters",
}


class IdeaRequest(BaseModel):
    format: Literal["free", "what_if", "story"] = "free"
    language: str = Field(default="en", max_length=12)
    # A What if?'s kind (place, science, history, life) or a story's genre.
    flavour: str | None = Field(default=None, max_length=40)


class IdeaOut(BaseModel):
    topic: str
    # The trend it started from, when it started from one.
    trend: str | None = None


# How often a story idea starts from a current trend rather than an angle.
TREND_SHARE = 0.5


@router.post("", response_model=IdeaOut)
async def random_idea(request: IdeaRequest) -> IdeaOut:
    settings = get_settings()
    lang = (request.language or "en").split("-")[0]
    language = script_engine.LANGUAGE_NAMES.get(lang, "English")
    flavour = f" It is a {request.flavour} one." if request.flavour else ""
    system = (
        "You come up with one idea for a short social-media video. Reply as JSON "
        '{"topic": "..."}: the idea in one sentence of at most 110 characters, in '
        f"{language}, written the way a person would type it into a box — concrete, "
        "specific, with a hook (a person, a place, a strange detail). No hashtags, no quotes, "
        "no emoji. Nothing about real living people, gore, or children in danger."
    )
    seeds = (
        await trends.idea_seeds(lang)
        if request.format in ("free", "story") and random.random() < TREND_SHARE
        else []
    )
    seed = random.choice(seeds) if seeds else None
    start = (
        f"Start from what people in that country are watching right now: {seed}. Turn it "
        "into an everyday fictional story of its own — invented people, no brands, no real "
        "names"
        if seed
        else f"Start from {random.choice(ANGLES)}"
    )
    prompt = (
        f"Make it {_FORMAT_ASK[request.format]}.{flavour} {start}, "
        f"with {random.choice(TWISTS)}."
    )
    config = LLMConfig(
        provider=LLMProvider(settings.llm_provider),
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        api_key=settings.openai_api_key,
        temperature=1.0,
    )
    try:
        parsed = await script_engine.complete_json(config, system, prompt)
    except Exception as exc:
        logger.warning("Could not write a random idea", exc_info=True)
        raise HTTPException(status_code=503, detail="Could not come up with an idea right now") from exc
    topic = " ".join(str(parsed.get("topic") or "").split()).strip("\"'“”")[:200]
    if not topic:
        raise HTTPException(status_code=503, detail="Could not come up with an idea right now")
    return IdeaOut(topic=topic, trend=seed.split(" — ")[0] if seed else None)
