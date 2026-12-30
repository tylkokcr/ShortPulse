"""A free or "what if?" topic planned as a story (engines/story_plan)."""

from __future__ import annotations

import pytest

from app.engines import script_engine, story_plan
from app.schemas.project import (
    CastMember,
    LLMConfig,
    LLMProvider,
    Location,
    Scene,
    SceneAudio,
    SceneVisual,
    ScriptOutput,
    VideoLength,
    VoiceConfig,
)


def _walk(node: dict):
    yield node
    for child in (node.get("properties") or {}).values():
        yield from _walk(child)
    if isinstance(node.get("items"), dict):
        yield from _walk(node["items"])
    for option in node.get("anyOf") or []:
        yield from _walk(option)


@pytest.mark.parametrize("schema", [story_plan.plan_schema(), story_plan.beats_schema()])
def test_the_schemas_are_strict(schema):
    """OpenAI's structured outputs refuse a strict schema with an optional
    key or an open object; every object here lists all its keys."""
    assert schema["strict"] is True
    for node in _walk(schema["schema"]):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert sorted(node["required"]) == sorted(node["properties"])


PLAN = {
    "title": "t",
    "story": {"setup": "a", "conflict": "b", "rising": "c", "turn": "d", "resolution": "e"},
    "narrator": "woman",
    "characters": [
        {"id": "elif", "name": "Elif", "role": "baker", "gender": "woman", "age": 34,
         "look": "short black bob, flour-dusted green apron"},
        {"id": "can", "name": "Can", "role": "son", "gender": "boy", "age": 9,
         "look": "curly brown hair, yellow raincoat"},
        {"id": "ghost", "name": "Never Seen", "role": "x", "gender": "man", "age": 50, "look": "x"},
    ],
    "locations": [{"id": "Bakery", "look": "a small tiled bakery, wooden shelves"}],
    "style": "warm amber light, muted teal shadows.",
    "music_mood": "suspense",
    "keep_out": "text, logos",
}


def _beat(**over) -> dict:
    beat = {
        "narration": "Elif fırını her sabah dörtte açardı.",
        "tone": ["softly"],
        "characters_on_screen": ["elif"],
        "location_id": "bakery",
        "shot": "wide",
        "action": "the woman unlocks the bakery door in the dark",
        "state_change": None,
        "overlay_label": None,
    }
    beat.update(over)
    return beat


def _beats(n: int = 4, **over) -> dict:
    return {
        "beats": [_beat(**over) for _ in range(n)],
        "call_to_action": None,
        "post": {"title": "T", "description": "D", "hashtags": ["#fırın", "hikaye"]},
    }


def test_a_plan_becomes_scenes_drawn_from_fixed_people_and_places():
    beats = _beats(10)
    beats["beats"][1] = _beat(characters_on_screen=["elif", "can"], shot="close",
                              state_change="the bread is burnt", overlay_label="o gece")
    beats["beats"][2] = _beat(characters_on_screen=[], location_id=None, tone=["shocked", "x"])
    script = story_plan.to_script("fırın", PLAN, beats, VideoLength.SHORT, "free")

    # Only the people a shot shows are cast, by name.
    assert [m.name for m in script.cast] == ["Elif", "Can"]
    assert [loc.id for loc in script.locations] == ["bakery"]
    first, second, third = script.scenes[:3]
    assert first.cast == ["Elif"] and first.location == "bakery" and first.speaker == "narrator"
    assert first.audio.tone == "softly"
    # The picture is the event and the fixed looks, never the spoken line.
    assert "unlocks the bakery door" in first.visual.prompt
    assert "short black bob" in first.visual.prompt
    assert "dörtte" not in first.visual.prompt
    assert "nobody else in the picture" in first.visual.prompt
    assert first.visual.negative_prompt == "text, logos"
    assert second.cast == ["Elif", "Can"] and second.graphic and second.graphic.chapter == "O GECE"
    assert "Close-up" in second.visual.prompt and "the bread is burnt" in second.visual.prompt
    assert third.cast == [] and third.location is None
    assert "no people in the picture" in third.visual.prompt
    assert third.audio.tone == "shocked"
    assert script.narrator == "woman" and script.music_mood == "suspense"
    assert script.post and script.post.hashtags == ["fırın", "hikaye"]


def test_too_many_beats_keep_the_ending_and_labels_are_rationed():
    beats = _beats(20, overlay_label="BİR SAAT SONRA")
    beats["beats"][-1] = _beat(narration="Ve kapı bir daha açılmadı.")
    script = story_plan.to_script("x", PLAN, beats, VideoLength.SHORT, "free")
    assert len(script.scenes) == story_plan.BEATS_BY_LENGTH[VideoLength.SHORT][1]
    assert script.scenes[-1].audio.voiceover_line == "Ve kapı bir daha açılmadı."
    assert sum(1 for s in script.scenes if s.graphic) == 4


def test_a_plan_far_short_of_its_length_is_retried():
    with pytest.raises(script_engine.ScriptGenerationError):
        story_plan.to_script("x", PLAN, _beats(6), VideoLength.SHORT, "free")


def test_names_never_reach_the_picture():
    beats = _beats(10, action="Elif hands Can's bag to CAN so he can go",
                   state_change="Elif's apron is torn")
    prompt = story_plan.to_script("x", PLAN, beats, VideoLength.SHORT, "free").scenes[0].visual.prompt
    assert "Elif" not in prompt and "Can" not in prompt and "CAN" not in prompt
    assert "the woman hands the boy's bag to the boy so he can go" in prompt
    assert "the woman's apron is torn" in prompt


def test_compose_has_no_people_words_without_people():
    prompt = story_plan.compose_visual_prompt(
        "a cracked teacup on a windowsill", "close", [],
        Location(id="k", look="a narrow kitchen"), "",
    )
    assert prompt == "Close-up shot: a cracked teacup on a windowsill. setting: a narrow kitchen."


def test_people_in_a_picture_are_kept_off_the_furniture():
    """A user's 3-star video had a man standing on the boardroom table and
    coffee poured into a folder. Every picture with people says the rule."""
    prompt = story_plan.to_script("x", PLAN, _beats(10), VideoLength.SHORT, "free").scenes[0].visual.prompt
    assert "never on tables or desks" in prompt and "drinks stay in cups" in prompt
    assert "one still frame" in story_plan.BEATS_SYSTEM.lower()


async def test_a_structured_free_topic_is_planned_and_narrated(monkeypatch):
    calls = []

    async def fake_call_json(config, system, prompt, schema):
        calls.append(schema["name"])
        return PLAN if schema["name"] == "story_plan" else _beats(11)

    async def pool(language):
        return {"woman": ["v-woman"], "man": ["v-man"]}

    from app.services import elevenlabs_voices

    monkeypatch.setattr(script_engine, "call_json", fake_call_json)
    async def usable():
        return True

    monkeypatch.setattr(elevenlabs_voices, "enabled", lambda: True)
    monkeypatch.setattr(elevenlabs_voices, "usable", usable)
    monkeypatch.setattr(elevenlabs_voices, "voice_pool", pool)
    script = await script_engine.generate_script(
        "fırın", LLMConfig(provider=LLMProvider.OPENAI, model="m"),
        language="tr", script_format="free", structured=True,
    )
    assert calls == ["story_plan", "story_beats"]
    assert len(script.scenes) == 11 and script.narrator_voice_id == "elevenlabs:v-woman"


async def test_stock_footage_keeps_the_one_call_writer(monkeypatch):
    async def never(*args):
        raise AssertionError("planned a stock video")

    monkeypatch.setattr(script_engine, "_plan_story", never)

    async def once(*args):
        return "sentinel"

    monkeypatch.setattr(script_engine, "_generate_script_once", once)
    result = await script_engine.generate_script(
        "x", LLMConfig(), visual_mode="stock_media", structured=True
    )
    assert result == "sentinel"


def test_the_narrator_reads_in_their_own_voice():
    from app.services.render_manager import voice_for_scene

    scene = Scene(index=0, duration_s=3, visual=SceneVisual(prompt="p"),
                  audio=SceneAudio(voiceover_line="l"), speaker="narrator", cast=["Elif"])
    script = ScriptOutput(
        topic="t", hook="h", total_duration_s=3, scenes=[scene],
        cast=[CastMember(name="Elif", look="x", voice_id="minimax:other")],
        narrator="woman", narrator_voice_id="elevenlabs:v-woman",
    )
    project_voice = VoiceConfig(voice_id="minimax:Turkish_CalmWoman")
    assert voice_for_scene(scene, script, project_voice).voice_id == "elevenlabs:v-woman"
    script.narrator_voice_id = None
    assert voice_for_scene(scene, script, project_voice).voice_id == "minimax:Turkish_CalmWoman"


def test_a_planned_topic_is_priced_by_its_own_table_and_stock_is_not():
    from app.schemas.project import ProjectConfig, VisualMode
    from app.services import credits

    def price(mode: VisualMode, planned: bool) -> int:
        return credits.cost_for(ProjectConfig(
            topic="x", visual_mode=mode, video_length=VideoLength.SHORT, structured_story=planned,
        ))

    assert price(VisualMode.FAST_HYBRID, True) == 14 > price(VisualMode.FAST_HYBRID, False)
    assert price(VisualMode.AI_VIDEO, True) == 150
    assert price(VisualMode.STOCK_MEDIA, True) == price(VisualMode.STOCK_MEDIA, False)


def test_a_planned_free_topic_shows_its_labels_without_a_corner_tag_or_flashes():
    from app.engines import graphics
    from app.schemas.project import ProjectConfig, SceneGraphic

    config = ProjectConfig(topic="x", structured_story=True)
    scene = Scene(index=0, duration_s=3, visual=SceneVisual(prompt="p"),
                  audio=SceneAudio(voiceover_line="l"), graphic=SceneGraphic(chapter="O GECE"))
    script = ScriptOutput(topic="x", hook="h", total_duration_s=3, scenes=[scene])
    plan = graphics.plan_from(config, script)
    assert plan is not None and plan.tag is None and plan.effects is False
    assert graphics.plan_from(ProjectConfig(topic="x"), script) is None


async def test_the_api_keeps_the_flag_only_where_it_means_something(monkeypatch):
    import httpx
    from fastapi import FastAPI

    from app.api.routes import projects as projects_route
    from app.core import config as core_config
    from app.engines import visual_engine
    from app.services import project_store

    settings = core_config.get_settings()
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    # Every mode on offer, whatever keys this machine's .env has: CI has no
    # stock-footage key and refused the stock request outright.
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
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        free = await c.post("/api/projects", json={"topic": "t", "structured_story": True})
        stock = await c.post("/api/projects", json={
            "topic": "t", "structured_story": True, "visual_mode": "stock_media"})
        story = await c.post("/api/projects", json={
            "topic": "t", "structured_story": True, "script_format": "story"})
    assert free.json()["config"]["structured_story"] is True
    assert stock.json()["config"]["structured_story"] is False
    assert story.json()["config"]["structured_story"] is False


@pytest.mark.parametrize(
    "label, kept",
    [
        ("O GECE", True), ("3 HAFTA ÖNCE", True), ("DAKİKALAR ÖNCE", True), ("1912", True),
        ("THREE DAYS LATER", True), ("TEJ NOCY", True), ("AM NÄCHSTEN MORGEN", True),
        ("GÜVERTEDE", False), ("ON DECK", False), ("MUTFAK", False),
    ],
)
def test_only_a_jump_in_time_is_labelled(label, kept):
    assert story_plan.is_time_label(label) is kept


def test_a_main_character_is_introduced_once_with_a_card():
    plan = {**PLAN, "characters": [
        {**PLAN["characters"][0], "traits": ["Sabırlı", "Meraklı", "fazla"], "introduce": True},
        {**PLAN["characters"][1], "traits": ["Sessiz"], "introduce": False},
    ]}
    beats = _beats(10)
    beats["beats"][0] = _beat(characters_on_screen=[])
    beats["beats"][2] = _beat(characters_on_screen=["can", "elif"])
    script = story_plan.to_script("x", plan, beats, VideoLength.SHORT, "free", "tr")
    cards = [(s.index, s.graphic.name_card) for s in script.scenes if s.graphic and s.graphic.name_card]
    assert len(cards) == 1
    index, card = cards[0]
    assert index == 1 and card.name == "Elif"
    assert card.facts == ["34 yaşında", "Sabırlı", "Meraklı"]


def test_phones_are_rationed_and_the_choice_closes_the_video():
    beats = _beats(10, phone={"sender": "Annem", "messages": ["Soluna dön canım", "  "]})
    beats["choice"] = {"question": "Sen olsan ne yapardın?", "a": "Kapıyı aç", "b": "Bekle"}
    script = story_plan.to_script("x", PLAN, beats, VideoLength.SHORT, "free", "tr")
    phones = [s.graphic.phone for s in script.scenes if s.graphic and s.graphic.phone]
    assert len(phones) == 2 and phones[0].messages == ["Soluna dön canım"]
    last = script.scenes[-1].graphic
    assert last and last.choice and last.choice.options == ["Kapıyı aç", "Bekle"]
    assert not any(s.graphic and s.graphic.choice for s in script.scenes[:-1])


def test_a_counter_is_kept_only_when_it_moves():
    beats = _beats(10)
    counted = story_plan.to_script(
        "x", {**PLAN, "counter": {"label": "KALAN SÜRE", "start": 35, "end": 0}},
        beats, VideoLength.SHORT, "free",
    )
    still = story_plan.to_script(
        "x", {**PLAN, "counter": {"label": "X", "start": 5, "end": 5}}, beats, VideoLength.SHORT, "free"
    )
    assert counted.counter and (counted.counter.start, counted.counter.end) == (35, 0)
    assert still.counter is None


def test_the_cards_are_drawn_as_shapes_and_type():
    from app.engines import graphics
    from app.schemas.project import Choice, NameCard, PhoneScreen, SceneGraphic

    def shot(i, g):
        return Scene(index=i, duration_s=3, visual=SceneVisual(prompt="p"),
                     audio=SceneAudio(voiceover_line="l", duration_ms=2500), graphic=g)

    scenes = [
        shot(0, SceneGraphic(name_card=NameCard(name="Elif", facts=["34 yaşında"]))),
        shot(1, SceneGraphic(phone=PhoneScreen(
            sender="Annem", messages=["Soluna dön canım, camın öbür yanındayım ben"]))),
        shot(2, SceneGraphic(choice=Choice(question="Hangi kapı?", options=["A kapısı", "B kapısı"]))),
    ]
    lines = graphics.story_cards(scenes, "&H00D4FF&", "tr", (1080, 1920))
    text = "\n".join(lines)
    assert "Elif" in text and "• 34 yaşında" in text
    assert "Annem" in text and "\\N" in text  # the long message is wrapped
    assert "HANGİ KAPI?" in text and "YORUMLARA YAZ" in text
    assert all("\\pos" not in line or "\\move" not in line for line in lines)
    assert all(graphics.has_sfx(s.graphic) for s in scenes if s.graphic)


def test_a_planned_storys_label_passes_instead_of_staying():
    from app.engines import graphics
    from app.schemas.project import SceneGraphic

    def shot(i, chapter=None):
        return Scene(index=i, duration_s=3, visual=SceneVisual(prompt="p"),
                     audio=SceneAudio(voiceover_line="l", duration_ms=2000),
                     graphic=SceneGraphic(chapter=chapter) if chapter else None)

    scenes = [shot(0, "DAKİKALAR ÖNCE"), *(shot(i) for i in range(1, 6))]

    def chapter_end(plan) -> str:
        line = next(x for x in graphics.events(scenes, plan, "&H00FFFF&", "tr", "F") if "GfxChapter" in x)
        return line.split(",")[2]

    assert chapter_end(graphics.Plan(badge_labels=True)) == "0:00:03.50"
    assert chapter_end(graphics.Plan()) > "0:00:10"


async def test_the_people_and_places_are_drawn_while_the_voices_are_recorded(tmp_path, monkeypatch):
    """They were drawn after the voices, a minute before every story's
    first shot. Now alongside them — and dropped when the voices fail."""
    import asyncio

    from app.core import config as core_config
    from app.schemas.project import ProjectConfig, ScriptFormat
    from app.services import project_store, render_manager

    order: list[str] = []
    script = story_plan.to_script("x", PLAN, _beats(10), VideoLength.SHORT, "free")

    async def write_script(*args):
        return script

    async def sheets(*args):
        order.append("sheets-start")
        await asyncio.sleep(0.2)
        order.append("sheets-end")
        return {}

    async def plates(*args):
        order.append("plates-start")
        return {}

    async def voices(*args, **kwargs):
        order.append("voice")
        await asyncio.sleep(0.01)
        raise RuntimeError("voice service down")

    async def quiet(*args, **kwargs):
        return None

    project_store.configure(None)
    monkeypatch.setattr(render_manager, "project_dir", lambda pid: tmp_path / pid)
    monkeypatch.setattr(render_manager, "_write_script", write_script)
    monkeypatch.setattr(render_manager, "_cast_sheets", sheets)
    monkeypatch.setattr(render_manager, "_location_plates", plates)
    monkeypatch.setattr(render_manager.audio_engine, "process_scene_audio", voices)
    monkeypatch.setattr(render_manager, "_emit", quiet)
    monkeypatch.setattr(render_manager, "_refund_failed_render", quiet)
    project = await project_store.create_project(
        ProjectConfig(topic="x", script_format=ScriptFormat.FREE, structured_story=True)
    )

    await render_manager.run_pipeline(project, core_config.get_settings())
    await asyncio.sleep(0.3)

    assert {"sheets-start", "plates-start", "voice"} <= set(order)
    assert order.index("voice") < order.index("sheets-start") + 3  # not after the drawing
    assert "sheets-end" not in order  # the voices failed: the drawing was dropped



def _shot(i: int, cast=(), location=None, speaker="narrator") -> Scene:
    return Scene(index=i, duration_s=3, visual=SceneVisual(prompt=f"event {i}"),
                 audio=SceneAudio(voiceover_line="l"), cast=list(cast), location=location, speaker=speaker)


def test_beats_are_grouped_into_takes_and_timed_like_the_renderer():
    from app.engines import animation

    scenes = [_shot(i) for i in range(7)]
    lengths = animation.clip_lengths(scenes, {i: 2.65 for i in range(7)}, 0.35)
    assert lengths[0] == pytest.approx(3.0)
    segments = animation.plan_segments(scenes, lengths)
    assert [len(s.scenes) for s in segments] == [4, 3]  # 4 beats, then the rest
    assert all(s.total <= animation.SEGMENT_MAX_S for s in segments)
    assert segments[0].take_s == 13  # 12.0 s of voices, rounded up with room
    # A speaker change gets the renderer's extra breath.
    talk = [_shot(0, speaker="narrator"), _shot(1, speaker="Elif")]
    assert animation.clip_lengths(talk, {0: 1.0, 1: 1.0}, 0.35)[0] == pytest.approx(1.6)


def test_a_take_names_its_people_and_places_as_references(tmp_path):
    from app.engines import animation

    sheet = tmp_path / "elif.png"
    plate = tmp_path / "kitchen.png"
    sheet.write_bytes(b"x")
    plate.write_bytes(b"x")
    scenes = [_shot(0, ["Elif"], "kitchen"), _shot(1, [], "kitchen"), _shot(2, ["Ghost"])]
    segment = animation.Segment(scenes, [3.0, 2.5, 3.0])
    prompt, refs, _ = animation.segment_request(
        segment, {"Elif": sheet}, {"Elif": "34-year-old woman, black bob"},
        lambda s: plate if s.location == "kitchen" else None, "Flat cartoon",
    )
    assert refs == [sheet, plate]
    assert "[Image1] is one of the people in this story (34-year-old woman, black bob)" in prompt
    assert "Shot 1, 0.0-3.0s: In [Image2]. With [Image1]. event 0" in prompt
    assert "Shot 2, 3.0-5.5s: In [Image2]. event 1" in prompt
    assert "Shot 3, 5.5-8.5s: event 2" in prompt


async def test_animated_beats_skip_the_per_shot_path_and_a_failed_take_falls_back(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.engines import animation
    from app.services import render_manager

    scenes = [_shot(i) for i in range(6)]
    script = ScriptOutput(topic="t", hook="h", total_duration_s=18, scenes=scenes)
    calls = []

    async def animate(segment, prompt, refs, out, settings, aspect, audios=None, resolution=None):
        calls.append([s.index for s in segment.scenes])
        if segment.scenes[0].index == 4:
            raise RuntimeError("model down")
        out.write_bytes(b"take")

    async def cut(take, segment, outputs, ffmpeg):
        for o in outputs:
            o.write_bytes(b"clip")

    async def probe(path, ffprobe):
        return 2650

    monkeypatch.setattr(animation, "animate_segment", animate)
    monkeypatch.setattr(animation, "cut_take", cut)
    monkeypatch.setattr("app.engines.render_engine.probe_duration_ms", probe)
    for s in scenes:
        (tmp_path / f"a{s.index}.mp3").write_bytes(b"a")
        s.audio.audio_path = str(tmp_path / f"a{s.index}.mp3")
    settings = SimpleNamespace(ffprobe_binary="ffprobe", ffmpeg_binary="ffmpeg", scene_gap_s=0.35)
    config = SimpleNamespace(art_style="flat", preview=False)

    await render_manager._animate_story(script, config, settings, tmp_path, {}, lambda s: None, 720, 1280)

    assert calls == [[0, 1, 2, 3], [4, 5]]
    taken = [s.index for s in scenes if s.visual.drawn_with == animation.TAKE_MARK]
    assert taken == [0, 1, 2, 3]  # 4 and 5 are left to be drawn shot by shot


def test_a_character_says_their_own_line_and_is_kept_for_their_voice():
    beats = _beats(10)
    beats["beats"][3] = _beat(narration="Anne, ekmek yanıyor!", speaker="can",
                              characters_on_screen=["can"])
    beats["beats"][4] = _beat(narration="Kim o?", speaker="ghost", characters_on_screen=[])
    beats["beats"][5] = _beat(speaker="nobody-here")
    script = story_plan.to_script("fırın", PLAN, beats, VideoLength.SHORT, "free")
    assert [s.speaker for s in script.scenes[3:6]] == ["Can", "Never Seen", "narrator"]
    # Heard but never seen: kept for the voice.
    assert "Never Seen" in [m.name for m in script.cast]


def test_speakers_get_voices_of_their_own_and_the_first_person_i_the_narrators():
    from app.engines import script_engine

    beats = _beats(10)
    beats["beats"][3] = _beat(narration="Anne!", speaker="can", characters_on_screen=["can"])
    beats["beats"][4] = _beat(narration="Geliyorum.", speaker="elif")
    script = story_plan.to_script("fırın", {**PLAN, "pov": "first"}, beats, VideoLength.SHORT, "free")
    script.narrator_voice_id = "elevenlabs:n1"
    pool = {"woman": ["n1", "w2"], "boy": ["b1"], "man": ["m1"]}
    script_engine.give_speakers_voices(script, {**PLAN, "pov": "first"}, pool)
    voices = {m.name: m.voice_id for m in script.cast}
    assert voices["Elif"] == "elevenlabs:n1"  # the "I" is the narrator
    assert voices["Can"] == "elevenlabs:b1"

    third = story_plan.to_script("fırın", {**PLAN, "pov": "third"}, beats, VideoLength.SHORT, "free")
    third.narrator_voice_id = "elevenlabs:n1"
    script_engine.give_speakers_voices(third, {**PLAN, "pov": "third"}, pool)
    assert {m.name: m.voice_id for m in third.cast}["Elif"] == "elevenlabs:w2"  # not the narrator's


def test_a_line_spoken_in_the_picture_is_lip_synced_in_its_take(tmp_path):
    from app.engines import animation

    sheet = tmp_path / "elif.png"
    sheet.write_bytes(b"x")
    line = tmp_path / "line.mp3"
    line.write_bytes(b"x")
    talk = _shot(1, ["Elif"], speaker="Elif")
    talk.audio.audio_path = str(line)
    offscreen = _shot(2, [], speaker="Elif")
    offscreen.audio.audio_path = str(line)
    segment = animation.Segment([_shot(0, ["Elif"]), talk, offscreen], [3.0, 2.0, 2.0])
    spoken = animation.speaking_lines(segment)
    assert spoken == {1: line}  # the narrator and an unseen speaker are not lip-synced
    prompt, _, audios = animation.segment_request(
        segment, {"Elif": sheet}, {"Elif": "woman"}, lambda s: None, "Flat", spoken
    )
    assert audios == [line]
    assert "Shot 2, 3.0-5.0s: Close-up of [Image1] alone in the frame" in prompt
    assert "saying the line in [Audio1]" in prompt and "The moment: event 1" in prompt
    assert "Shot 1, 0.0-3.0s: With [Image1]." in prompt
