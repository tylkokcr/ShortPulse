"""A video planned as a story before a line of it is written.

The free and "what if?" formats used to be written in one call: lines and
picture prompts together, each scene on its own. What came back read as a
list of facts about the topic over pictures of the topic — the same person
a different person in every shot, a picture of "Rome" over a line about a
baker opening his shop, no shot following from the last.

Here the writer works in two passes, each answered in a fixed JSON shape
(OpenAI structured outputs, so nothing has to be repaired afterwards):

1. The plan: the story's arc (setup, conflict, rising, turn, resolution),
   the people in it with a look that never changes, the places it happens
   in, one look for the whole video, and who narrates.
2. The beats: one shot each — one spoken sentence, who is on screen, where,
   the one concrete thing that happens in the picture, and an optional
   label over it ("3 WEEKS EARLIER").

The narration is the beats' sentences in order; the picture prompt is
assembled here from the beat's action and the plan's fixed descriptions
(compose_visual_prompt), never from the spoken line. The result is the
same ScriptOutput a story series makes, so it is drawn by the same
machinery: one sheet per person and one plate per place, drawn once, every
shot drawn from them (render_manager, visual_engine._story_shot_input).

Behind ProjectConfig.structured_story; without it nothing here runs.
"""

from __future__ import annotations

import json
import logging
import re

from pydantic import ValidationError

from app.schemas.project import (
    CastMember,
    Choice,
    GraphicCounter,
    LLMConfig,
    Location,
    NameCard,
    PhoneScreen,
    Scene,
    SceneAudio,
    SceneGraphic,
    SceneVisual,
    ScriptOutput,
    VideoLength,
)

logger = logging.getLogger(__name__)

# More, shorter shots than the one-call formats: one sentence and one event
# each, about three seconds.
BEATS_BY_LENGTH: dict[VideoLength, tuple[int, int]] = {
    VideoLength.SHORT: (10, 13),
    VideoLength.MEDIUM: (15, 19),
    VideoLength.LONG: (20, 24),
}

SHOTS = ("close", "medium", "wide")
GENDERS = ("woman", "man", "girl", "boy")
NARRATORS = ("woman", "man", "older_woman", "older_man")
# Who tells it: "I" (the main character), "you" (the viewer is the main
# character — "Havalimanından kalkan son taksidesin"), or a storyteller.
POVS = ("first", "second", "third")


def _nullable(kind: str) -> dict:
    return {"type": [kind, "null"]}


def _strict(properties: dict) -> dict:
    """An object in a strict schema: every key required, no others (a key
    the model may leave empty is typed nullable instead)."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _tones() -> list[str]:
    from app.engines.script_engine import TONES

    return list(TONES)


def _moods() -> list[str]:
    from app.engines.script_engine import MUSIC_MOODS

    return list(MUSIC_MOODS)


def plan_schema() -> dict:
    return {
        "name": "story_plan",
        "strict": True,
        "schema": _strict({
            "title": {"type": "string"},
            "story": _strict({
                "setup": {"type": "string"},
                "conflict": {"type": "string"},
                "rising": {"type": "string"},
                "turn": {"type": "string"},
                "resolution": {"type": "string"},
            }),
            "narrator": {"type": "string", "enum": list(NARRATORS)},
            "pov": {"type": "string", "enum": list(POVS)},
            "characters": {
                "type": "array",
                "items": _strict({
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "role": {"type": "string"},
                    "gender": {"type": "string", "enum": list(GENDERS)},
                    "age": {"type": "integer"},
                    "look": {"type": "string"},
                    "traits": {"type": "array", "items": {"type": "string"}},
                    "introduce": {"type": "boolean"},
                }),
            },
            "counter": {
                "anyOf": [
                    _strict({
                        "label": {"type": "string"},
                        "start": {"type": "integer"},
                        "end": {"type": "integer"},
                    }),
                    {"type": "null"},
                ],
            },
            "locations": {
                "type": "array",
                "items": _strict({"id": {"type": "string"}, "look": {"type": "string"}}),
            },
            "style": {"type": "string"},
            "music_mood": {"type": "string", "enum": _moods()},
            "keep_out": {"type": "string"},
        }),
    }


def beats_schema() -> dict:
    return {
        "name": "story_beats",
        "strict": True,
        "schema": _strict({
            "beats": {
                "type": "array",
                "items": _strict({
                    "narration": {"type": "string"},
                    "speaker": {"type": "string"},
                    "tone": {"type": "array", "items": {"type": "string", "enum": _tones()}},
                    "characters_on_screen": {"type": "array", "items": {"type": "string"}},
                    "location_id": _nullable("string"),
                    "shot": {"type": "string", "enum": list(SHOTS)},
                    "action": {"type": "string"},
                    "state_change": _nullable("string"),
                    "overlay_label": _nullable("string"),
                    "phone": {
                        "anyOf": [
                            _strict({
                                "sender": {"type": "string"},
                                "messages": {"type": "array", "items": {"type": "string"}},
                            }),
                            {"type": "null"},
                        ],
                    },
                }),
            },
            "choice": {
                "anyOf": [
                    _strict({
                        "question": {"type": "string"},
                        "a": {"type": "string"},
                        "b": {"type": "string"},
                    }),
                    {"type": "null"},
                ],
            },
            "call_to_action": _nullable("string"),
            "post": _strict({
                "title": {"type": "string"},
                "description": {"type": "string"},
                "hashtags": {"type": "array", "items": {"type": "string"}},
            }),
        }),
    }


_FORMAT_BRIEF = {
    "free": (
        "Tell the topic as a story: one person we follow (or a few), something they want or "
        "fear, and what happens to them. A topic that is about facts is still told through "
        "someone living them."
    ),
    "what_if": (
        "A 'what if?' told as a story: the change happens in the first line, then one person "
        "we follow lives its consequences, each bigger and further in time than the last. Use "
        "only the verified facts given; never invent numbers."
    ),
    "story": (
        "The first episode of a fictional drama series told in the first person by its main "
        "character: a strange everyday detail hooks the viewer, two to four people whose "
        "relationships carry the tension, and an ending that stops on a cliffhanger the next "
        "episode picks up. Suspense, never gore; no real people."
    ),
}

PLAN_SYSTEM = """\
You plan short vertical videos told as stories, like the faceless animated \
story accounts on Instagram and TikTok: one person we follow, a few places \
that stay the same, and every shot showing one thing happening.

{brief}

Write the plan only — no lines yet. The title, the story sentences and each \
role are in {language}: the owner reads this plan and approves it before \
anything is made.
- story: one sentence each for setup, conflict, rising, turn and resolution. \
The turn is a surprise the viewer did not see coming; the resolution lands \
it or leaves one question hanging.
- characters: 1 to 3 people, the first the one we follow. id is a short \
lowercase slug. name in {language}. look is in English and never changes: \
age, build, skin tone, hair (colour, length, style), clothes with their \
colours, one distinctive detail. Never a celebrity or a real person.
- locations: 1 to 4 places, id a short lowercase slug, look in English: the \
room or place, its main furniture or landmarks, colours and light.
- style: one English sentence of palette and lighting kept for the whole \
video (the drawing style itself is chosen separately: {art_style}).
- pov: how it is told. "second" puts the viewer in it ("You are on the \
last taxi out of the airport…") — the strongest for a dare, a choice, a \
what-if or anything that happens TO someone; "first" for a confession or \
a secret ("My husband goes down to the kitchen at 3 a.m."); "third" for a \
story about someone else.
- narrator: the voice that tells it; with pov "first" it matches the main \
character.
- characters: also traits — two short traits in {language}, shown on the \
card that introduces them (in English "Arrogant", "Reckless"); and introduce — true \
for the people worth a name card the first time they appear (the main \
characters), false for the viewer themselves in a "second" pov story and \
for walk-ons.
- counter: a number that changes over the story when it drives the \
tension — minutes left, days, money, people — shown in a corner the whole \
time and counting from start to end (label "MINUTES LEFT", 35 → 0). The \
label is upper case, in {language} and at most 20 characters (it sits in \
a corner). null when nothing is \
counted; never invent one for decoration.
- keep_out: things that must never be drawn, comma-separated, or "".
- No gore, no harm to children, no sexual content, no real people.
"""

BEATS_SYSTEM = """\
You turn a story plan into {low}-{high} shots of a vertical video, in order. \
Each shot is one beat of the story and the narration is nothing but these \
beats read one after another.

For each shot:
- narration: ONE sentence in {language}, spoken aloud, 4-14 words. Written \
to be heard: plain words, short, rhythm, a pause (…) where a storyteller \
would breathe. The first shot is the hook — the strangest or most \
gripping moment, in medias res. Never repeat what the last shot said. \
Never describe the picture; move the story on.
- speaker: "narrator" for narration. When a character says something \
out loud, give the words a shot of their own: speaker is that \
character's id and narration is exactly what they say — no "she said", \
no quotation marks. A spoken line is short (2-10 words) and the speaker \
is usually in characters_on_screen. About one shot in four is a spoken \
line; a story with nobody to talk to has none. The narrator never \
repeats what a line just said.
- tone: 1-2 delivery tags for how this line is acted (the voice reads them). \
Vary them with the story: a calm setup, tension rising, a shocked turn.
- characters_on_screen: ids of the plan's characters visible in the \
picture, at most 2. Empty when the shot is of a thing or a place.
- location_id: one of the plan's location ids, or null for a shot elsewhere.
- shot: close (a face or an object fills the frame), medium (waist up, \
part of the room) or wide (the whole place). Vary them like an edit: wide \
when arriving somewhere, close on reactions and objects that matter.
- action: in English, the ONE concrete thing visible in this exact moment \
— who does what with what, their expression, what the camera sees. Not the \
topic, the event. Refer to people only as "the woman", "the man", "the \
girl", "the boy" — never by name, never their looks (those are added \
from the plan). No text, signs or captions in the picture. \
It must be drawable as ONE still frame: a single pose, not two things \
happening at once ("while", "as") and not something that almost happens \
("nearly spills", "about to fall") — a picture model merges those into \
nonsense (coffee poured into a folder). Say where each person physically \
is: "standing on the floor at the end of the boardroom table", never "at \
the head of the table" alone, which gets drawn as standing on it. Hands \
use objects the ordinary way: a cup is held or drunk from, papers are held \
or read.
- state_change: in English, what is different from now on (the glass is \
broken, it is night, the door is open), or null.
- overlay_label: a short on-screen label in {language}, upper case, ONLY \
on the shot where time jumps (in English these would be "3 WEEKS \
EARLIER", "THAT NIGHT", "THE NEXT MORNING"; write them in {language}), at \
most 4 in the video; else null. Never a place name: \
a label stays on screen until the next one, and "ON DECK" stayed over the \
cabin scenes that followed. The picture already shows where we are.

- phone: when a message, a call or a notification is part of the story, \
the phone held up to the viewer — sender as it shows on the screen \
("Mom", "Unknown number" — in {language}) and 1-3 short messages (max 50 characters \
each) in {language}; at most 2 shots in the video. Else null. The action \
of that shot is then a hand holding the phone, its screen unreadable.

Write in {pov} person throughout ("ben" / "sen" / "o", in {language}).

Then choice: end on a decision the viewer would argue about, when the \
story allows one — a question (max 40 characters, in {language}) and two \
answers a and b (max 24 characters each), and the last shot's narration \
asks it. Null for a story that ends on its own. Then call_to_action (one \
short line in {language}, or null) and post: a title, a description and \
5-8 hashtags in {language} for publishing.
"""


def format_brief(script_format: str) -> str:
    return _FORMAT_BRIEF.get(script_format, _FORMAT_BRIEF["free"])


def usable_plan(plan: object) -> bool:
    """Whether a plan sent back by the studio has what the beats need."""
    return (
        isinstance(plan, dict)
        and isinstance(plan.get("story"), dict)
        and isinstance(plan.get("characters"), list)
        and bool(plan["characters"])
        and isinstance(plan.get("locations"), list)
    )


async def make_plan(
    request: str,
    config: LLMConfig,
    *,
    format_brief: str,
    language_name: str,
    art_style: str,
) -> dict:
    """The first of the two calls: who, where, and what happens."""
    from app.engines.script_engine import call_json

    return await call_json(
        config,
        PLAN_SYSTEM.format(brief=format_brief, language=language_name, art_style=art_style),
        request,
        plan_schema(),
    )


def plan_request(topic: str, brief: str | None = None, facts: list[str] | None = None) -> str:
    request = f"Topic: {topic}"
    if brief:
        request += f"\n{brief}"
    if facts:
        request += "\n\nVerified facts — the only factual claims allowed:\n" + "\n".join(
            f"- {f}" for f in facts
        )
    return request


async def plan_video(
    topic: str,
    config: LLMConfig,
    *,
    language_name: str,
    video_length: VideoLength,
    script_format: str,
    art_style: str,
    brief: str | None = None,
    facts: list[str] | None = None,
    plan: dict | None = None,
) -> tuple[dict, dict]:
    """The plan and the beats, as the model returned them.

    `plan`: one already made and approved (make_plan) — only the beats are
    written, from it."""
    from app.engines.script_engine import call_json

    request = plan_request(topic, brief, facts)
    if not usable_plan(plan):
        plan = await make_plan(
            request, config, format_brief=format_brief(script_format), language_name=language_name,
            art_style=art_style,
        )
    assert plan is not None
    low, high = BEATS_BY_LENGTH[video_length]
    beats = await call_json(
        config,
        BEATS_SYSTEM.format(
            low=low, high=high, language=language_name,
            pov=plan.get("pov") if plan.get("pov") in POVS else "third",
        ),
        request + "\n\nThe plan:\n" + json.dumps(plan, ensure_ascii=False),
        beats_schema(),
    )
    return plan, beats


_SHOT_WORDS = {
    "close": "Close-up shot",
    "medium": "Medium shot",
    "wide": "Wide establishing shot",
}


def compose_visual_prompt(
    action: str,
    shot: str,
    people: list[CastMember],
    place: Location | None,
    style: str,
    state: str | None = None,
) -> str:
    """The picture prompt: the shot size, the event, who is in it as they
    always look, where, and the video's one palette. Never the narration:
    a spoken line is about the story, and drawn it showed the topic."""
    parts = [f"{_SHOT_WORDS.get(shot, 'Medium shot')}: {action.strip().rstrip('.')}"]
    for member in people:
        who = member.gender or "person"
        parts.append(f"the {who} is {_age(member)}{member.look}")
    if len(people) == 2:
        parts.append("only these two people in the picture")
    elif len(people) == 1:
        parts.append("nobody else in the picture")
    if people:
        # A user flagged a man standing on the boardroom table and coffee
        # poured into a folder (2026-12-30): the model takes "at the head
        # of the table" literally and merges two actions. Said every time,
        # because the action is written by a model too.
        parts.append(
            "physically correct: people stand or sit on the floor or on chairs, "
            "never on tables or desks; bodies face forward naturally; drinks stay "
            "in cups; every object is used the ordinary way"
        )
    if place is not None:
        parts.append(f"setting: {place.look}")
    if state:
        parts.append(f"now: {state.strip().rstrip('.')}")
    if style:
        parts.append(style.strip().rstrip("."))
    return ". ".join(parts) + "."


def _without_names(text: str, cast: list[CastMember]) -> str:
    """The action with the cast's names said as "the woman", "the man": a
    name in a picture prompt is a stranger at best and lettering at worst,
    and the writer used them anyway ("Ali walks out of the bakery")."""
    for member in cast:
        who = f"the {member.gender or 'person'}"
        # As written, capitalised: "Can" is a name, "can" is a verb.
        name = "|".join(re.escape(n) for n in {member.name, member.name.upper()})
        text = re.sub(rf"\b(?:{name})(?:'s|’s)", f"{who}'s", text)
        text = re.sub(rf"\b(?:{name})\b", who, text)
    return text


def _age(member: CastMember) -> str:
    return f"{member.age} years old, " if member.age else ""


# What a label that marks a jump in time says, in the languages the studio
# speaks: a number ("3 HAFTA ÖNCE", "1912") or one of these words.
_TIME_WORDS = re.compile(
    r"\d|önce|sonra|gece|sabah|akşam|öğle|gün|hafta|yıl|saat|dakika|ertesi|şimdi|bugün|dün|"
    r"ago|later|earlier|before|after|night|morning|evening|noon|day|week|month|year|hour|"
    r"minute|now|today|yesterday|"
    r"temu|później|wcześniej|noc|rano|wieczor|dzień|dni|tydzień|tygodni|miesi|rok|lat|godzin|"
    r"minut|teraz|dziś|wczoraj|"
    r"später|vorher|früher|nacht|morgen|abend|tag|woche|monat|jahr|stunde|minute|jetzt|heute|"
    r"gestern",
    re.IGNORECASE,
)


def is_time_label(label: str) -> bool:
    """Whether a label marks a jump in time. A place ("GÜVERTEDE") is not
    one: labels stay on screen until the next, and a place label stayed
    over the cabin scenes after the deck."""
    return bool(_TIME_WORDS.search(label))


_AGE = {"tr": "{n} yaşında", "pl": "{n} lat", "de": "{n} Jahre", "en": "{n} years old"}


def _age_phrase(age: int, language: str) -> str:
    return _AGE.get((language or "en").split("-")[0], _AGE["en"]).format(n=age)


def _phone(raw: object) -> PhoneScreen | None:
    if not isinstance(raw, dict):
        return None
    sender = " ".join(str(raw.get("sender") or "").split())[:32]
    messages = [
        " ".join(str(m).split())[:60] for m in raw.get("messages") or [] if str(m or "").strip()
    ][:3]
    return PhoneScreen(sender=sender, messages=messages) if sender and messages else None


def _choice(raw: object) -> Choice | None:
    if not isinstance(raw, dict):
        return None
    question = " ".join(str(raw.get("question") or "").split())[:60]
    options = [" ".join(str(raw.get(k) or "").split())[:32] for k in ("a", "b")]
    return Choice(question=question, options=options) if question and all(options) else None


def _counter(raw: object) -> GraphicCounter | None:
    """A count over the story, when it has one that moves."""
    if not isinstance(raw, dict):
        return None
    label = " ".join(str(raw.get("label") or "").split())[:28]
    start, end = raw.get("start"), raw.get("end")
    if not label or not isinstance(start, int) or not isinstance(end, int) or start == end:
        return None
    top = 10_000_000_000
    return GraphicCounter(label=label, start=min(max(start, 0), top), end=min(max(end, 0), top))


def _id(raw: object) -> str | None:
    text = re.sub(r"[^a-z0-9]+", "-", str(raw or "").casefold()).strip("-")[:24]
    return text or None


def to_script(
    topic: str,
    plan: dict,
    beats: dict,
    video_length: VideoLength,
    script_format: str,
    language: str = "en",
) -> ScriptOutput:
    """The plan and beats as the ScriptOutput the renderer draws: the plan's
    people as the cast (keyed by their name, as a series' are), its places,
    one scene a beat."""
    from app.engines.script_engine import (
        ScriptGenerationError,
        _music_mood,
        _short,
        _to_post_copy,
        _tone,
    )

    cast: list[CastMember] = []
    by_id: dict[str, CastMember] = {}
    # Who gets a name card the first time they are seen, and what it says.
    cards: dict[str, list[str]] = {}
    for raw in plan.get("characters") or []:
        name, look, cid = _short(raw.get("name"), 32), _short(raw.get("look"), 300), _id(raw.get("id"))
        if not (name and look and cid) or cid in by_id or len(cast) == 3:
            continue
        if any(m.name.casefold() == name.casefold() for m in cast):
            continue
        age = raw.get("age") if isinstance(raw.get("age"), int) and 1 <= raw["age"] <= 110 else None
        try:
            member = CastMember(
                name=name, look=look, role=_short(raw.get("role"), 60) or "",
                gender=str(raw.get("gender") or "").lower()[:12], age=age,
            )
        except ValidationError:
            continue
        cast.append(member)
        by_id[cid] = member
        if raw.get("introduce") is True:
            traits = [t for t in (_short(x, 24) for x in raw.get("traits") or []) if t][:2]
            cards[member.name] = [*([_age_phrase(age, language)] if age else []), *traits][:3]

    places: dict[str, Location] = {}
    for raw in plan.get("locations") or []:
        lid, look = _id(raw.get("id")), _short(raw.get("look"), 300)
        if lid and look and lid not in places and len(places) < 6:
            places[lid] = Location(id=lid, look=look)

    style = _short(plan.get("style"), 300) or ""
    keep_out = _short(plan.get("keep_out"), 300) or None
    high = BEATS_BY_LENGTH[video_length][1]
    raw_beats = [b for b in beats.get("beats") or [] if isinstance(b, dict)]
    if len(raw_beats) > high:
        # The last beat is the ending: kept.
        raw_beats = [*raw_beats[: high - 1], raw_beats[-1]]

    scenes: list[Scene] = []
    labels = 0
    phones = 0
    shown: set[str] = set()
    for raw in raw_beats:
        line = _short(raw.get("narration"), 400)
        action = _short(raw.get("action"), 600)
        if not line or not action:
            continue
        ids = [i for i in (_id(x) for x in raw.get("characters_on_screen") or []) if i in by_id]
        said_by = by_id.get(_id(raw.get("speaker")) or "")
        people = [by_id[i] for i in dict.fromkeys(ids)][:2]
        place = places.get(_id(raw.get("location_id")) or "")
        label = _short(raw.get("overlay_label"), 32)
        if label and labels < 4 and is_time_label(label):
            labels += 1
        else:
            label = None
        prompt = compose_visual_prompt(
            _without_names(action, cast), str(raw.get("shot") or "medium"), people, place, style,
            _without_names(_short(raw.get("state_change"), 200) or "", cast) or None,
        )
        if not people:
            prompt = f"{prompt.rstrip('.')}, no people in the picture."
        graphic = SceneGraphic(chapter=label.upper() if label else None)
        introduced = next((m for m in people if m.name in cards and m.name not in shown), None)
        if introduced is not None:
            shown.add(introduced.name)
            graphic.name_card = NameCard(name=introduced.name, facts=cards[introduced.name])
        graphic.phone = _phone(raw.get("phone")) if phones < 2 else None
        phones += graphic.phone is not None
        scenes.append(Scene(
            index=len(scenes),
            duration_s=3,
            visual=SceneVisual(prompt=prompt, negative_prompt=keep_out),
            audio=SceneAudio(voiceover_line=line, tone=_tone(raw.get("tone"))),
            graphic=graphic if (graphic.chapter or graphic.name_card or graphic.phone) else None,
            # A character's own line, in their own voice (render_manager.
            # voice_for_scene); everything else is the narrator's.
            speaker=said_by.name if said_by is not None else "narrator",
            cast=[m.name for m in people],
            location=place.id if place else None,
        ))
    # Far short of the length asked for is a summary, not a story told
    # shot by shot: written again (generate_script retries).
    low = BEATS_BY_LENGTH[video_length][0]
    if len(scenes) < max(3, low - 2):
        raise ScriptGenerationError(
            f"The planned story came back with {len(scenes)} usable shots, wanted {low}"
        )

    choice = _choice(beats.get("choice"))
    if choice is not None:
        last = scenes[-1]
        last.graphic = (last.graphic or SceneGraphic()).model_copy(update={"choice": choice})

    hook = scenes[0].audio.voiceover_line
    cta = _short(beats.get("call_to_action"), 200)
    used = {s.location for s in scenes}
    narrator = str(plan.get("narrator") or "")
    try:
        script = ScriptOutput(
            topic=topic,
            hook=hook,
            scenes=scenes,
            total_duration_s=sum(s.duration_s for s in scenes),
            call_to_action=cta,
            post=_to_post_copy({"post": beats.get("post")}, topic, hook, cta),
            music_mood=_music_mood(plan.get("music_mood")),
            counter=_counter(plan.get("counter")),
            # Only the people a shot shows are drawn; the people who speak
            # are kept too, for their voices.
            cast=[m for m in cast if any(m.name in s.cast or m.name == s.speaker for s in scenes)],
            locations=[loc for loc in places.values() if loc.id in used],
            recap=" ".join(
                str(v) for v in (plan.get("story") or {}).values() if isinstance(v, str)
            )[:1200] or None,
            narrator=narrator if narrator in NARRATORS else None,
        )
    except ValidationError as exc:
        raise ScriptGenerationError(f"Malformed planned story: {exc}") from exc
    return script
