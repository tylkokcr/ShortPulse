"""Core Pydantic data contracts shared across the pipeline.

These schemas are the single source of truth for the shape of data moving
between the script, audio, subtitle, visual and render engines. The
TypeScript mirror lives at frontend/lib/types.ts and must be kept in sync
manually (see that file's header comment).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

# --------------------------------------------------------------------------
# Enums
# --------------------------------------------------------------------------


class VisualMode(StrEnum):
    AI_VIDEO = "ai_video"  # Mode A: LTX-Video / CogVideoX
    FAST_HYBRID = "fast_hybrid"  # Mode B: Flux/SDXL stills + Ken Burns (default)
    STOCK_MEDIA = "stock_media"  # Mode C: Pexels / Pixabay footage


class TTSProvider(StrEnum):
    # OpenAI's speech model, steered by `VoiceConfig.instructions`. The
    # hosted default when there is a key: Piper reads every line at the
    # same pitch and pace, and a narrator who never leans on a word is
    # what made the videos sound flat.
    OPENAI = "openai"
    # MiniMax Speech over Replicate: the most expressive of the three in
    # Turkish by ear, side by side on one script. The hosted default when
    # there is a Replicate token.
    MINIMAX = "minimax"
    # ElevenLabs v3 over Replicate: acts a line from tags in it ("[whispers]",
    # "[scared]"). A story's cast speaks through it — MiniMax read the same
    # line flat under nine different emotions.
    ELEVENLABS = "elevenlabs"
    EDGE_TTS = "edge_tts"
    PIPER = "piper"
    COQUI_XTTS = "coqui_xtts"


class LLMProvider(StrEnum):
    OLLAMA = "ollama"
    OPENAI = "openai"


class AspectRatio(StrEnum):
    VERTICAL_9_16 = "9:16"
    SQUARE_1_1 = "1:1"
    HORIZONTAL_16_9 = "16:9"


class VideoLength(StrEnum):
    SHORT = "short"  # ~15-25s, 5-6 scenes
    MEDIUM = "medium"  # ~30-45s, 8-10 scenes
    LONG = "long"  # ~60s+, 12-15 scenes


class ProjectSource(StrEnum):
    """Where the video came from.

    A generated project runs the whole pipeline. An upload skips to the
    end: the user already has the footage, and only wants the captioning
    that the pipeline would have produced. Both converge on the same
    finished object — a video file plus a caption track — which is what
    lets one edit-and-reburn path serve both.
    """

    GENERATED = "generated"
    UPLOAD = "upload"
    # The user's own clips cut to a track — see engines/beat_edit.py.
    BEAT_EDIT = "beat_edit"


class RenderStage(StrEnum):
    QUEUED = "queued"
    SCRIPT_GENERATION = "script_generation"
    AUDIO_SYNTHESIS = "audio_synthesis"
    TRANSCRIPTION = "transcription"
    VISUAL_GENERATION = "visual_generation"
    SUBTITLE_GENERATION = "subtitle_generation"
    ASSEMBLY = "assembly"
    # Stopped for the owner to approve a story's cast (see ProjectConfig.review_cast).
    REVIEW = "review"
    DONE = "done"
    FAILED = "failed"


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    RENDERING = "rendering"
    REVIEW = "review"
    COMPLETE = "complete"
    FAILED = "failed"


# --------------------------------------------------------------------------
# Script / scene schemas (LLM layer output)
# --------------------------------------------------------------------------


class Word(BaseModel):
    """A single word with millisecond-accurate timing, produced by the
    transcription step and consumed by the subtitle renderer."""

    text: str
    start_ms: int
    end_ms: int
    confidence: float | None = None
    # This word opens a caption line. Set on a stored caption track — the
    # render writes where it broke the lines, and the editor writes where
    # the user moved them — so a line on screen is the line that was
    # edited. With none set, the renderer plans the lines itself.
    starts_line: bool = False


class Segment(BaseModel):
    """A spoken sentence, with the words inside it.

    Whisper produces these and `transcribe_word_timestamps` throws them
    away, because captions only ever needed the words. Dubbing needs the
    sentence: it is the unit that gets translated, and its start and end
    are the slot the replacement speech has to fit into. Keeping the words
    as well means a dub can still burn captions without transcribing twice.
    """

    text: str
    start_ms: int
    end_ms: int
    words: list[Word] = Field(default_factory=list)

    @property
    def duration_ms(self) -> int:
        return max(self.end_ms - self.start_ms, 0)


class SceneAudio(BaseModel):
    voiceover_line: str
    # How the line is acted, as ElevenLabs v3 tags without brackets
    # ("whispers, scared"). Spoken, never shown: captions read the line.
    tone: str | None = Field(default=None, max_length=60)
    audio_path: str | None = None
    duration_ms: int | None = None
    words: list[Word] = Field(default_factory=list)


class StockAttribution(BaseModel):
    """Credit for a stock clip.

    Pexels' API terms require a prominent link back to Pexels from any
    application using the API, and crediting the photographer where
    possible. That is a condition of the licence, not a courtesy, so the
    pieces needed to render a real link are captured at fetch time —
    reconstructing them later is impossible once the clip is downloaded.
    """

    provider: str                      # "Pexels" / "Pixabay"
    provider_url: str
    author: str | None = None
    author_url: str | None = None
    source_url: str | None = None      # the clip's own page

    def as_text(self) -> str:
        """One line a user can paste into a post description."""
        if self.author:
            return f"Video by {self.author} on {self.provider}"
        return f"Video from {self.provider}"


class SceneVisual(BaseModel):
    prompt: str
    negative_prompt: str | None = None
    # What moves when the scene is animated (ai_video): the action and the
    # camera, in a sentence. Written by the script; without it the scene is
    # animated from the picture's own prompt.
    motion: str | None = Field(default=None, max_length=400)
    mode: VisualMode = VisualMode.FAST_HYBRID
    asset_path: str | None = None
    # Populated for stock_media scenes only; AI-generated visuals have
    # nobody to credit.
    attribution: StockAttribution | None = None
    # Seconds of hosted inference this scene was billed for, when it was
    # generated over an API rather than on this machine. Reported by the
    # provider, so it is what the invoice will say rather than what we
    # timed — render_manager sums it into timings.json, where the rest of
    # the stage's cost already lives.
    predict_time_s: float | None = None
    # Which model actually drew the picture — a story shot can fall back
    # from its references to weaker ones, and the faces with it.
    drawn_with: str | None = Field(default=None, max_length=80)
    # How many times a story shot was drawn before its people matched their
    # sheets (visual_engine.check_shot); None when it was not checked.
    draws: int | None = None
    # How many times this scene's visual has been re-rolled since the
    # render. Three jobs, which is why it is a count and not a flag: it
    # keys the charge so a retried request is free and a second re-roll is
    # not, it selects a different stock clip from the same search, and the
    # UI can say a scene has been re-drawn.
    revision: int = 0


class MapPlace(BaseModel):
    name: str = Field(max_length=40)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class MapSpec(BaseModel):
    """A scene drawn as a glowing map instead of a picture (engines/maps.py):
    the countries to light (ADM0_A3 codes, resolved from names when the
    script is read), what happens to them, and places to mark."""

    focus: list[str] = Field(default_factory=list, max_length=4)
    action: str = Field(default="glow", pattern="^(glow|vanish|mark|spread)$")
    places: list[MapPlace] = Field(default_factory=list, max_length=4)


class NameCard(BaseModel):
    """Who just came on screen: "Selim · 17 yaşında · Kibirli"."""

    name: str = Field(max_length=32)
    facts: list[str] = Field(default_factory=list, max_length=3)


class PhoneScreen(BaseModel):
    """A phone held up to the viewer: who it is from and their messages."""

    sender: str = Field(max_length=32)
    messages: list[str] = Field(default_factory=list, max_length=3)


class Choice(BaseModel):
    """The ending that asks the viewer to pick, in the comments."""

    question: str = Field(max_length=60)
    options: list[str] = Field(min_length=2, max_length=2)


class SceneGraphic(BaseModel):
    """What a scene adds to the info graphics (engines/graphics.py): a row
    for the running list with an icon from graphics.ICONS, and an optional
    stamp. Written by the script model with the line it belongs to."""

    tally: str | None = Field(default=None, max_length=40)
    icon: str | None = Field(default=None, max_length=24)
    stamp: str | None = Field(default=None, max_length=24)
    # A headline over the beat this scene opens ("THE PROBLEM").
    chapter: str | None = Field(default=None, max_length=32)
    # A planned story's (engines/story_plan): the card that introduces a
    # person the first time they are seen, a phone held up with messages on
    # it, and the choice the last shot puts to the viewer. Drawn by code,
    # never asked of the image model, which cannot spell.
    name_card: NameCard | None = None
    phone: PhoneScreen | None = None
    choice: Choice | None = None


class CardRow(BaseModel):
    label: str = Field(max_length=24)
    value: str = Field(max_length=32)


class IdCard(BaseModel):
    """An identity card for what a "what if?" video is about — a country's
    capital, population, area — drawn over its map on the scene that
    introduces it (engines/maps.py). Facts the script already stands
    behind, in the script's language."""

    title: str = Field(max_length=32)
    rows: list[CardRow] = Field(min_length=2, max_length=4)


class Character(BaseModel):
    """The one person a series follows."""

    name: str = Field(max_length=32)
    # What they look like, in plain English for the image model: age,
    # hair, skin, clothes — the same words every episode.
    look: str = Field(max_length=300)


class CastMember(BaseModel):
    """Someone in a story series: who they are, what they look like (plain
    English, for the image model) and the voice they speak in."""

    name: str = Field(max_length=32)
    role: str = Field(default="", max_length=60)
    gender: str = Field(default="", max_length=12)  # woman | man | girl | boy
    age: int | None = Field(default=None, ge=1, le=110)
    look: str = Field(max_length=300)
    # Assigned on the server from the language's pool (services/voices),
    # kept with the series so episode two sounds like episode one.
    voice_id: str | None = Field(default=None, max_length=80)


class Location(BaseModel):
    """A place a story keeps returning to, drawn once so every shot there is
    the same room."""

    id: str = Field(max_length=24)
    look: str = Field(max_length=300)


class Scene(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    index: int
    duration_s: float = Field(ge=3, le=5, description="Target scene length in seconds")
    visual: SceneVisual
    audio: SceneAudio
    is_outro: bool = Field(
        default=False, description="Branded closing card appended after the LLM-generated scenes"
    )
    graphic: SceneGraphic | None = None
    map: MapSpec | None = None
    # This scene shows the script's IdCard instead of its picture.
    card: bool = False
    # The series' character is in this scene: drawn from its reference
    # sheet so it looks the same in every scene and every episode.
    hero: bool = False
    # A story series: who says this line ("narrator" or a cast name), and
    # who is in the picture (up to two, each drawn from their sheet).
    speaker: str | None = Field(default=None, max_length=32)
    cast: list[str] = Field(default_factory=list, max_length=2)
    # Which of the story's locations this shot is in.
    location: str | None = Field(default=None, max_length=24)

    model_config = ConfigDict(use_enum_values=True)


class PostCopy(BaseModel):
    """What goes *around* the video when it is published, as opposed to
    what is in it.

    Written by the same LLM call that writes the script, rather than asked
    for at publish time. The reason is the automatic path: a render that
    finishes at three in the morning has nobody to caption it, and a
    publisher holding no title cannot post to YouTube at all. Generating
    it up front means the copy always exists; the editor makes it
    editable, so nothing is decided by the model that a user can't undo.

    One set of fields for every platform, trimmed per platform by each
    publisher. The limits below are the tightest that matter — 100 is
    YouTube's hard cap on a title, 2200 is the caption ceiling on both
    TikTok and Instagram — so anything that fits here fits everywhere,
    and the alternative (per-platform copy) is three fields to edit for a
    difference most users don't want.

    Hashtags are stored bare, without the leading '#'. Each platform has
    its own opinion about where they go and how many count, and a stored
    '#' would have to be stripped before any of them could be applied.
    """

    title: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=2200)
    hashtags: list[str] = Field(default_factory=list, max_length=15)


class GraphicCounter(BaseModel):
    """A number that counts down on screen ("Population 38,000,000" → 0).
    Only when the script has a well-established figure to show."""

    label: str = Field(max_length=40)
    start: int = Field(ge=0, le=10_000_000_000)
    end: int = Field(default=0, ge=0, le=10_000_000_000)


class ScriptOutput(BaseModel):
    """Structured output returned by the script_engine LLM call."""

    topic: str
    hook: str = Field(description="High-retention hook line delivered in the first 3s")
    scenes: list[Scene]
    total_duration_s: float
    call_to_action: str | None = None
    # Info graphics (engines/graphics.py): the counter and the heading over
    # the running list. Absent outside the formats that write them.
    counter: GraphicCounter | None = None
    tally_title: str | None = Field(default=None, max_length=40)
    card: IdCard | None = None
    # A series (the outbreak format): who it follows, which episode this
    # is, and what has happened so far — read by the next episode.
    character: Character | None = None
    cast: list[CastMember] = Field(default_factory=list, max_length=5)
    locations: list[Location] = Field(default_factory=list, max_length=6)
    episode: int = Field(default=1, ge=1, le=99)
    recap: str | None = Field(default=None, max_length=1200)
    # A planned story's teller (engines/story_plan): who they sound like
    # ("woman", "older_man"…), and the voice picked for that. When set,
    # the narrator's lines are read in this voice rather than the cast's
    # first member's, as a series' are.
    narrator: str | None = Field(default=None, max_length=16)
    narrator_voice_id: str | None = Field(default=None, max_length=80)
    # The library category the soundtrack is drawn from when nobody picked
    # a track (see render_manager). None: the default track.
    music_mood: str | None = None
    # Absent on projects rendered before publishing existed, and on
    # uploads, which skip the LLM entirely — so every reader has to cope
    # with it being None rather than assume the generator filled it in.
    post: PostCopy | None = None


# --------------------------------------------------------------------------
# Project configuration (request payload from the frontend)
# --------------------------------------------------------------------------


class VoiceConfig(BaseModel):
    """Voice settings.

    Defaults to Piper: fully local, MIT licensed, and therefore usable in a
    commercial/hosted context. edge-tts sounds good and needs no key, but it
    calls an undocumented Microsoft endpoint meant for the Edge browser's
    read-aloud feature — fine for personal use, not something to build a
    paid product on.
    """

    provider: TTSProvider = TTSProvider.PIPER
    # Empty means "pick the default voice for the project's language" (see
    # audio_engine.PIPER_VOICE_BY_LANGUAGE). Set explicitly to override.
    voice_id: str = ""
    # edge-tts only; Piper exposes speed differently and ignores these.
    rate: str = "+0%"
    pitch: str = "+0Hz"
    # openai only: how to read it (tone, pace, emphasis). Set by the server
    # from the script format, never taken from a request.
    instructions: str = Field(default="", max_length=600)


class LLMConfig(BaseModel):
    provider: LLMProvider = LLMProvider.OLLAMA
    model: str = "llama3"
    base_url: str = "http://localhost:11434"
    # The server's own OpenAI key, filled in from settings. Excluded from
    # every dump: this model lives inside ProjectConfig, which is stored as
    # JSONB and returned whole by GET /api/projects/{id}, so a serialised
    # key went to the browser of everyone who made a project. A config read
    # back from the database therefore has no key, and script_engine takes
    # it from settings.
    api_key: str | None = Field(default=None, exclude=True)
    temperature: float = 0.8


class SubtitleStyle(BaseModel):
    font_family: str = "Montserrat"
    font_size: int = 84
    primary_color: str = "&H00FFFFFF"  # ASS BGR hex, white
    highlight_color: str = "&H0000D7FF"  # gold/amber active-word highlight
    outline_color: str = "&H00000000"
    outline_width: int = 4
    position: str = "bottom_third"
    max_words_per_line: int = 4
    uppercase: bool = True
    # Fill a box behind the words rather than stroking their edges —
    # ASS BorderStyle 3, where outline_color becomes the box. The active
    # word recolours the box instead of the text, which is the look most
    # short-form captions use and the one thing that made a preset look
    # genuinely different while a single font ships with the app.
    box: bool = False
    # Drop shadow depth in pixels, 0 for none. Only legible off a box:
    # against an outline it muddies the edge it is meant to separate.
    shadow: int = Field(default=0, ge=0, le=12)
    # ASS `Spacing`, in pixels between glyphs. Small numbers only — past
    # a few pixels a four-word line stops fitting the frame.
    letter_spacing: int = Field(default=0, ge=0, le=10)


class CaptionTrack(BaseModel):
    """Words timed against the finished video, plus how to draw them.

    Deliberately not tied to scenes. A generated project's words start out
    relative to each scene's own audio clip; an uploaded video has no
    scenes at all. Materialising the track in absolute time is what makes
    the two editable by the same code — and what makes a caption edit a
    single ffmpeg pass instead of a re-run of the pipeline.
    """

    words: list[Word] = Field(default_factory=list)
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)


class OverlayPosition(StrEnum):
    TOP = "top"
    MIDDLE = "middle"
    BOTTOM = "bottom"


class TextOverlay(BaseModel):
    """A line of text the user placed on the video themselves.

    Distinct from captions: captions are a transcript with timings derived
    from speech, while this is authored — a title, a label, a joke. Both
    end up as events in the same .ass file, which is why the renderer needs
    only one pass and why the typography matches.
    """

    text: str = Field(max_length=200)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    position: OverlayPosition = OverlayPosition.TOP
    font_size: int = Field(default=72, ge=12, le=300)
    color: str = "&H00FFFFFF"


class Layout(StrEnum):
    FULL = "full"
    # The split-screen format: the video on top, a second clip underneath.
    SPLIT_V = "split_v"


class MusicConfig(BaseModel):
    enabled: bool = True
    # What HTTP clients choose with: an id from GET /api/music, resolved
    # server-side against the music directory.
    track_id: str | None = None
    # Absolute path handed to ffmpeg. Never trusted from an HTTP request —
    # the projects route overwrites it from `track_id` — because ffmpeg
    # would happily open any file the server can read and mix it into a
    # video the caller then downloads. In-process callers (a self-hosted
    # script) may still set it directly.
    track_path: str | None = None
    volume_db: float = -18.0
    duck_on_voice: bool = True


class EditSpec(BaseModel):
    """What the finished video should look like, as a document.

    The pipeline produces one of these; editing mutates it; re-rendering
    replays it. That separation is what makes an edit cheap — the burn-in
    step already takes an arbitrary video plus a subtitle file, so applying
    an edit is one ffmpeg pass over footage that is already on disk, not a
    re-run of the LLM, the voice and the visuals.
    """

    layout: Layout = Layout.FULL
    # Server-derived path to the bottom clip in a split. Never accepted
    # from a client, for the same reason as MusicConfig.track_path.
    secondary_path: str | None = None
    captions: CaptionTrack | None = None
    overlays: list[TextOverlay] = Field(default_factory=list, max_length=50)
    music: MusicConfig | None = None


class OutroConfig(BaseModel):
    """Optional branded closing card appended after the LLM-generated
    scenes, so the video doesn't end on whatever the model happened to
    imagine for the call-to-action (e.g. a random editing-software UI)."""

    enabled: bool = False
    text: str | None = Field(
        default=None, description="Falls back to the script's call_to_action if unset"
    )
    logo_path: str | None = None
    # Matches the site's palette, because this card is the one piece of
    # brand that ends up burned into the video itself.
    background_color: str = "#0a0a0a"
    accent_color: str = "#ff5c1a"


class BeatEditStyle(StrEnum):
    """How hard the cut hits. See engines/beat_edit.STYLES."""

    ENERGETIC = "energetic"
    CINEMATIC = "cinematic"
    CALM = "calm"


class ScriptFormat(StrEnum):
    """The kind of video a topic is written as. See
    script_engine.FORMAT_RULES."""

    FREE = "free"
    # "What would happen if ...": a chain of consequences, each one bigger
    # and further in time than the last.
    WHAT_IF = "what_if"
    # An outbreak told as a series: one named survivor, the spread on a
    # map, an infected count going up, and every episode ending on a
    # cliffhanger the next one picks up from.
    OUTBREAK = "outbreak"
    # A drama told in episodes, about two minutes each: a first-person
    # narrator, a cast who speak in their own voices, short shots, and a
    # cliffhanger. The format of the serialised family thrillers on Reels.
    STORY = "story"


class BeatEditLook(StrEnum):
    """The colour of the whole edit. See engines/beat_edit.GRADES. Absent
    on a spec: the style's own."""

    VIVID = "vivid"
    TEAL = "teal"
    GOLDEN = "golden"
    NIGHT = "night"
    MONO = "mono"
    RETRO = "retro"


class BeatEditSpec(BaseModel):
    """What was asked of a beat edit. Paths are not here on purpose: the
    clips and an uploaded track live at fixed names in the project's own
    directory (see services/beat_edits.py), and a library track is an id
    resolved server-side, so nothing in a request can point ffmpeg at a
    file of its choosing."""

    clip_count: int = Field(ge=1, le=20)
    # One of the two: a track from GET /api/music, or a file the user
    # uploaded with the clips.
    music_track_id: str | None = None
    music_uploaded: bool = False
    duration_s: float = Field(default=15.0, ge=5.0, le=60.0)
    style: BeatEditStyle = BeatEditStyle.ENERGETIC
    look: BeatEditLook | None = None
    # Where in the track the edit starts. None: around the drop.
    music_start_s: float | None = Field(default=None, ge=0.0)
    # A line of text that types itself in over the opening, the way a fan
    # edit names its moment ("LAMINE YAMAL TAKING PENALTY"). Empty: none.
    overlay_title: str = Field(default="", max_length=60)


# An uploaded video's `language` before Whisper has listened to it. Set by
# the upload route when nobody said what is spoken, and replaced by the
# detected code before anything else reads it — see run_upload_pipeline.
AUTO_LANGUAGE = "auto"


class ProjectConfig(BaseModel):
    """Top-level request body for POST /api/projects."""

    # Server default is a UUID, but the field is in the request body, so a
    # client can send its own value. That id becomes a path segment —
    # project_dir() joins it onto storage_root — so an unconstrained string
    # is a directory traversal: `id="../../etc"` writes the render outside
    # the storage root. The pattern pins it to the characters a UUID (or any
    # sane slug) actually uses; anything with a slash or a dot is a 422
    # before it can reach the filesystem. project_dir() enforces the same
    # invariant a second time, because a schema is the wrong and only place
    # to rely on for a filesystem-safety guarantee.
    id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        pattern=r"^[A-Za-z0-9_-]{1,64}$",
    )
    topic: str
    source: ProjectSource = ProjectSource.GENERATED
    raw_script: str | None = Field(
        default=None, description="If provided, skips LLM scene generation"
    )
    aspect_ratio: AspectRatio = AspectRatio.VERTICAL_9_16
    fps: int = 30
    visual_mode: VisualMode = VisualMode.FAST_HYBRID
    # Id from app.services.art_styles. Only affects the locally generated
    # modes — stock footage is whatever the videographer shot.
    art_style: str = "photoreal"
    # Things to keep out of every generated frame, on top of what the art
    # style already excludes — never instead of it, see
    # visual_engine.negative_for.
    #
    # Set before the render rather than after, which is the only time it
    # can prevent anything: a scene re-roll can add to this per scene, but
    # by then the picture that prompted it has already been paid for.
    # Ignored by stock_media for the same reason art_style is.
    negative_prompt: str | None = Field(default=None, max_length=400)
    video_length: VideoLength = VideoLength.SHORT
    script_format: ScriptFormat = ScriptFormat.FREE
    # Info graphics and their sound effects (engines/graphics.py). None: the
    # format decides — on for "what if?", which writes the data for them.
    info_graphics: bool | None = None
    # The episode this one continues (outbreak series): its script's recap
    # and character are read, and its character sheet is reused, so the
    # story and the face carry on. Checked to be the caller's own project.
    continues_from: str | None = Field(default=None, pattern=r"^[0-9a-fA-F-]{36}$")
    # A series' brief beyond its premise, from the series form: the genre
    # ("thriller", "comedy"…) and where it is set ("İstanbul", "a small
    # seaside town"). Read by the script writer; a later episode keeps them.
    series_genre: str | None = Field(default=None, max_length=40)
    series_setting: str | None = Field(default=None, max_length=80)
    # A story drawn as puppets (engines/puppets.py): each person drawn once
    # in a few poses and placed into the rooms, so faces never change.
    puppet: bool = False
    # A story's first episode stops once its script is written and its
    # people are drawn, so the owner sees who they will spend forty shots
    # with — and can change a face or a voice — before the rest is made.
    # cast_approved and cast_redraws are the server's, never the client's.
    review_cast: bool = False
    # The account's one free animated preview (services/credits): the first
    # PREVIEW_BEATS beats of an approved, animated planned story, at 480p,
    # charged nothing. Checked and claimed by the route, never trusted.
    preview: bool = False
    # A free or "what if?" video planned as a story first (engines/
    # story_plan): fixed people and places drawn once, one event a shot,
    # an acted narrator. Off: the one-call writer, as before.
    structured_story: bool = False
    # The plan the owner approved in the studio (POST /api/plan): written
    # from it rather than planned again, so the people, places and story
    # they said yes to are the ones that get made.
    story_plan: dict | None = None
    cast_approved: bool = False
    cast_redraws: int = 0
    # Set only on uploads, and only when the caller asked for a dub: the
    # language the video should come out speaking. `language` above stays
    # what it always was, the language the source is *in*, because the
    # transcription pass needs it and guessing costs accuracy.
    #
    # Not validated against the voice catalogue here — that lives in
    # audio_engine, which imports this module. The upload route checks it
    # before anything is charged.
    dub_language: str | None = Field(
        default=None,
        pattern=r"^[a-z]{2}$",
        description="Target language for dubbing an uploaded video. None means no dub.",
    )
    # Set only on uploads: the language the captions should be written in
    # when it is not the one spoken. The speech is left alone — this is a
    # translation of the words on screen, where dub_language replaces the
    # voice. The two are exclusive; a dub already captions in its target.
    # Set only on beat edits.
    beat_edit: BeatEditSpec | None = None
    caption_language: str | None = Field(
        default=None,
        pattern=r"^[a-z]{2}$",
        description="Translate an uploaded video's captions into this language. "
        "None means caption in the language spoken.",
    )
    # Set only on uploads, and only when the caller asked for clips: how
    # many stretches to look for in a long video.
    #
    # A project with this set renders nothing itself. It transcribes, asks
    # which moments stand up alone, cuts them, and creates one ordinary
    # upload project per cut — which is why every clip arrives in the
    # library already editable and publishable, with no second pipeline to
    # keep in step with the first.
    clip_count: int | None = Field(
        default=None,
        ge=1,
        le=5,
        description="How many clips to extract from a long upload. None means caption it whole.",
    )
    language: str = Field(
        default="en",
        description="BCP-47-ish language code for the spoken script (hook/voiceover/CTA). "
        "Visual prompts are always written in English regardless. See "
        "script_engine.LANGUAGE_NAMES for supported codes.",
    )
    llm: LLMConfig = Field(default_factory=LLMConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    subtitles: SubtitleStyle = Field(default_factory=SubtitleStyle)
    # Bleep the strong language and mask it in the captions. Off by
    # default: it silences part of someone's audio, which is not a thing
    # to do to a video nobody asked to have censored.
    #
    # Stored on the project rather than applied once at transcription,
    # so the words keep their real text — the editor shows what was
    # actually said, and turning this off re-renders back to it.
    censor_profanity: bool = False

    # What the uploader wants the clip picker to look for, in their own
    # words. Empty is the normal case and changes nothing.
    #
    # Capped here as well as in `clipping._tidy_guidance`: the schema
    # refuses an oversized field outright, the service truncates whatever
    # arrives by another route. Neither is the security boundary — see
    # `pick_moments` for why the validator downstream is.
    clip_guidance: str = Field(default="", max_length=300)

    # Where the source video came from when it was not the user's own
    # upload: "youtube" for one fetched from a YouTube link. Such a project
    # is never posted through our platform connections (routes/social.py,
    # and services/link_import.py for why). Carried to extracted clips by
    # the copy that makes them.
    source_origin: str | None = None

    # The stretch of the source an extraction reads, in seconds from its
    # start. `clip_to_s` is None only on projects that predate this and on
    # a request that did not say — the upload route resolves it against
    # the probed duration before the config is stored, so by the time
    # anything downstream reads one it is a concrete window.
    #
    # Transcription is the dominant cost of an extraction and the only
    # part that scales with the source, so this is the difference between
    # reading an hour of podcast and reading the ten minutes the user
    # cares about. Bounds are checked in the route, where the real
    # duration is known — a client can claim anything.
    clip_from_s: float = Field(default=0, ge=0)
    clip_to_s: float | None = Field(default=None, ge=0)

    # A quick zoom that settles at the top of each generated scene. On by
    # default: a static frame held for four seconds reads as a slideshow
    # however good the picture is, and that is what this product's output
    # was. Only applies to footage that has no motion of its own — stills
    # already get Ken Burns.
    zoom_punch: bool = True
    music: MusicConfig = Field(default_factory=MusicConfig)
    outro: OutroConfig = Field(default_factory=OutroConfig)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = ConfigDict(use_enum_values=True)


class SceneFeedback(BaseModel):
    """One verdict, on a scene or on the whole video.

    `scene_index` is None for the video as a whole. Mirrors
    services.feedback.Feedback, kept here because it crosses the wire on
    the Project response.
    """

    scene_index: int | None = None
    rating: str
    reason: str | None = None
    note: str | None = None
    # The whole video's 1-5 rating, when it was given as stars.
    stars: int | None = None


class Project(BaseModel):
    config: ProjectConfig
    status: ProjectStatus = ProjectStatus.DRAFT
    script: ScriptOutput | None = None
    output_path: str | None = None
    error: str | None = None
    # The video this project started from, when it wasn't generated here.
    # Always a server-derived path under the project's own directory —
    # never a client-supplied one, which would hand ffmpeg an arbitrary
    # file to open (same reasoning as MusicConfig.track_path).
    source_path: str | None = None
    # The projects a clip extraction produced, in the order they appear in
    # the source. Set only on the parent, and the only thing it has to
    # show for itself: an extraction has no video of its own.
    clip_project_ids: list[str] = Field(default_factory=list)
    # Materialised after the first render so captions can be corrected and
    # reburned without re-running the pipeline. Absent until then.
    captions: CaptionTrack | None = None
    # The user's edits on top of what was generated. Absent until they
    # make one, at which point it — not `captions` — is what the video
    # shows.
    edit: EditSpec | None = None
    # What this render was charged, recorded on the project so the amount
    # refunded on failure is the amount taken — not a price recomputed
    # later, which could have changed in between. 0 on self-hosted
    # installs, where there is no billing at all.
    credits_cost: int = 0
    # How long the finished video is, in seconds. Recorded when the
    # render completes, for the same reason `credits_cost` is: the
    # library needs one small fact about the outcome, and the places it
    # could otherwise be read from — the script, the caption track — are
    # the columns the listing query deliberately leaves behind.
    #
    # None for anything with no video of its own: a project that has not
    # finished, one that failed, and an extraction, which holds clips.
    duration_s: float | None = None
    # The user's folder for it (services/folders), if they filed it.
    folder_id: str | None = None
    # Whether one of this project's scenes could be re-drawn, and the
    # sentence to show when it can't.
    #
    # Computed per request from what is on disk, never persisted — which
    # is also why neither name appears in PostgresProjectStore._COLUMNS.
    # The answer changes without the project changing: every video
    # rendered before re-rolling existed is a permanent no, and every
    # other one becomes a no when its retention window closes. A UI that
    # assumed yes would offer a button that always failed.
    can_regenerate: bool = False
    regenerate_blocked_reason: str | None = None
    # Where this render sits in the queue, when it is in one. Computed
    # like the two above and just as unstorable — it changes as other
    # people's renders finish, not as this project changes.
    #
    # None means the question does not apply (running, finished, or never
    # queued); 0 means next in line, which is a real answer and not the
    # same as None. Without this a queued render is indistinguishable from
    # a stuck one: the row sits at `draft`, no progress event is emitted
    # because no worker has picked it up, and the page shows the same
    # waiting state whether the wait is ten seconds or ninety minutes.
    queue_ahead: int | None = None
    queue_wait_s: int | None = None
    # This viewer's own verdicts on the render, so the UI can show a scene
    # already flagged rather than asking twice. Computed per request like
    # the two above, and scoped to the caller — feedback is a private note
    # to us, not a review other people read.
    feedback: list[SceneFeedback] = Field(default_factory=list)


# --------------------------------------------------------------------------
# Render progress (WebSocket push schema)
# --------------------------------------------------------------------------


class RenderProgress(BaseModel):
    project_id: str
    stage: RenderStage
    progress_pct: float = Field(ge=0, le=100)
    message: str
    current_scene: int | None = None
    total_scenes: int | None = None
    output_path: str | None = None
    error: str | None = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    # A long step the client can describe in its own language: "transcribing"
    # with `phase_fraction` how far through it is and `eta_s` the seconds
    # left at the speed so far. None for everything else, which `message`
    # describes.
    phase: str | None = None
    phase_fraction: float | None = None
    eta_s: float | None = None
    # The numbers in a phase's sentence ("clip 2 of 4"), so the client can
    # say it in the reader's language; `message` keeps the English for logs.
    phase_args: dict[str, int | float | str] | None = None

    model_config = ConfigDict(use_enum_values=True)
