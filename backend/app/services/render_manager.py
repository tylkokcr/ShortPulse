"""Orchestrates the full pipeline for a single project: script -> audio ->
visuals -> subtitles -> render, pushing RenderProgress updates over the
project's WebSocket channel at every stage.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from pathlib import Path

from app.core import monitoring
from app.core.config import Settings, project_dir
from app.core.storage import discard_intermediates
from app.engines import (
    animation,
    audio_engine,
    graphics,
    maps,
    puppets,
    render_engine,
    script_engine,
    subtitle_engine,
    visual_engine,
)
from app.schemas.project import (
    AUTO_LANGUAGE,
    AspectRatio,
    CaptionTrack,
    Project,
    ProjectConfig,
    ProjectSource,
    ProjectStatus,
    RenderProgress,
    RenderStage,
    Scene,
    SceneAudio,
    SceneVisual,
    Segment,
    VideoLength,
    VisualMode,
    VoiceConfig,
)
from app.services import (
    art_styles,
    clipping,
    credits,
    db,
    dubbing,
    profanity,
    project_store,
    publish_manager,
    referrals,
    reframe,
    uploads,
)
from app.services.connection_manager import connection_manager

logger = logging.getLogger(__name__)


_INHERITED_TRANSCRIPT = "transcript.json"


def _hand_down_transcript(child_dir: Path, segments: list, start_s: float) -> None:
    """Give a clip the part of the parent's transcript it contains, on the
    clip's own clock, so its captions come from the same reading."""
    if not segments:
        return
    shifted = audio_engine.shift_segments(segments, -start_s)
    (child_dir / _INHERITED_TRANSCRIPT).write_text(
        json.dumps([s.model_dump(mode="json") for s in shifted]), encoding="utf-8"
    )


def _inherited_transcript(paths: Path) -> list[Segment] | None:
    path = paths / _INHERITED_TRANSCRIPT
    if not path.is_file():
        return None
    try:
        return [Segment.model_validate(s) for s in json.loads(path.read_text(encoding="utf-8"))]
    except (ValueError, TypeError):
        logger.warning("Unreadable handed-down transcript at %s; transcribing instead", path)
        return None


def _hosted_transcription(settings: Settings, audio_s: float) -> bool:
    provider = (settings.transcription_provider or "local").lower()
    if provider == "openai":
        return bool(settings.openai_api_key)
    if provider == "auto":
        return bool(settings.openai_api_key) and audio_s >= settings.hosted_transcription_min_s
    return False


# How many of a clip's last edits are remembered (see _edit_history).
_HISTORY_EDITS = 3


def _footage_key(path: Path) -> str:
    """The same footage under any name: its size and the hash of its first
    and last megabyte. Re-uploading a file, or picking it from My files
    again, is recognised; reading the whole of a 1GB file is not needed."""
    import hashlib

    size = path.stat().st_size
    digest = hashlib.sha1(str(size).encode())
    with path.open("rb") as f:
        digest.update(f.read(1 << 20))
        if size > 2 << 20:
            f.seek(-(1 << 20), 2)
            digest.update(f.read(1 << 20))
    return digest.hexdigest()


def _history_dir(settings: Settings) -> Path:
    return Path(settings.storage_root).parent / "beat_history"


def _edit_history(clips: list[Path], settings: Settings) -> dict[Path, list[tuple[float, float]]]:
    """For each clip, the stretches its last few edits used — so another
    try leans away from them (beat_edit.ClipMotion.busiest)."""
    history: dict[Path, list[tuple[float, float]]] = {}
    for clip in clips:
        try:
            path = _history_dir(settings) / f"{_footage_key(clip)}.json"
            if path.is_file():
                edits = json.loads(path.read_text())
                history[clip] = [tuple(w) for edit in edits for w in edit]
        except (OSError, ValueError):
            continue
    return history


def _remember_edit(plan, settings: Settings) -> None:
    by_clip: dict[Path, list[list[float]]] = {}
    for cut in plan.cuts:
        by_clip.setdefault(cut.clip, []).append(
            [round(cut.source_start, 2), round(cut.source_start + cut.duration * cut.speed, 2)]
        )
    folder = _history_dir(settings)
    for clip, windows in by_clip.items():
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{_footage_key(clip)}.json"
            edits = json.loads(path.read_text()) if path.is_file() else []
            path.write_text(json.dumps((edits + [windows])[-_HISTORY_EDITS:]))
        except (OSError, ValueError):
            logger.warning("Could not remember the edit of %s", clip.name)


async def _frame_close_ups_on_faces(plan, motion: list, settings: Settings) -> None:
    """Centre each close-up crop on the face in it, where there is one.

    The planner marks a close-up where the movement fills the frame; only
    a face found in the stretch the cut uses keeps it as a full-frame
    crop, centred on that face. Without one it goes back to the blurred
    frame, a little closer. Quick: a few frames a second of a second or
    two per cut.
    """
    from app.engines import beat_edit

    if not reframe.is_available():
        # No detector: no way to tell a face from a smear, so no crops.
        for cut in plan.cuts:
            if cut.close_crop:
                cut.close_crop, cut.zoom = False, beat_edit.NEAR_ZOOM
        return
    sizes = {m.path: (m.width, m.height) for m in motion}
    for cut in plan.cuts:
        if not cut.close_crop or cut.clip not in sizes:
            continue
        # Only a face earns the full-frame crop. Without one the planner's
        # "close" was often a whip pan in the source — and a third of its
        # width was a smear of shirt or advertising board.
        found = False
        width, height = sizes[cut.clip]
        try:
            samples = await reframe.track_subject(
                cut.clip, cut.source_start, max(cut.duration * cut.speed, 0.3),
                width, height, settings.ffmpeg_binary,
            )
        except Exception:  # noqa: BLE001 - treated as no face found
            samples = []
        if len(samples) >= 2:
            centres = sorted(s.centre for s in samples)
            cut.focus_x = centres[len(centres) // 2]
            found = True
        if not found:
            cut.close_crop = False
            cut.zoom = beat_edit.NEAR_ZOOM


async def _transcribe(
    audio: Path,
    settings: Settings,
    whisper_model: str,
    language: str | None,
    heard: list[str],
    project_id: str,
) -> list[Segment]:
    """Sentences with their words, from the API or from this machine —
    see `Settings.transcription_provider`. The API failing for any reason
    falls back to the local model: slower, but the render finishes."""
    reporter = _transcription_reporter(project_id)
    try:
        audio_s = (await render_engine.probe_duration_ms(audio, settings.ffprobe_binary)) / 1000
    except Exception:  # noqa: BLE001 - unmeasurable: let the provider setting decide
        audio_s = settings.hosted_transcription_min_s
    if _hosted_transcription(settings, audio_s):
        try:
            return await asyncio.to_thread(
                audio_engine.transcribe_segments_openai,
                audio,
                settings.openai_api_key or "",
                settings.ffmpeg_binary,
                language,
                heard.append,
                reporter,
            )
        except Exception:  # noqa: BLE001 - fall back rather than fail the render
            logger.exception(
                "Hosted transcription failed for %s; reading it here instead", project_id
            )
            heard.clear()
    return await asyncio.to_thread(
        audio_engine.transcribe_segments,
        audio,
        whisper_model,
        settings.whisper_device,
        settings.whisper_compute_type,
        language,
        heard.append,
        reporter,
    )


def _transcription_reporter(
    project_id: str, low: float = 10.0, high: float = 25.0
) -> Callable[[float], None]:
    """A progress callback for Whisper, which runs in a worker thread.

    Turns "this far through the audio" into progress on the socket, at
    most every percent or five seconds, with the time left at the speed so
    far. The clock starts at the first report, not at the call: loading the
    model and detecting the language come first, take as long on a minute
    of audio as on an hour, and counted in would make the first estimates
    for a long file wildly pessimistic.
    """
    loop = asyncio.get_running_loop()
    state = {"t0": 0.0, "f0": 0.0, "last_f": -1.0, "last_t": 0.0}

    def report(fraction: float) -> None:
        now = time.monotonic()
        if state["last_f"] < 0:
            state["t0"], state["f0"] = now, fraction
        elif fraction - state["last_f"] < 0.01 and now - state["last_t"] < 5:
            return
        state["last_f"], state["last_t"] = fraction, now
        read = fraction - state["f0"]
        eta = (now - state["t0"]) / read * (1 - fraction) if read > 0.02 else None
        progress = low + (high - low) * fraction
        coroutine = _emit(
            project_id,
            stage=RenderStage.TRANSCRIPTION,
            progress_pct=round(progress, 1),
            message=f"Transcribing: {round(fraction * 100)}%",
            phase="transcribing",
            phase_fraction=round(fraction, 3),
            eta_s=round(eta) if eta is not None else None,
        )
        loop.call_soon_threadsafe(asyncio.ensure_future, coroutine)

    return report


async def _settle_referral(project_id: str) -> None:
    """A finished video may be the first of a friend someone invited —
    see services/referrals. Never allowed to fail the render it follows."""
    pool = db.optional_pool()
    if pool is None:
        return
    try:
        project = await project_store.get_project(project_id)
        if project is None or project.status != ProjectStatus.COMPLETE:
            return
        owner = await project_store.owner_of(project_id)
        if owner:
            await referrals.settle(pool, owner)
    except Exception:  # noqa: BLE001 - a reward must not break the queue
        logger.exception("Could not settle a referral after %s", project_id)


def _track_for_mood(mood: str | None, project_id: str) -> Path | None:
    """A library track in the mood the script asked for, picked by the
    project id so a re-render keeps its soundtrack. Every video without a
    chosen track used to get the same lounge-jazz piece, whatever it was
    about."""
    if not mood:
        return None
    from app.api.routes.music import available_tracks, track_path_for

    pool = [t.id for t in available_tracks() if t.category == mood]
    if not pool:
        return None
    return track_path_for(pool[uuid.UUID(project_id).int % len(pool)])


async def _emit(project_id: str, **kwargs) -> None:
    progress = RenderProgress(project_id=project_id, **kwargs)
    await connection_manager.broadcast(progress)


def resolution_for(
    aspect_ratio: str, default: tuple[int, int]
) -> tuple[int, int]:
    """Pixel dimensions for an aspect ratio.

    `aspect_ratio` was accepted by the API and stored on every project long
    before anything read it — renders were hardcoded to the vertical
    default, so asking for 1:1 silently produced a 9:16 video.

    The short edge is pinned to the vertical default's width (1080 by
    default), which lands on the sizes these platforms actually expect —
    1080x1920, 1080x1080, 1920x1080 — rather than inflating the square case
    to 1920x1920. Both dimensions are forced even: H.264 with yuv420p
    cannot encode odd ones.
    """
    short_edge = min(default)
    wide = round(short_edge * 16 / 9)
    by_ratio = {
        AspectRatio.VERTICAL_9_16: (short_edge, wide),
        AspectRatio.SQUARE_1_1: (short_edge, short_edge),
        AspectRatio.HORIZONTAL_16_9: (wide, short_edge),
    }
    try:
        width, height = by_ratio[AspectRatio(aspect_ratio)]
    except ValueError:
        logger.warning("Unknown aspect ratio %r; falling back to %r", aspect_ratio, default)
        width, height = default
    return width - (width % 2), height - (height % 2)


def _clip_window(config: ProjectConfig) -> tuple[float, float] | None:
    """The stretch of the source to read, as (start, duration) seconds.

    None for anything that is not a windowed extraction — a plain caption
    job or a dub reads the whole file, and so does a project stored before
    windows existed, which has no `clip_to_s` at all.

    The route resolves the window against the probed duration before the
    config is stored, so the bounds are already known to be real here.
    """
    if not config.clip_count or config.clip_to_s is None:
        return None
    start = max(config.clip_from_s, 0.0)
    duration = config.clip_to_s - start
    return (start, duration) if duration > 0 else None


def _window_note(config: ProjectConfig) -> str:
    """How to describe the stretch that was listened to, for an error.

    "No speech was found in that video" is wrong once a window exists —
    the video may be full of speech and the chosen minutes silent, and a
    user told the first thing will go looking for a fault in their file.
    """
    window = _clip_window(config)
    if window is None:
        return "in that video"
    start, duration = window
    return f"between {_clock(start)} and {_clock(start + duration)}"


def _clock(seconds: float) -> str:
    """m:ss, or h:mm:ss past an hour — how a player writes a position."""
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


class StageTimings:
    """Wall-clock seconds per pipeline stage.

    Compute time is the dominant cost of running this pipeline as a hosted
    service, and it is very unevenly distributed across stages (image
    generation dwarfs everything else). Capacity planning and any per-video
    pricing needs the breakdown, not just the total, so record it per
    project and persist it next to the render output.
    """

    def __init__(self) -> None:
        self._stages: dict[str, float] = {}
        self._t0 = time.perf_counter()

    @contextmanager
    def stage(self, name: str):
        started = time.perf_counter()
        try:
            yield
        finally:
            self._stages[name] = round(time.perf_counter() - started, 2)

    def as_dict(self) -> dict:
        total = round(time.perf_counter() - self._t0, 2)
        return {
            "stages_s": dict(self._stages),
            "total_s": total,
            # Share of wall clock per stage — this is what tells you which
            # stage to optimize or price around.
            "stage_share_pct": {
                k: round(v / total * 100, 1) for k, v in self._stages.items()
            }
            if total > 0
            else {},
        }

    def write(self, path: Path, extra: dict | None = None) -> dict:
        payload = {**(extra or {}), **self.as_dict()}
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload


async def _write_script(config: ProjectConfig, previous, timings: StageTimings):
    """The scene breakdown, from the LLM, with what the project keeps out of
    frame stamped on every scene and its outro card appended."""
    with timings.stage("script"):
        script = await script_engine.generate_script(
            topic=config.topic,
            config=config.llm,
            raw_script=config.raw_script,
            video_length=config.video_length,
            language=config.language,
            # Stock mode turns this into a keyword search, so asking
            # for prose here would be generated and then discarded.
            visual_mode=str(config.visual_mode),
            script_format=str(config.script_format),
            previous=previous.script if previous else None,
            brief=script_engine.series_brief(config.series_genre, config.series_setting),
            structured=config.structured_story,
            art_style=art_styles.by_id(config.art_style).name,
            plan=config.story_plan,
        )
    # What the whole render should keep out of frame, stamped onto
    # every scene the LLM just wrote. Per scene rather than read from
    # the config at generation time, so a scene re-rolled later starts
    # from what the project asked for and can add to it — and so the
    # stored script says what each picture was actually generated
    # against, which is the only record after the fact.
    if config.negative_prompt:
        for scene in script.scenes:
            # Added to what the script asked to keep out, not instead.
            scene.visual.negative_prompt = ", ".join(
                p for p in (scene.visual.negative_prompt, config.negative_prompt) if p
            )

    if config.preview:
        # The free preview is the opening only: one take, no ending to give
        # away and nothing to choose between.
        script.scenes = [s for s in script.scenes if not s.is_outro][: credits.PREVIEW_BEATS]
        for scene in script.scenes:
            if scene.graphic is not None:
                scene.graphic.choice = None
        script.total_duration_s = sum(s.duration_s for s in script.scenes)
    if config.outro.enabled and not config.preview:
        outro_text = config.outro.text or script.call_to_action or "Thanks for watching!"
        script.scenes.append(
            Scene(
                index=len(script.scenes),
                duration_s=3,
                is_outro=True,
                visual=SceneVisual(prompt="Branded outro card (drawn locally, not AI-generated)"),
                audio=SceneAudio(voiceover_line=outro_text),
            )
        )
    return script


async def run_pipeline(project: Project, settings: Settings) -> None:
    config = project.config
    project_id = config.id
    paths = project_dir(project_id)
    # Every stage that produces pixels — outro card, scene clips, subtitle
    # canvas — has to agree on this, so it is resolved once here rather
    # than read from settings at each call site.
    render_width, render_height = resolution_for(
        config.aspect_ratio, settings.default_resolution
    )

    timings = StageTimings()

    try:
        await project_store.update_project(project_id, status=ProjectStatus.RENDERING)

        # 1. Script generation -------------------------------------------------
        await _emit(
            project_id,
            stage=RenderStage.SCRIPT_GENERATION,
            progress_pct=5,
            message="Generating scene breakdown with the LLM...",
            phase="script",
        )
        # The episode this one continues, for its recap, character and count.
        previous = (
            await project_store.get_project(config.continues_from)
            if config.continues_from
            else None
        )
        # Back from the cast review: the script and the people are the ones
        # the owner approved, so nothing above the voices is made again.
        resuming = bool(config.cast_approved and project.script is not None)
        if resuming:
            assert project.script is not None
            script = project.script
        else:
            script = await _write_script(config, previous, timings)

        # Saved early so the UI can show the scene breakdown while the slow
        # stages run. Note this snapshot is incomplete — everything below
        # mutates the scenes further, and the final save at the end of the
        # pipeline is what persists that.
        await project_store.update_project(project_id, script=script)
        total_scenes = len(script.scenes)

        story = str(config.script_format) == "story"
        # Drawn as a story's shots are — from the sheets and plates, and
        # checked — for a story series and for a topic planned as one.
        drawn_from_refs = story or config.structured_story
        puppet_mode = story and config.puppet
        if story and config.review_cast and not config.cast_approved and script.cast:
            # Drawn now so there are faces to look at; the render picks
            # them up from disk when it carries on.
            await _emit(
                project_id,
                stage=RenderStage.VISUAL_GENERATION,
                progress_pct=15,
                message="Drawing the cast...",
                phase="cast",
            )
            if puppet_mode:
                await _puppet_cast(script, paths, previous, config, settings)
            else:
                await _cast_sheets(script, paths, previous, config, settings)
            await project_store.update_project(project_id, status=ProjectStatus.REVIEW)
            await _emit(
                project_id,
                stage=RenderStage.REVIEW,
                progress_pct=20,
                message="The cast is ready for you to look at.",
                phase="review",
            )
            return

        # 2. Audio synthesis + transcription per scene --------------------------
        async def _record_voices() -> None:
            with timings.stage("audio_and_transcription"):
                # A few lines at a time: one after another, a 45-line story spent
                # three and a half minutes here waiting on the voice API.
                voice_limit = asyncio.Semaphore(4)
                voiced = 0

                async def voice_scene(i: int, scene: Scene) -> None:
                    nonlocal voiced
                    async with voice_limit:
                        await audio_engine.process_scene_audio(
                            scene,
                            voice_for_scene(scene, script, config.voice, config.language),
                            paths / "audio",
                            whisper_model_size=settings.whisper_model_size,
                            whisper_device=settings.whisper_device,
                            whisper_compute_type=settings.whisper_compute_type,
                            language=config.language,
                            # The lines either side, for engines that act a line
                            # as part of the conversation.
                            context=(
                                script.scenes[i - 1].audio.voiceover_line if i > 0 else "",
                                script.scenes[i + 1].audio.voiceover_line
                                if i + 1 < len(script.scenes)
                                else "",
                            ),
                        )
                    voiced += 1
                    await _emit(
                        project_id,
                        stage=RenderStage.AUDIO_SYNTHESIS,
                        progress_pct=10 + (voiced / total_scenes) * 20,
                        message=f"Synthesizing voiceover for scene {voiced}/{total_scenes}...",
                        phase="voice",
                        phase_args={"n": voiced, "total": total_scenes},
                        current_scene=voiced,
                        total_scenes=total_scenes,
                    )

                await asyncio.gather(*(voice_scene(i, s) for i, s in enumerate(script.scenes)))

        async def draw_references():
            """Everything the shots are drawn from: a series character's
            sheet, the cast's sheets (or puppets) and the places' plates,
            then their night versions. None of it needs the voices, so it
            is drawn while they are recorded — it was the minute before the
            first shot of every story — and the sheets and the plates side
            by side. A person who cannot be drawn still stops the render
            (with a refund) when this is awaited."""
            character_sheet: Path | None = None
            if script.character and any(s.hero for s in script.scenes):
                character_sheet = await _character_sheet(
                    script.character.look, paths, previous, config, settings
                )

            async def people():
                if puppet_mode:
                    return {}, await _puppet_cast(script, paths, previous, config, settings)
                return await _cast_sheets(script, paths, previous, config, settings), {}

            (sheets, puppet_people), place_plates = await asyncio.gather(
                people(), _location_plates(script, paths, previous, config, settings)
            )
            nights = await _night_plates(script, place_plates, previous, settings)
            return character_sheet, sheets, place_plates, nights, puppet_people

        references = asyncio.ensure_future(draw_references())
        try:
            await _record_voices()
        except BaseException:
            references.cancel()
            raise

        # 3. Visual generation per scene -----------------------------------------
        # Only the local LTX model is downloaded; a hosted render (Replicate)
        # showed this to every animated story on the server.
        if (
            config.visual_mode == VisualMode.AI_VIDEO
            and visual_engine.image_backend(settings) is not visual_engine.ImageBackend.REPLICATE
            and not visual_engine.is_model_fully_cached(settings.ltx_video_model_id)
        ):
            await _emit(
                project_id,
                stage=RenderStage.VISUAL_GENERATION,
                progress_pct=30,
                message=(
                    "First-time AI Video model download (tens of GB) is starting — this can take "
                    "a long time on a slow connection. It's a one-time download; later renders on "
                    "this machine won't need it again."
                ),
            )

        # How many scenes may be worked on at once. The reasoning lives
        # with the generators, because it depends on which implementation
        # of a mode is going to run — see visual_engine.scene_concurrency.
        visual_concurrency = visual_engine.scene_concurrency(
            VisualMode(config.visual_mode), settings
        )
        animate = bool(
            config.structured_story
            and VisualMode(config.visual_mode) == VisualMode.AI_VIDEO
            and visual_engine.image_backend(settings) is visual_engine.ImageBackend.REPLICATE
            and settings.replicate_story_animation_model
        )
        if drawn_from_refs:
            # A story's shot is a Seedream drawing and a check, half a
            # minute of waiting on the API each: two at a time was more than
            # half of an eight-minute render. Four, still well inside the
            # rate limit, and a 429 is waited out and retried (_replicate_call).
            visual_concurrency = max(visual_concurrency, visual_engine.STORY_SHOT_CONCURRENCY)
        limit = asyncio.Semaphore(visual_concurrency)
        completed = 0

        # The people and places every shot is drawn from, started before
        # the voices (see draw_references above) and ready by now.
        reference, cast_sheets, plates, night_plates, puppet_cast = await references
        at_night = visual_engine.night_scenes(script.scenes)
        # Shot sizes for the puppet shots, planned over the whole episode:
        # a size depends on the shots around it.
        framings = dict(
            zip(
                [s.index for s in script.scenes],
                puppets.plan_framing(
                    [(list(s.cast), s.speaker, s.location) for s in script.scenes]
                ),
                strict=True,
            )
        ) if puppet_mode else {}

        # A shot that is night only by its chapter says so in its own words
        # too: drawn from the night plate alone, "the kitchen has no
        # window" came back in daylight.
        for scene in script.scenes:
            if scene.index in at_night and not visual_engine.shot_is_night(scene.visual.prompt):
                scene.visual.prompt = f"{scene.visual.prompt.rstrip('. ')}, at night, lights off"

        def place_for(scene: Scene) -> Path | None:
            """The scene's room — by night when the shot is."""
            loc = scene.location or ""
            if loc in night_plates and scene.index in at_night:
                return night_plates[loc]
            return plates.get(loc)

        async def build_visual(scene: Scene) -> None:
            nonlocal completed
            async with limit:
                if scene.is_outro:
                    outro_path = paths / "visuals" / f"scene_{scene.index:02d}_outro.png"
                    visual_engine.generate_outro_card(
                        scene.audio.voiceover_line,
                        outro_path,
                        logo_path=config.outro.logo_path,
                        background_color=config.outro.background_color,
                        accent_color=config.outro.accent_color,
                        width=render_width,
                        height=render_height,
                    )
                    scene.visual.asset_path = str(outro_path)
                elif puppet_mode and not scene.map and any(n in puppet_cast for n in scene.cast):
                    # Drawn by code from the people's poses and the room. A
                    # shot with nobody in it is drawn below instead, from
                    # its own prompt over the room — the bed, the two tea
                    # glasses, the shadow under the door: with no face in
                    # it there is nothing to drift, and the empty plate
                    # alone left the story's details out of the picture.
                    shot_path = paths / "visuals" / f"scene_{scene.index:02d}_puppet.mp4"
                    shot_path.parent.mkdir(parents=True, exist_ok=True)
                    await asyncio.to_thread(
                        puppets.render_shot,
                        shot_path,
                        place_for(scene),
                        [(n, puppet_cast[n]) for n in scene.cast if n in puppet_cast],
                        scene.speaker,
                        scene.audio.tone,
                        Path(scene.audio.audio_path) if scene.audio.audio_path else None,
                        (scene.audio.duration_ms or 3000) / 1000 + 1.5,
                        render_width,
                        render_height,
                        config.fps,
                        settings.ffmpeg_binary,
                        scene.index,
                        framings.get(scene.index, "medium"),
                    )
                    scene.visual.asset_path = str(shot_path)
                    scene.visual.mode = VisualMode.AI_VIDEO
                    scene.visual.drawn_with = "puppet"
                elif (scene.map or (scene.card and script.card)) and maps.available():
                    # Geography is drawn, not generated: an image model
                    # invents borders. Seven seconds covers any scene. The
                    # identity card is drawn the same way, over its map.
                    map_path = paths / "visuals" / f"scene_{scene.index:02d}_map.mp4"
                    shot = (
                        maps.card_shot(script.scenes, scene.index, script.card)
                        if scene.card and script.card
                        else maps.shot_for(
                            scene.map, gone=maps.vanished_before(script.scenes, scene.index)
                        )
                    )
                    shot.language = config.language
                    await asyncio.to_thread(
                        maps.render_clip,
                        shot,
                        map_path,
                        render_width,
                        render_height,
                        config.fps,
                        7.0,
                        settings.ffmpeg_binary,
                    )
                    scene.visual.asset_path = str(map_path)
                else:
                    await visual_engine.generate_scene_visual(
                        scene,
                        config.visual_mode,
                        paths / "visuals",
                        settings,
                        art_style=art_styles.by_id(config.art_style),
                        size=visual_engine.sdxl_size_for(render_width, render_height),
                        render_size=(render_width, render_height),
                        reference=reference,
                        references=[cast_sheets[n] for n in scene.cast if n in cast_sheets],
                        video_model=(
                            settings.replicate_story_video_model if drawn_from_refs else None
                        ),
                        place=place_for(scene),
                        shot_model=(
                            settings.replicate_story_image_model if drawn_from_refs else None
                        ),
                    )
            # Reported on completion rather than on start: with several in
            # flight, "scene 3 of 5" as a starting announcement would jump
            # around and go backwards.
            completed += 1
            await _emit(
                project_id,
                stage=RenderStage.VISUAL_GENERATION,
                progress_pct=30 + (completed / total_scenes) * 35,
                message=f"Visuals: {completed}/{total_scenes} scenes ({config.visual_mode})...",
                phase="visuals",
                phase_args={"n": completed, "total": total_scenes},
                current_scene=completed,
                total_scenes=total_scenes,
            )

        with timings.stage("visuals"):
            await _emit(
                project_id,
                stage=RenderStage.VISUAL_GENERATION,
                progress_pct=30,
                message=f"Generating visuals for {total_scenes} scenes ({config.visual_mode})...",
                phase="visualsStart",
                phase_args={"total": total_scenes},
                total_scenes=total_scenes,
            )
            if animate:
                # A planned story in the animated mode: takes of several
                # shots first; a beat whose take failed is drawn below the
                # old way, so a video is never left with a hole in it.
                await _animate_story(
                    script, config, settings, paths, cast_sheets, place_for, render_width,
                    render_height,
                )
            await asyncio.gather(
                *(
                    build_visual(scene)
                    for scene in script.scenes
                    if scene.visual.drawn_with != animation.TAKE_MARK
                )
            )

        # The buyer paid for the mode they asked for. If generation fell
        # back to stock footage anyway — a model that won't load, a GPU
        # that disappeared mid-render — they received the cheaper product
        # and should be charged the cheaper price.
        #
        # The API refuses modes this install can't run, so reaching here
        # means something broke rather than something was misconfigured.
        # Belt and braces, because the failure is invisible in the output:
        # a stock-footage video looks like a finished video.
        await _refund_mode_downgrade(project_id, config, script.scenes)

        # 4. Render scene clips, then build subtitles from each clip's real,
        # frame-quantized duration (not the pre-render estimate), then
        # concat + finalize with music. -----------------------------------
        await _emit(
            project_id,
            stage=RenderStage.SUBTITLE_GENERATION,
            progress_pct=68,
            message="Rendering scene clips and timing subtitles to them...",
            phase="sceneClips",
        )

        async def on_scene_rendered(done: int, total: int) -> None:
            await _emit(
                project_id,
                stage=RenderStage.ASSEMBLY,
                progress_pct=70 + (done / total) * 25,
                message=f"Rendering scene clip {done}/{total}...",
                phase="sceneClip",
                phase_args={"n": done, "total": total},
                current_scene=done,
                total_scenes=total,
            )

        target = render_engine.RenderTarget(
            width=render_width, height=render_height, fps=config.fps
        )
        output_path = paths / "output" / "final.mp4"

        if config.music.enabled and not config.music.track_path:
            moody = _track_for_mood(script.music_mood, project_id)
            if moody is not None:
                config.music.track_path = str(moody)
            elif settings.default_music_track_path.exists():
                config.music.track_path = str(settings.default_music_track_path)

        with timings.stage("ffmpeg_assembly"):
            final_path = await render_engine.render_project(
                script.scenes,
                config.subtitles,
                paths / "subtitles" / "captions.ass",
                config.music,
                paths / "output",
                output_path,
                target=target,
                ffmpeg_binary=settings.ffmpeg_binary,
                ffprobe_binary=settings.ffprobe_binary,
                scene_gap_s=settings.scene_gap_s,
                on_scene_rendered=on_scene_rendered,
                language=config.language,
                punch=config.zoom_punch,
                censor=config.censor_profanity,
                censor_extra=settings.profanity_extra,
                graphics_plan=graphics.plan_from(config, script),
            )

        video_s = sum(
            (s.audio.duration_ms or int(s.duration_s * 1000)) for s in script.scenes
        ) / 1000
        summary = timings.write(
            paths / "timings.json",
            extra={
                "project_id": project_id,
                "visual_mode": str(config.visual_mode),
                "video_length_preset": str(config.video_length),
                "language": config.language,
                "scene_count": total_scenes,
                "video_duration_s": round(video_s, 2),
                "image_model": (
                    settings.replicate_image_model
                    if visual_engine.image_backend(settings) is visual_engine.ImageBackend.REPLICATE
                    else settings.sdxl_model_id
                ),
                "diffusion_device": settings.diffusion_device,
                # Which implementation of fast_hybrid ran, and what the
                # provider says it will bill for. This is the only place
                # the two costs of a render — our wall clock and someone
                # else's invoice — can be compared against one price.
                "image_backend": str(visual_engine.image_backend(settings) or "none"),
                "remote_predict_s": round(
                    sum(s.visual.predict_time_s or 0.0 for s in script.scenes), 2
                ),
            },
        )
        logger.info(
            "Render finished for %s in %.1fs (%s, %d scenes, %.1fs video): %s",
            project_id,
            summary["total_s"],
            config.visual_mode,
            total_scenes,
            video_s,
            summary["stages_s"],
        )

        # The scene assets and per-scene clips were inputs to a render
        # that has now happened. Editing works from concatenated.mp4, so
        # nothing reads them again.
        discard_intermediates(project_id)

        # Thumbnail for the library grid. Best-effort: a project without
        # one still plays.
        await render_engine.extract_poster(
            final_path,
            paths / "output" / "poster.jpg",
            ffmpeg_binary=settings.ffmpeg_binary,
            ffprobe_binary=settings.ffprobe_binary,
        )

        # Save the script again, not just the status. Every stage above
        # mutated the scenes in place — audio paths and word timings,
        # visual asset paths, and the stock-footage attribution that
        # Pexels' terms require us to display. The snapshot taken right
        # after script generation has none of it, so without this the
        # finished project reads back missing everything the render
        # actually produced.
        # The rendered file, not `script.total_duration_s`: the target is
        # what the LLM was asked for, and the outro card, the scene gap
        # and every rounding in between mean the video is not it.
        rendered_ms = await render_engine.probe_duration_ms(
            final_path, settings.ffprobe_binary
        )

        finished = await project_store.update_project(
            project_id,
            status=ProjectStatus.COMPLETE,
            output_path=str(final_path),
            script=script,
            duration_s=round(rendered_ms / 1000, 2),
            # Flatten the per-scene word timings onto the finished
            # timeline. The scenes keep their own relative timings (that's
            # what they were measured against), but corrections have to be
            # made against the video the user is actually watching — and
            # reburning from this costs one ffmpeg pass instead of the
            # whole pipeline.
            # With the line breaks the burn used, so the editor shows the
            # lines on screen and an edit to them survives the next burn.
            captions=CaptionTrack(
                words=subtitle_engine.with_line_starts(
                    subtitle_engine.absolute_words(script.scenes),
                    config.subtitles.max_words_per_line,
                    config.language,
                ),
                style=config.subtitles,
            ),
            # Clear any error left by a reconciler that raced this render.
            error=None,
        )
        await _emit(
            project_id,
            stage=RenderStage.DONE,
            progress_pct=100,
            message="Render complete.",
            output_path=str(final_path),
        )

        # Anything the user asked to be posted without being asked. Comes
        # after the DONE event on purpose: the render is finished and paid
        # for either way, and the page should say so before anything
        # starts talking to YouTube.
        #
        # Guarded because this is inside the pipeline's own try block — an
        # exception escaping here would be caught below as a render
        # failure and refund a video that rendered perfectly.
        try:
            await publish_manager.queue_automatic_posts(finished)
        except Exception:  # noqa: BLE001 - publishing must not fail a render
            logger.exception("Could not queue automatic posts for %s", project_id)

    except Exception as exc:  # noqa: BLE001 - surface any pipeline failure to the client
        logger.exception("Render pipeline failed for project %s", project_id)
        monitoring.report_render_failure(exc, project_id=project_id, stage="render")
        await project_store.update_project(project_id, status=ProjectStatus.FAILED, error=str(exc))
        await _refund_failed_render(project_id, reason=str(exc))
        await _emit(
            project_id,
            stage=RenderStage.FAILED,
            progress_pct=0,
            message="Render failed.",
            error=str(exc),
        )


async def run_beat_edit_pipeline(project: Project, settings: Settings) -> None:
    """Cut the user's clips to the track they chose. See engines/beat_edit.py.

    Reports through the same stages and channel as the other two, so the
    project page needs nothing new to follow it. The result is kept twice:
    `final.mp4`, which the editor overwrites, and `edit_base.mp4`, the cut
    with nothing written on it, which is what the editor draws onto.
    """
    from app.api.routes.music import track_path_for
    from app.engines import beat_edit
    from app.services import beat_edits

    config = project.config
    project_id = config.id
    spec = config.beat_edit
    paths = project_dir(project_id)
    timings = StageTimings()

    try:
        await project_store.update_project(project_id, status=ProjectStatus.RENDERING)
        if spec is None:
            raise RuntimeError("This project has no beat edit settings.")
        clips = beat_edits.clip_paths(paths)
        if not clips:
            raise RuntimeError("The clips for this edit are missing from storage.")
        if spec.music_uploaded:
            track = beat_edits.uploaded_music(paths)
            if track is None:
                raise RuntimeError("The uploaded track is missing from storage.")
        else:
            track = track_path_for(spec.music_track_id or "")

        await _emit(
            project_id,
            stage=RenderStage.TRANSCRIPTION,
            progress_pct=10,
            message="Finding the beat and the busiest moments in each clip...",
            phase="beatAnalysis",
        )
        with timings.stage("analysis"):
            grid = await asyncio.to_thread(beat_edit.analyze_beats, track, settings.ffmpeg_binary)
            motion = [
                await asyncio.to_thread(
                    beat_edit.motion_profile, clip, settings.ffmpeg_binary, settings.ffprobe_binary
                )
                for clip in clips
            ]
            plan = beat_edit.plan_edit(
                grid,
                motion,
                target_s=spec.duration_s,
                style=spec.style.value,
                music_start=spec.music_start_s,
                look_name=spec.look.value if spec.look else None,
                # Each edit its own pick among equally good shots: the same
                # footage tried again, or in another style, is not the same
                # twenty shots in the same order.
                seed=uuid.UUID(project_id).int & 0xFFFFFFFF,
                history=_edit_history(clips, settings),
            )
            await _frame_close_ups_on_faces(plan, motion, settings)
            _remember_edit(plan, settings)

        await _emit(
            project_id,
            stage=RenderStage.ASSEMBLY,
            progress_pct=40,
            message=f"Cutting {len(plan.cuts)} shots to {grid.tempo_bpm:.0f} BPM...",
            phase="beatCutting",
            phase_args={"shots": len(plan.cuts), "bpm": round(grid.tempo_bpm)},
        )
        final_path = paths / "output" / "final.mp4"
        final_path.parent.mkdir(parents=True, exist_ok=True)
        with timings.stage("ffmpeg_assembly"):
            await asyncio.to_thread(
                beat_edit.render_edit,
                plan,
                track,
                final_path,
                paths / "work",
                settings.ffmpeg_binary,
                spec.overlay_title,
            )
        shutil.copyfile(final_path, beat_edits.base_path(paths))
        shutil.rmtree(paths / "work", ignore_errors=True)

        timings.write(
            paths / "timings.json",
            extra={
                "project_id": project_id,
                "source": "beat_edit",
                "tempo_bpm": round(grid.tempo_bpm, 1),
                "cuts": len(plan.cuts),
                "style": spec.style.value,
                "music_start_s": round(plan.music_start, 2),
                "video_duration_s": round(plan.duration, 2),
            },
        )
        await render_engine.extract_poster(
            final_path,
            paths / "output" / "poster.jpg",
            ffmpeg_binary=settings.ffmpeg_binary,
            ffprobe_binary=settings.ffprobe_binary,
        )
        await project_store.update_project(
            project_id,
            status=ProjectStatus.COMPLETE,
            output_path=str(final_path),
            # The editor draws onto this, not onto final.mp4.
            source_path=str(beat_edits.base_path(paths)),
            # Empty but present, so the editor opens and text can be added.
            captions=CaptionTrack(words=[], style=config.subtitles),
            duration_s=round(plan.duration, 2),
            error=None,
        )
        await _emit(
            project_id,
            stage=RenderStage.DONE,
            progress_pct=100,
            message="Edit ready.",
            output_path=str(final_path),
        )
    except Exception as exc:  # noqa: BLE001 - surface any failure to the client
        logger.exception("Beat edit failed for project %s", project_id)
        monitoring.report_render_failure(exc, project_id=project_id, stage="beat_edit")
        await project_store.update_project(project_id, status=ProjectStatus.FAILED, error=str(exc))
        await _refund_failed_render(project_id, reason=str(exc))
        await _emit(
            project_id,
            stage=RenderStage.FAILED,
            progress_pct=0,
            message="Edit failed.",
            error=str(exc),
        )


async def _whisper_model_for(source: Path, config: ProjectConfig, settings: Settings) -> str:
    """Which Whisper model reads this upload: the accurate one if it is short.

    Measured on what will actually be transcribed — the chosen window for
    an extraction, the whole file otherwise — since that is what the time
    is spent on. A file that cannot be measured gets the fast model: the
    accurate one on an hour-long file is the mistake to avoid.
    """
    accurate = settings.whisper_short_model_size.strip()
    if not accurate:
        return settings.whisper_model_size
    window = _clip_window(config)
    if window is not None:
        span_s = window[1]
    else:
        try:
            span_s = (await render_engine.probe_duration_ms(source, settings.ffprobe_binary)) / 1000
        except Exception:  # noqa: BLE001 - unmeasurable means "assume long"
            return settings.whisper_model_size
    return accurate if span_s <= settings.whisper_short_max_s else settings.whisper_model_size


async def run_upload_pipeline(
    project: Project,
    settings: Settings,
    submit: Callable[[Project], Awaitable[None]] | None = None,
) -> None:
    """Caption a video the user already has.

    Everything the generate path does before the burn-in — writing a
    script, speaking it, finding footage — has already happened offline,
    in whatever the user shot. So this runs the tail of the pipeline only:
    transcribe the speech, build the caption track, burn it in.

    It reports over the same WebSocket channel and moves through the same
    RenderStage values as `run_pipeline`, because to the client this is the
    same thing: a project that is rendering and then isn't.
    """
    config = project.config
    project_id = config.id
    paths = project_dir(project_id)
    source = Path(project.source_path or "")
    timings = StageTimings()

    try:
        await project_store.update_project(project_id, status=ProjectStatus.RENDERING)

        if not source.is_file():
            raise RuntimeError("The uploaded video is missing from storage.")

        # 1. Transcription -----------------------------------------------------
        await _emit(
            project_id,
            stage=RenderStage.TRANSCRIPTION,
            progress_pct=10,
            message="Listening to the video and timing every word...",
            phase="listening",
        )
        dubbing_to = config.dub_language
        captioning_to = config.caption_language
        whisper_model = await _whisper_model_for(source, config, settings)
        segments: list = []
        # Nobody said what is spoken, so Whisper works it out. Forcing a
        # language is what this used to do, with the studio's default of
        # English: Turkish speech came back as English captions, because
        # Whisper told it is hearing English translates rather than
        # transcribes.
        detect = config.language == AUTO_LANGUAGE
        forced_language = None if detect else config.language
        heard: list[str] = []
        inherited = _inherited_transcript(paths)
        with timings.stage("transcription"):
            # faster-whisper decodes the container itself, so the mp4 goes
            # in directly — no separate audio extraction step.
            #
            # A dub needs the sentences, not just the words: a sentence is
            # what gets translated, and its start and end are the slot the
            # replacement speech has to land in. Same model, same single
            # pass either way.
            # Sentences, not just words. A dub translates one at a time and
            # an extraction cuts on their boundaries; captions alone are
            # chunked by word count and never need them. Same model and the
            # same single pass in either branch.
            # A caption translation needs them too, for the same reason a
            # dub does: a sentence is the unit that gets translated.
            if inherited is not None:
                # A clip cut from an extraction: its speech was transcribed
                # with the whole video, and transcribing it again took two
                # minutes a clip on a shared CPU to arrive at the same words.
                segments = inherited
                words = [word for segment in segments for word in segment.words]
            elif dubbing_to or config.clip_count or captioning_to:
                # An extraction may have been given a stretch to work on.
                # Cutting the audio out first is what makes that stretch
                # mean anything: Whisper reads the file it is handed from
                # end to end, so without this the window would change
                # which moments are offered and nothing about the cost.
                #
                # Trimmed even when the window is the whole source, rather
                # than comparing against the duration to decide. The pass
                # is audio-only and hands Whisper a 16 kHz wav instead of
                # a video container, which is cheaper to decode than what
                # it replaces — so the branch would buy nothing and could
                # be wrong.
                listen_to = source
                window = _clip_window(config)
                if window is not None:
                    with timings.stage("window_trim"):
                        listen_to = await render_engine.extract_audio_window(
                            source,
                            paths / "audio" / "window.wav",
                            window[0],
                            window[1],
                            settings.ffmpeg_binary,
                        )
                segments = await _transcribe(
                    listen_to, settings, whisper_model, forced_language, heard, project_id
                )
                # Back onto the original file's clock before anything
                # reads them: `cut_clip` seeks into the source, not into
                # the window. See `shift_segments`.
                if window is not None:
                    segments = audio_engine.shift_segments(segments, window[0])
                words = [word for segment in segments for word in segment.words]
            else:
                spoken = await _transcribe(
                    source, settings, whisper_model, forced_language, heard, project_id
                )
                words = [word for segment in spoken for word in segment.words]

        # Keep what was heard, before anything reads the language: the dub
        # translates from it, the clips inherit it and the editor shows it.
        if detect:
            detected = heard[0] if heard else "en"
            config = config.model_copy(update={"language": detected})
            project = project.model_copy(update={"config": config})
            await project_store.update_project(project_id, config=config)
            if captioning_to == detected:
                # Already in the language asked for; captioning it as
                # spoken is the translation.
                captioning_to = None
            if dubbing_to and dubbing_to == detected:
                raise RuntimeError(
                    "This video is already in the language you asked to dub it "
                    "into. Upload it for captions instead."
                )

        # 1a. Clips ------------------------------------------------------------
        #
        # An extraction never gets past here: it has no video of its own to
        # render. It cuts, hands each cut to this same function as an
        # ordinary upload, and finishes holding nothing but their ids.
        # Ahead of the no-speech refusal below: a video with nothing said
        # in it still has moments, chosen from the picture.
        if config.clip_count:
            await _extract_clips(project, segments, settings, timings, submit)
            return

        if not words:
            raise RuntimeError(
                f"No speech was found {_window_note(config)}, so there is "
                "nothing to caption."
            )

        # 1b. Dub -------------------------------------------------------------
        voice_track: Path | None = None
        if dubbing_to:
            await _emit(
                project_id,
                stage=RenderStage.AUDIO_SYNTHESIS,
                progress_pct=30,
                message=f"Translating {len(segments)} lines and speaking them...",
                phase="dubbing",
                phase_args={"lines": len(segments)},
            )
            with timings.stage("dubbing"):
                translations = await dubbing.translate_segments(
                    segments, config.language, dubbing_to, config.llm
                )
                source_ms = await render_engine.probe_duration_ms(
                    source, settings.ffprobe_binary
                )
                voice_track, spoken = await dubbing.build_dub_track(
                    segments,
                    translations,
                    config.voice,
                    dubbing_to,
                    source_ms,
                    paths / "audio",
                    ffmpeg_binary=settings.ffmpeg_binary,
                    ffprobe_binary=settings.ffprobe_binary,
                )
            # Caption what is now being said, not what was said before.
            words = dubbing.words_from_segments(spoken)

        # What was actually said, kept for the bleep: a translated caption
        # changes the words on screen and nothing about the audio, so the
        # tone has to land on the source words' timing.
        spoken_words = words
        spoken_language = dubbing_to or config.language

        # 1c. Caption translation ---------------------------------------------
        if captioning_to and not dubbing_to:
            await _emit(
                project_id,
                stage=RenderStage.SUBTITLE_GENERATION,
                progress_pct=35,
                message=f"Translating {len(segments)} lines for the captions...",
                phase="captionTranslating",
                phase_args={"lines": len(segments)},
            )
            with timings.stage("caption_translation"):
                translations = await dubbing.translate_segments(
                    segments, config.language, captioning_to, config.llm, strict=True
                )
            words = dubbing.translated_caption_words(segments, translations, captioning_to)
        caption_language = (captioning_to if not dubbing_to else None) or dubbing_to or config.language

        # 2. Subtitles ---------------------------------------------------------
        await _emit(
            project_id,
            stage=RenderStage.SUBTITLE_GENERATION,
            progress_pct=55,
            message=f"Building captions from {len(words)} words...",
            phase="captionBuilding",
            phase_args={"words": len(words)},
        )
        probed = await uploads.probe(source, settings.ffprobe_binary)
        with timings.stage("subtitles"):
            ass_path = subtitle_engine.build_ass_from_words(
                words,
                config.subtitles,
                paths / "subtitles" / "captions.ass",
                # The caption canvas has to match the video it is drawn
                # over, not our vertical default — burning a 1080x1920
                # layout onto landscape footage puts the text off-screen.
                play_res=(probed.width, probed.height),
                # Casing follows the language on screen, which after a dub
                # is the language spoken into it (see subtitle_engine's
                # Turkish dotted-i handling for why this matters).
                language=caption_language,
                censor=config.censor_profanity,
                censor_extra=settings.profanity_extra,
            )

        # Built from the same words, so the tone covers the syllable the
        # mask covers. The caption language is the one spoken after a dub,
        # and so is this.
        bleeps = (
            profanity.spans(spoken_words, spoken_language, settings.profanity_extra)
            if config.censor_profanity
            else None
        )

        # 3. Burn in -----------------------------------------------------------
        await _emit(
            project_id,
            stage=RenderStage.ASSEMBLY,
            progress_pct=70,
            message="Burning the captions into the video...",
            phase="burning",
        )
        output_path = paths / "output" / "final.mp4"
        with timings.stage("ffmpeg_assembly"):
            final_path = await render_engine.finalize_render(
                source,
                ass_path,
                config.music,
                output_path,
                target=render_engine.RenderTarget(probed.width, probed.height, config.fps),
                ffmpeg_binary=settings.ffmpeg_binary,
                voice_track=voice_track,
                bleeps=bleeps,
            )

        timings.write(
            paths / "timings.json",
            extra={
                "project_id": project_id,
                "source": "upload",
                "language": config.language,
                "word_count": len(words),
                "video_duration_s": round(probed.duration_s, 2),
            },
        )

        # The scene assets and per-scene clips were inputs to a render
        # that has now happened. Editing works from concatenated.mp4, so
        # nothing reads them again.
        discard_intermediates(project_id)

        # Thumbnail for the library grid. Best-effort: a project without
        # one still plays.
        await render_engine.extract_poster(
            final_path,
            paths / "output" / "poster.jpg",
            ffmpeg_binary=settings.ffmpeg_binary,
            ffprobe_binary=settings.ffprobe_binary,
        )

        await project_store.update_project(
            project_id,
            status=ProjectStatus.COMPLETE,
            output_path=str(final_path),
            captions=CaptionTrack(
                words=subtitle_engine.with_line_starts(
                    words, config.subtitles.max_words_per_line, caption_language
                ),
                style=config.subtitles,
            ),
            # Burning captions does not change how long the video is, so
            # the probe taken on the way in is the answer. Recorded here
            # rather than derived in the library, which has neither the
            # file nor the caption track to derive it from.
            duration_s=round(probed.duration_s, 2),
            error=None,
        )
        await _emit(
            project_id,
            stage=RenderStage.DONE,
            progress_pct=100,
            message="Captions ready.",
            output_path=str(final_path),
        )

    except Exception as exc:  # noqa: BLE001 - surface any failure to the client
        logger.exception("Upload pipeline failed for project %s", project_id)
        monitoring.report_render_failure(exc, project_id=project_id, stage="upload")
        await project_store.update_project(project_id, status=ProjectStatus.FAILED, error=str(exc))
        await _refund_failed_render(project_id, reason=str(exc))
        await _emit(
            project_id,
            stage=RenderStage.FAILED,
            progress_pct=0,
            message="Captioning failed.",
            error=str(exc),
        )


async def _return_unfound_clips(project_id: str, missing: int) -> None:
    """Give back the per-clip part of the price for clips asked for and not
    found (credits.CLIP_EACH_COST). The clips that were cut are real, so
    this is a price correction, not a refund — see correct_charge."""
    pool = db.optional_pool()
    if pool is None or missing <= 0:
        return
    try:
        await credits.correct_charge(
            pool,
            project_id,
            missing * credits.CLIP_EACH_COST,
            note=f"{missing} of the clips asked for were not found",
        )
    except Exception:  # noqa: BLE001 - a missed correction must not lose the clips
        logger.exception("Could not return the unfound clips' credits for %s", project_id)


async def _finish_uncaptioned(config: ProjectConfig, source: Path, settings: Settings) -> None:
    """Complete a cut as it is: no transcription, no captions burned in.
    Empty captions are stored so the editor still opens and text can be
    added by hand."""
    paths = project_dir(config.id)
    final_path = paths / "output" / "final.mp4"
    final_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, final_path)
    try:
        duration_s: float | None = round(
            (await uploads.probe(final_path, settings.ffprobe_binary)).duration_s, 2
        )
    except Exception:  # noqa: BLE001 - a missing length is cosmetic
        duration_s = None
    await render_engine.extract_poster(
        final_path,
        paths / "output" / "poster.jpg",
        ffmpeg_binary=settings.ffmpeg_binary,
        ffprobe_binary=settings.ffprobe_binary,
    )
    await project_store.update_project(
        config.id,
        status=ProjectStatus.COMPLETE,
        output_path=str(final_path),
        captions=CaptionTrack(words=[], style=config.subtitles),
        duration_s=duration_s,
        error=None,
    )


async def _extract_clips(
    project: Project,
    segments: list,
    settings: Settings,
    timings: StageTimings,
    submit: Callable[[Project], Awaitable[None]] | None = None,
) -> None:
    """Cut the moments worth keeping out of a long upload.

    Each cut becomes an ordinary upload project and goes back on the
    render queue. That is the whole reason the feature is small: a clip is
    not a new kind of thing, it is a short video somebody uploaded, and
    everything downstream — captions, editing, publishing, the library
    card — already knows what to do with one.

    Back on the queue rather than rendered here. This runs inside a worker
    slot, and doing the children inline would hold that slot for five
    Whisper passes and five encodes — on a box configured for two
    concurrent renders, one extraction would be most of the machine for as
    long as it took. Queued, the cutting finishes in seconds, the clips
    appear immediately with their own progress, and they compete for the
    machine on the same terms as everything else.

    The parent keeps only their ids. It is the record of the extraction,
    not a video, and the project page reads `clip_project_ids` to know to
    show a list instead of a player.
    """
    config = project.config
    project_id = config.id
    source = Path(project.source_path or "")

    await _emit(
        project_id,
        stage=RenderStage.SCRIPT_GENERATION,
        progress_pct=25,
        message="Reading the transcript for the moments worth posting...",
        phase="selecting",
    )

    wanted = config.clip_count or 3
    window = _clip_window(config)
    try:
        source_s = (await uploads.probe(source, settings.ffprobe_binary)).duration_s
    except Exception:  # noqa: BLE001 - the window, or the transcript, still bounds it
        source_s = (segments[-1].end_ms / 1000) if segments else 0.0
    from_s, to_s = (window[0], window[0] + window[1]) if window else (0.0, source_s)

    # Speech first, when there is enough of it to be what the video is
    # about. A highlights reel, a dance, anything set to music is chosen
    # from the picture instead — and so is a reel of commentary where the
    # model, rightly, found no line that stands on its own. See
    # clipping's note on videos with nothing to read.
    moments: list[clipping.Moment] = []
    share = clipping.speech_share(segments, to_s - from_s)
    logger.info(
        "Extraction %s: %.0f%% of %.0fs is speech", project_id, share * 100, to_s - from_s
    )
    if share >= clipping.MIN_SPEECH_SHARE:
        with timings.stage("clip_selection"):
            moments = await clipping.pick_moments(
                segments, config.llm, wanted, config.clip_guidance, config.language
            )
    if len(moments) < wanted and share < clipping.FRAGMENTED_SPEECH_SHARE:
        from app.engines import beat_edit

        await _emit(
            project_id,
            stage=RenderStage.SCRIPT_GENERATION,
            progress_pct=25,
            message="Finding the rest of the moments in the picture...",
            phase="selectingPicture",
        )
        with timings.stage("clip_selection_visual"):
            motion = await asyncio.to_thread(
                beat_edit.motion_profile, source, settings.ffmpeg_binary, settings.ffprobe_binary
            )
            moments = sorted(
                moments
                + clipping.visual_moments(
                    motion,
                    wanted - len(moments),
                    from_s,
                    to_s,
                    avoid=[(m.start_s, m.end_s) for m in moments],
                ),
                key=lambda m: m.start_s,
            )

    if not moments:
        # Not an error. The transcript was read and nothing in it stood up
        # on its own, which is a finding about the video rather than a
        # failure of the run — and it is refunded, because the user asked
        # for clips and got none.
        await _refund_failed_render(project_id, reason="no_clips_found")
        raise RuntimeError(
            "Nothing in that video held together as a clip on its own. "
            "Your credits have been returned."
        )

    if len(moments) < wanted:
        await _return_unfound_clips(project_id, wanted - len(moments))

    paths = project_dir(project_id)
    child_ids: list[str] = []

    # Probed once for the whole extraction: every cut comes from the same
    # file, and the tracker needs the frame size to know what its
    # detections are a fraction of.
    try:
        probed_source = await uploads.probe(source, settings.ffprobe_binary)
        source_size: tuple[int, int] | None = (probed_source.width, probed_source.height)
        source_duration_s: float | None = probed_source.duration_s
    except Exception:  # noqa: BLE001
        # Not fatal. Without a size there is no subject tracking, and the
        # cut falls back to the centre — which is what it did before.
        logger.warning("Could not probe %s; clips will be centre-cropped", source.name)
        source_size = None
        source_duration_s = None

    # Asked for rather than read off the project: the owner is a column,
    # not a field on the model, and it is not optional here — list_projects
    # filters by it, so a clip created without one would exist, render,
    # and never appear in the library that asked for it.
    owner = await project_store.owner_of(project_id)

    for index, moment in enumerate(moments):
        await _emit(
            project_id,
            stage=RenderStage.ASSEMBLY,
            progress_pct=30 + (index / len(moments)) * 60,
            message=f"Cutting clip {index + 1} of {len(moments)}...",
            phase="cuttingClip",
            phase_args={"n": index + 1, "total": len(moments)},
        )

        cut = paths / f"clip_{index}.mp4"
        target = resolution_for(config.aspect_ratio, settings.default_resolution)

        # Where the speaker is through this stretch, so the crop can
        # follow them instead of taking the middle and hoping. Per clip
        # rather than once for the whole source: an hour of podcast is
        # mostly footage no clip uses, and a moment is a minute at most.
        subject: list[reframe.Sample] = []
        if index == 0 and not reframe.is_available():
            # Once per extraction, not per clip. An operator who wanted
            # subject tracking and did not install the extra would
            # otherwise get a centre-crop and no clue why — and the
            # difference does not announce itself in the output.
            logger.info(
                "Subject tracking is unavailable (see requirements-vision.txt); "
                "clips will be centre-cropped"
            )
        # A clip chosen from the picture keeps the whole of the action in
        # a blurred frame rather than following a speaker it does not have.
        fill = moment.from_picture
        if source_size and reframe.is_available() and not fill:
            with timings.stage(f"clip_{index}_track"):
                track = await reframe.track_subject(
                    source,
                    moment.start_s,
                    max(moment.end_s - moment.start_s, 0),
                    source_size[0],
                    source_size[1],
                    settings.ffmpeg_binary,
                )
            scaled = render_engine.scaled_size(source_size, target)
            subject = reframe.crop_path(
                track,
                max(moment.end_s - moment.start_s, 0),
                target[0] / scaled[0],
            )

        with timings.stage(f"clip_{index}_cut"):
            await render_engine.cut_clip(
                source,
                cut,
                moment.start_s,
                moment.end_s,
                # The frame the project asked for — 9:16 unless it said
                # otherwise. Done here because the upload pipeline that
                # renders the cut leaves the picture alone by design.
                target,
                settings.ffmpeg_binary,
                source_size=source_size,
                subject=subject or None,
                fill=fill,
            )

        # A copy of the parent's settings with the clip's own identity: same
        # caption style, same language, same aspect ratio, and none of the
        # extraction — a child that inherited clip_count would try to cut
        # itself apart again.
        child_config = config.model_copy(
            update={
                "id": str(uuid.uuid4()),
                "clip_count": None,
                # Reset for the same reason as clip_count: a child is a
                # short video somebody uploaded, not an extraction, and a
                # field that only means something to the picker would be
                # carried into projects the picker never sees.
                "clip_guidance": "",
                # The window is a fact about the parent's source, and the
                # child's source is the cut — inheriting it would claim a
                # forty-second clip should be read from 20:00 to 30:00.
                "clip_from_s": 0,
                "clip_to_s": None,
                # A clip from the picture has only a time for a name; the
                # source's own name in front says what it is a moment of.
                "topic": f"{config.topic[:60]} · {moment.title}"
                if moment.from_picture
                else moment.title,
            }
        )
        child = await project_store.create_project(child_config, user_id=owner)
        child_source = project_dir(child_config.id) / "source.mp4"
        child_source.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cut, child_source)
        child = await project_store.update_project(
            child_config.id, source_path=str(child_source)
        )
        child_ids.append(child_config.id)
        # Recorded as each one is made, so a restart in the middle of
        # cutting resumes the clips already made rather than cutting the
        # video again (see resume_interrupted_renders).
        await project_store.update_project(project_id, clip_project_ids=list(child_ids))

        # A clip chosen from the picture is often music under the action.
        # Captioning it would burn in what Whisper invents over music, so
        # unless this stretch is really spoken it is finished as cut.
        inside = [
            s for s in segments
            if s.start_ms / 1000 >= moment.start_s and s.end_ms / 1000 <= moment.end_s
        ]
        if moment.from_picture and clipping.speech_is_thin(inside, moment.duration_s):
            await _finish_uncaptioned(child_config, child_source, settings)
            continue
        _hand_down_transcript(child_source.parent, inside, moment.start_s)

        if submit is not None:
            await submit(child)
        else:
            # No queue to put it on: a self-hosted script or a test calling
            # the pipeline directly. Sequential rather than gathered, for
            # the reason the queue exists.
            await run_upload_pipeline(child, settings)

    await project_store.update_project(
        project_id,
        status=ProjectStatus.COMPLETE,
        clip_project_ids=child_ids,
    )
    # The extraction never wrote one: it returns before the caption path
    # that does. That was a gap even before windows — this is the run
    # whose cost is dominated by a single Whisper pass over a long file,
    # which is exactly the number `timings.json` exists to record, and
    # now also the only place the saving from a window is visible.
    window = _clip_window(config)
    timings.write(
        paths / "timings.json",
        extra={
            "project_id": project_id,
            "source": "extraction",
            "language": config.language,
            "clips": len(child_ids),
            "source_duration_s": (
                round(source_duration_s, 2) if source_duration_s is not None else None
            ),
            "read_duration_s": round(window[1], 2) if window else None,
        },
    )
    await _emit(
        project_id,
        stage=RenderStage.DONE,
        progress_pct=100,
        # "Cut", not "ready": the clips are queued behind whatever else is
        # rendering, and each carries its own progress from here.
        message=f"{len(child_ids)} clips cut — each is rendering on its own now.",
    )


async def _refund_failed_render(project_id: str, *, reason: str) -> None:
    """Give the credits back when a render doesn't produce a video.

    Deliberately swallows its own errors: a ledger problem must not replace
    the pipeline error the user actually needs to see, and the refund is
    idempotent, so the startup reconciler will pick up anything missed here.
    """
    pool = db.optional_pool()
    if pool is None:
        return
    try:
        await credits.refund_project(pool, project_id, note=f"render failed: {reason}"[:200])
        await credits.release_preview(pool, project_id)
    except Exception:  # noqa: BLE001
        logger.exception(
            "Could not refund project %s after a failed render; the startup "
            "reconciler will retry",
            project_id,
        )


async def _refund_mode_downgrade(project_id: str, config, scenes) -> None:
    """Charge the cheaper price when the visuals came out cheaper.

    generate_scene_visual falls back to stock footage rather than losing a
    render, and records what actually produced each asset. What was
    delivered is then priced by how much of it fell back, and the
    difference is paid back.

    This used to correct only a wholesale downgrade, which was right when
    the generation happened locally: the pipeline either loaded or it
    didn't, so the outcome was all or nothing. Serving fast_hybrid from an
    API made per-scene failure the ordinary case instead — one rate-limited
    request, one gateway error, one prompt the safety checker rejects — and
    under the old rule a video with half its scenes downgraded was billed
    in full and said nothing about it.

    Rounding keeps the old behaviour at the bottom end without a special
    case: the gap on a short fast_hybrid render is 2 credits, so one scene
    in twelve still pays back nothing. That is the fallback doing its job
    on a video that is otherwise what was ordered.

    Swallows its own errors like the other ledger paths here: a billing
    problem must not fail a render that produced a working video.
    """
    requested = VisualMode(config.visual_mode)
    if requested == VisualMode.STOCK_MEDIA or config.preview:
        return  # a preview was charged nothing

    generated = [s for s in scenes if not s.is_outro]
    if not generated:
        return
    downgraded = [s for s in generated if s.visual.mode == VisualMode.STOCK_MEDIA]
    if not downgraded:
        return

    delivered = config.model_copy(update={"visual_mode": VisualMode.STOCK_MEDIA})
    gap = credits.cost_for(config) - credits.cost_for(delivered)
    owed = round(gap * len(downgraded) / len(generated))
    if owed <= 0:
        return

    pool = db.optional_pool()
    if pool is None:
        return
    try:
        await credits.correct_charge(
            pool,
            project_id,
            owed,
            note=(
                f"{len(downgraded)}/{len(generated)} scenes fell back from "
                f"{requested} to stock media"
            ),
        )
    except Exception:  # noqa: BLE001
        logger.exception(
            "Could not correct the charge for project %s after a mode downgrade",
            project_id,
        )


async def reconcile_interrupted_renders() -> int:
    """Clean up renders that were in flight when the process died.

    A project only sits in `rendering` while a worker is driving it, and
    workers don't survive a restart — so anything found in that state at
    startup is abandoned. Left alone it would show as an eternally
    in-progress render that the user had already paid for. Refund it and
    mark it failed so they can retry.

    Returns how many were recovered.
    """
    stale = await project_store.list_interrupted()
    if not stale:
        return 0

    pool = db.optional_pool()
    recovered = 0
    for project_id in stale:
        # Claim it first. The write only lands while the project is still
        # `rendering`, so a pipeline that finished in the meantime keeps
        # its result — and we don't refund a video the user received.
        if not await project_store.fail_if_rendering(
            project_id, "Render was interrupted by a server restart. Please try again."
        ):
            logger.info("Project %s finished before it could be recovered", project_id)
            continue

        recovered += 1
        if pool is not None:
            try:
                await credits.refund_project(
                    pool, project_id, note="render interrupted by a server restart"
                )
            except Exception:  # noqa: BLE001
                logger.exception("Could not refund interrupted project %s", project_id)

    if recovered:
        logger.warning("Recovered %d render(s) interrupted by a restart", recovered)
    return recovered


# How many times one project is put back on the queue after a restart
# before it is failed and refunded — a render that keeps dying with the
# process may be what is killing it.
MAX_RESUMES = 2
_RESUMES_FILE = "resumes"


async def resume_interrupted_renders(queue: RenderTaskQueue) -> int:
    """Put back on the queue whatever a restart left unfinished.

    A deploy restarts this process. Renders that were running, and
    renders waiting in the queue — which lives in memory — used to be
    failed and refunded, or for the waiting ones simply lost: a project
    paid for and left a draft forever. Now each is started again from the
    beginning. A project resumed MAX_RESUMES times already is failed and
    refunded instead, the old behaviour.

    An extraction that had already made some of its clips is not cut
    again — that would make the same clips twice. It is finished with the
    clips it has; they are resumed themselves, as projects of their own.
    """
    resumed = 0
    for project_id in await project_store.list_resumable():
        project = await project_store.get_project(project_id)
        if project is None:
            continue
        marker = project_dir(project_id) / _RESUMES_FILE
        try:
            count = int(marker.read_text()) if marker.is_file() else 0
        except ValueError:
            count = 0
        if count >= MAX_RESUMES:
            await _give_up_after_restarts(project_id)
            continue
        if project.clip_project_ids:
            await project_store.update_project(
                project_id, status=ProjectStatus.COMPLETE, error=None
            )
            continue
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(count + 1))
        await project_store.update_project(project_id, status=ProjectStatus.DRAFT, error=None)
        await queue.submit(project.model_copy(update={"status": ProjectStatus.DRAFT}))
        resumed += 1
    if resumed:
        logger.warning("Resumed %d render(s) a restart left unfinished", resumed)
    return resumed


async def _give_up_after_restarts(project_id: str) -> None:
    await project_store.update_project(
        project_id,
        status=ProjectStatus.FAILED,
        error="Render was interrupted by server restarts. Your credits have been returned.",
    )
    pool = db.optional_pool()
    if pool is not None:
        try:
            await credits.refund_project(pool, project_id, note="render interrupted by restarts")
        except Exception:  # noqa: BLE001
            logger.exception("Could not refund project %s after restarts", project_id)


# Roughly how long a render takes on the machine that serves them, per
# unit of length. Measured across twelve real renders on the 4-vCPU
# production host: stock_media came in at 22-92s, fast_hybrid at 242-362s
# with a median of 319s for a medium. Only ~43s of that waits on
# Replicate; the rest is local TTS, Whisper and ffmpeg, which is why the
# concurrency limit is a CPU limit and not an I/O one.
#
# Used only to turn a queue position into a sentence. It is an estimate
# shown as "about", never a promise, and being 20% out is fine — the
# alternative it replaces is an unlabelled spinner.
_TYPICAL_RENDER_S = {
    # Per length unit, so a medium is twice these and a long three times.
    # Fitted to the measured totals rather than guessed: fast_hybrid
    # mediums came in at 242-251s (125 x 2 = 250) and longs at 319-362s
    # (125 x 3 = 375, deliberately the pessimistic end). stock_media ran
    # 38s for five scenes and 92s for twelve.
    VisualMode.STOCK_MEDIA: 32,
    VisualMode.FAST_HYBRID: 125,
    VisualMode.AI_VIDEO: 600,
}

# Longer presets mean more scenes, and the measured totals scale with
# scene count rather than with anything else. Same shape as the price
# multiplier in credits._LENGTH_MULTIPLIER, and for the same reason.
_LENGTH_UNITS = {
    VideoLength.SHORT: 1,
    VideoLength.MEDIUM: 2,
    VideoLength.LONG: 3,
}


# More audio to read than this makes a job heavy (see RenderTaskQueue).
HEAVY_READ_S = 300.0


async def _is_heavy(project: Project, settings: Settings) -> bool:
    """Whether a job reads enough audio to hold a worker for long: an
    extraction over a long window, or a caption or dub of a long video.
    Beat edits and generated videos are light — their time does not grow
    with anything a user uploads at an hour long."""
    config = project.config
    if config.source != ProjectSource.UPLOAD:
        return False
    window = _clip_window(config)
    if window is not None:
        return window[1] > HEAVY_READ_S
    if not project.source_path:
        return False
    try:
        probed = await uploads.probe(Path(project.source_path), settings.ffprobe_binary)
    except Exception:  # noqa: BLE001 - unreadable here fails later, where it is reported
        return False
    return probed.duration_s > HEAVY_READ_S


class RenderTaskQueue:
    """Bounded async worker pool so heavy renders don't all fight for the
    same GPU/CPU at once. Projects submitted beyond `max_concurrent`
    simply wait in the asyncio.Queue until a worker frees up.

    It also remembers the order it is holding them in. A queued render is
    indistinguishable from a stuck one from the outside — the project sits
    at `draft`, no progress event is emitted because no worker has picked
    it up, and the page shows the same waiting state whether the answer is
    "ten seconds" or "ninety minutes". At two concurrent renders and ~5.5
    minutes each, the tenth person in line waits half an hour, so this is
    the difference between a queue and an outage as far as they can tell.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        # Two lanes, light and heavy, each first in first out. A heavy job
        # (an hour of audio to read) took a worker for half an hour, and with
        # two workers two of them stopped every caption and edit behind them.
        # Now a free worker takes light work first, and heavy work never
        # holds every worker: one is always left for the light lane.
        self._light: deque[Project] = deque()
        self._heavy: deque[Project] = deque()
        self._ready = asyncio.Condition()
        self._running_heavy = 0
        self._draining = False
        self._workers: list[asyncio.Task] = []
        self._running: set[str] = set()

    @property
    def _waiting(self) -> list[str]:
        """Ids in the order they will most likely start: light, then heavy."""
        return [p.config.id for p in (*self._light, *self._heavy)]

    def waiting_ahead_of(self, project_id: str) -> int | None:
        """How many renders will start before this one, or None.

        None means the question does not apply: the project is already
        running, has finished, or was never queued here. Zero means it is
        next, which is worth saying out loud and is not the same as None.
        """
        try:
            return self._waiting.index(project_id)
        except ValueError:
            return None

    def estimated_wait_s(self, project: Project) -> int | None:
        """A rough seconds-until-started for a queued project."""
        ahead = self.waiting_ahead_of(project.config.id)
        if ahead is None:
            return None
        per_render = _TYPICAL_RENDER_S.get(project.config.visual_mode, 180)
        length = _LENGTH_UNITS.get(project.config.video_length, 1)
        workers = max(1, self._settings.max_concurrent_renders)
        # The renders currently running have to finish first, so on
        # average half of one of them is still ahead of the queue.
        return int((ahead // workers) * per_render * length + per_render * length / 2)

    def start(self) -> None:
        for _ in range(self._settings.max_concurrent_renders):
            self._workers.append(asyncio.create_task(self._worker_loop()))

    async def stop(self, drain_s: float = 0.0) -> None:
        """Stop the workers — after letting what is running finish, for up
        to `drain_s`. Nothing new is started meanwhile; what is still
        running at the end is picked up again by `resume_interrupted_renders`
        when the next process starts, so a deploy no longer fails it."""
        self._draining = True
        deadline = time.monotonic() + max(0.0, drain_s)
        while self._running and time.monotonic() < deadline:
            await asyncio.sleep(0.5)
        if self._running:
            logger.warning(
                "Stopping with %d render(s) still running; they resume on the next start",
                len(self._running),
            )
        for worker in self._workers:
            worker.cancel()
        self._workers.clear()

    def _heavy_limit(self) -> int:
        return max(1, self._settings.max_concurrent_renders - 1)

    async def submit(self, project: Project) -> None:
        # Classified before it is queued, and queued before this returns,
        # so a position is available from the moment the request that
        # queued it does.
        heavy = await _is_heavy(project, self._settings)
        async with self._ready:
            (self._heavy if heavy else self._light).append(project)
            self._ready.notify_all()

    async def _next(self) -> tuple[Project, bool]:
        async with self._ready:
            while True:
                if self._draining:
                    await self._ready.wait()
                    continue
                if self._light:
                    return self._light.popleft(), False
                if self._heavy and self._running_heavy < self._heavy_limit():
                    self._running_heavy += 1
                    return self._heavy.popleft(), True
                await self._ready.wait()

    async def _worker_loop(self) -> None:
        while True:
            project, heavy = await self._next()
            project_id = project.config.id
            self._running.add(project_id)
            try:
                # Uploads and generated projects share this queue on
                # purpose: both are ffmpeg- and Whisper-bound, so they
                # compete for the same machine and should respect the same
                # concurrency limit.
                if project.config.source == ProjectSource.BEAT_EDIT:
                    await run_beat_edit_pipeline(project, self._settings)
                elif project.config.source == ProjectSource.UPLOAD:
                    # The queue passes itself in so an extraction can put
                    # its clips back on it rather than rendering them
                    # inside this worker's slot.
                    await run_upload_pipeline(project, self._settings, self.submit)
                else:
                    await run_pipeline(project, self._settings)
                await _settle_referral(project_id)
            finally:
                self._running.discard(project_id)
                if heavy:
                    async with self._ready:
                        self._running_heavy -= 1
                        self._ready.notify_all()


def character_sheet_path(root: Path) -> Path:
    """Where a project keeps its series character's sheet: outside
    visuals/, which is discarded once the render is done, because the next
    episode is drawn from it (core/storage.discard_intermediates)."""
    return root / "series" / "character.png"


async def _character_sheet(look: str, root: Path, previous, config, settings) -> Path | None:
    """The series character's reference sheet: the previous episode's when
    there is one, else drawn now. None when it cannot be had — the scenes
    are then drawn without it rather than not at all."""
    path = character_sheet_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if previous is not None:
        earlier = character_sheet_path(project_dir(previous.config.id))
        if earlier.is_file():
            shutil.copyfile(earlier, path)
            # The words it was drawn from go with it (visual_engine.character_look).
            path.with_suffix(".txt").write_text(look, encoding="utf-8")
            return path
    if visual_engine.image_backend(settings) is not visual_engine.ImageBackend.REPLICATE:
        return None
    try:
        return await visual_engine.generate_character_sheet(
            look, path, settings, art_styles.by_id(config.art_style)
        )
    except Exception:
        logger.warning("Could not draw the character sheet", exc_info=True)
        return None


def voice_for_scene(
    scene: Scene, script, voice: VoiceConfig, language: str | None = None
) -> VoiceConfig:
    """Who says this line, in their own voice: a story's cast member when
    they are speaking, else the narrator — the first of the cast, whose
    voice is the story's. Everything but the voice is the project's."""
    cast = getattr(script, "cast", None) or []
    if getattr(script, "narrator", None) and scene.speaker in (None, "narrator"):
        # A planned story's narrator is nobody in the cast: their own voice
        # when one was picked, else the one the project asked for.
        if script.narrator_voice_id:
            from app.services.narration import provider_for

            return voice.model_copy(update={
                "voice_id": script.narrator_voice_id,
                "provider": provider_for(script.narrator_voice_id),
                # The reference stories run at ~122 words a minute; the
                # first planned one, at v3's own pace, at ~105.
                "rate": "+10%",
            })
        return voice
    if not cast:
        return voice
    speaker = next((m for m in cast if m.name == scene.speaker), cast[0])
    if not speaker.voice_id:
        return voice
    from app.schemas.project import TTSProvider
    from app.services.narration import acting_instructions, provider_for

    # The engine follows the voice: an ElevenLabs id sent to MiniMax failed
    # the first acted episode with "voice id not exist".
    provider = provider_for(speaker.voice_id)
    update: dict = {"voice_id": speaker.voice_id, "provider": provider}
    if provider == TTSProvider.OPENAI:
        # Every line its own direction: who, how they feel, which language.
        update["instructions"] = acting_instructions(
            speaker, scene.audio.tone, scene.speaker == "narrator" or scene.speaker is None,
            language or "en",
        )
        update["rate"] = "+0%"
    return voice.model_copy(update=update)


def cast_sheet_path(root: Path, name: str) -> Path:
    """A cast member's character sheet, outside visuals/ like the outbreak
    survivor's, so the next episode is drawn from it."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") or "member"
    return root / "series" / "cast" / f"{slug}.png"


async def _cast_sheets(script, root: Path, previous, config, settings) -> dict[str, Path]:
    """Each cast member who appears in a picture, drawn once — or copied
    from the previous episode — and described in words beside the sheet."""
    in_frame = {name for scene in script.scenes for name in scene.cast}
    members = [m for m in script.cast if m.name in in_frame]
    if not members:
        return {}
    out: dict[str, Path] = {}
    todo = []
    for member in members:
        path = cast_sheet_path(root, member.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        look = ", ".join(
            p for p in (f"{member.age}-year-old {member.gender}" if member.age else member.gender,
                        member.look) if p
        )
        earlier = cast_sheet_path(project_dir(previous.config.id), member.name) if previous else None
        if path.is_file():
            # Drawn already, for the cast review: the face the owner approved.
            out[member.name] = path
        elif earlier is not None and earlier.is_file():
            shutil.copyfile(earlier, path)
            path.with_suffix(".txt").write_text(look, encoding="utf-8")
            out[member.name] = path
        else:
            todo.append((member.name, look, path))
    if todo and visual_engine.image_backend(settings) is visual_engine.ImageBackend.REPLICATE:
        style = art_styles.by_id(config.art_style)

        async def draw(name: str, look: str, path: Path) -> None:
            if await _with_retries(
                lambda: visual_engine.generate_character_sheet(look, path, settings, style),
                f"{name}'s character sheet",
            ):
                out[name] = path

        await asyncio.gather(*(draw(*job) for job in todo))
        missing = [name for name, _, _ in todo if name not in out]
        if missing:
            # Without a sheet a person is drawn from words alone, a new
            # stranger every shot: one rate-limited episode came out with an
            # old woman, a blond boy and three different husbands. Better to
            # stop and refund than to deliver that.
            raise RuntimeError(
                "The image service was too busy to draw "
                + ", ".join(missing)
                + "; your credits were refunded. Please try again in a few minutes."
            )
    return out


async def _with_retries(make, what: str, attempts: int = 3, wait_s: float = 20.0) -> bool:
    """Run a one-off drawing a few times before giving up: the sheets a whole
    episode is drawn from were the first thing lost to Replicate rate
    limits (167 429s in one evening)."""
    for attempt in range(1, attempts + 1):
        try:
            await make()
            return True
        except Exception:
            logger.warning("Could not draw %s (attempt %d/%d)", what, attempt, attempts,
                           exc_info=True)
            if attempt < attempts:
                await asyncio.sleep(wait_s * attempt)
    return False


def location_plate_path(root: Path, location_id: str) -> Path:
    """A story place's plate, kept with the series like the cast sheets."""
    slug = re.sub(r"[^a-z0-9]+", "-", location_id.casefold()).strip("-") or "place"
    return root / "series" / "locations" / f"{slug}.png"


async def _location_plates(script, root: Path, previous, config, settings) -> dict[str, Path]:
    """Each place a shot happens in, drawn once — or copied from the
    previous episode, so episode two is in the same rooms."""
    used = {scene.location for scene in script.scenes if scene.location}
    places = [loc for loc in getattr(script, "locations", []) if loc.id in used]
    out: dict[str, Path] = {}
    todo = []
    for loc in places:
        path = location_plate_path(root, loc.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        earlier = location_plate_path(project_dir(previous.config.id), loc.id) if previous else None
        if earlier is not None and earlier.is_file():
            shutil.copyfile(earlier, path)
            out[loc.id] = path
        else:
            todo.append((loc.id, loc.look, path))
    if todo and visual_engine.image_backend(settings) is visual_engine.ImageBackend.REPLICATE:
        style = art_styles.by_id(config.art_style)

        async def draw(loc_id: str, look: str, path: Path) -> None:
            if await _with_retries(
                lambda: visual_engine.generate_location_plate(look, path, settings, style),
                f"location {loc_id}",
            ):
                out[loc_id] = path

        await asyncio.gather(*(draw(*job) for job in todo))
    return out


async def _night_plates(script, plates: dict[str, Path], previous, settings) -> dict[str, Path]:
    """A night version of each place a shot happens in after dark, edited
    from its plate once per series — or copied from the previous episode."""
    at_night = visual_engine.night_scenes(script.scenes)
    night = {s.location for s in script.scenes if s.location in plates and s.index in at_night}
    out: dict[str, Path] = {}
    todo = []
    for loc in sorted(night):
        path = visual_engine.night_plate_path(plates[loc])
        earlier = (
            visual_engine.night_plate_path(location_plate_path(project_dir(previous.config.id), loc))
            if previous
            else None
        )
        if path.is_file():
            out[loc] = path
        elif earlier is not None and earlier.is_file():
            shutil.copyfile(earlier, path)
            out[loc] = path
        else:
            todo.append((loc, path))
    if todo and visual_engine.image_backend(settings) is visual_engine.ImageBackend.REPLICATE:

        async def draw(loc: str, path: Path) -> None:
            if await _with_retries(
                lambda: visual_engine.generate_night_plate(plates[loc], path, settings),
                f"night {loc}",
            ):
                out[loc] = path

        await asyncio.gather(*(draw(*job) for job in todo))
    return out


async def _puppet_cast(script, root: Path, previous, config, settings) -> dict:
    """Each cast member in frame as a puppet: drawn once — or copied from the
    previous episode — then loaded. A person whose poses cannot be drawn
    stops the render, as a missing sheet does: strangers are worse."""
    in_frame = {name for scene in script.scenes for name in scene.cast}
    members = [m for m in script.cast if m.name in in_frame]
    style = art_styles.by_id(config.art_style)
    out: dict = {}

    async def ready(member) -> None:
        folder = puppets.puppet_dir(root, member.name)
        earlier = puppets.puppet_dir(project_dir(previous.config.id), member.name) if previous else None
        if (folder / "cutout.png").is_file():
            pass  # drawn already, for the cast review
        elif earlier is not None and (earlier / "cutout.png").is_file():
            if folder.exists():
                shutil.rmtree(folder)
            shutil.copytree(earlier, folder)
        else:
            look = ", ".join(
                p for p in (f"{member.age}-year-old {member.gender}" if member.age else member.gender,
                            member.look) if p
            )
            await _with_retries(
                lambda: puppets.draw_puppet(look, folder, settings, style), f"{member.name}'s puppet"
            )
        puppet = puppets.load_puppet(folder)
        if puppet is not None:
            out[member.name] = puppet

    await asyncio.gather(*(ready(m) for m in members))
    missing = [m.name for m in members if m.name not in out]
    if missing:
        raise RuntimeError(
            "The image service was too busy to draw " + ", ".join(missing)
            + "; your credits were refunded. Please try again in a few minutes."
        )
    return out


def member_look(member) -> str:
    """What a cast member is drawn from: age and sex, then their look."""
    return ", ".join(
        p for p in (f"{member.age}-year-old {member.gender}" if member.age else member.gender,
                    member.look) if p
    )


def cast_portrait(root: Path, name: str, puppet: bool) -> Path:
    """The picture of a cast member the review shows: the puppet's portrait
    or the character sheet, whichever the series is drawn from."""
    return puppets.puppet_dir(root, name) / "neutral.png" if puppet else cast_sheet_path(root, name)


async def redraw_cast_member(project, name: str, settings) -> None:
    """Draw one cast member again from their (edited) look, in place."""
    config = project.config
    member = next(m for m in project.script.cast if m.name == name)
    root = project_dir(config.id)
    style = art_styles.by_id(config.art_style)
    if config.puppet:
        folder = puppets.puppet_dir(root, name)
        if folder.exists():
            shutil.rmtree(folder)
        await puppets.draw_puppet(member_look(member), folder, settings, style)
        if puppets.load_puppet(folder) is None:
            raise RuntimeError(f"{name} could not be drawn")
    else:
        path = cast_sheet_path(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        await visual_engine.generate_character_sheet(member_look(member), path, settings, style)


async def _animate_story(
    script, config, settings, paths: Path, sheets: dict[str, Path], place_for, width: int, height: int
) -> None:
    """A planned story's beats animated a few at a time (engines/animation):
    each take generated from the cast's sheets and the places' plates, then
    cut into one clip per beat at the beat's voice. A take that fails leaves
    its beats to the per-shot path."""
    from app.engines.render_engine import probe_duration_ms

    audio_s: dict[int, float] = {}
    for scene in script.scenes:
        if scene.audio.audio_path and Path(scene.audio.audio_path).is_file():
            audio_s[scene.index] = (
                await probe_duration_ms(Path(scene.audio.audio_path), settings.ffprobe_binary) / 1000
            )
        else:
            audio_s[scene.index] = (scene.audio.duration_ms or 3000) / 1000
    lengths = animation.clip_lengths(script.scenes, audio_s, settings.scene_gap_s)
    segments = animation.plan_segments([s for s in script.scenes if not s.is_outro], lengths)
    looks = {m.name: f"{m.age}-year-old {m.gender}, {m.look}" if m.age else m.look for m in script.cast}
    style_name = art_styles.by_id(config.art_style).name
    aspect = "9:16" if height > width else "16:9" if width > height else "1:1"
    out_dir = paths / "visuals"
    out_dir.mkdir(parents=True, exist_ok=True)

    async def one(k: int, segment) -> None:
        prompt, refs, audios = animation.segment_request(
            segment, sheets, looks, place_for, style_name, animation.speaking_lines(segment)
        )
        take = out_dir / f"take_{k:02d}.mp4"
        clips = [out_dir / f"scene_{s.index:02d}_take.mp4" for s in segment.scenes]
        try:
            await animation.animate_segment(
                segment, prompt, refs, take, settings, aspect, audios,
                resolution=credits.PREVIEW_RESOLUTION if config.preview else None,
            )
            await animation.cut_take(take, segment, clips, settings.ffmpeg_binary)
        except Exception:
            logger.warning("Animated take %d failed; its beats are drawn shot by shot", k, exc_info=True)
            return
        for scene, clip in zip(segment.scenes, clips, strict=True):
            scene.visual.asset_path = str(clip)
            scene.visual.mode = VisualMode.AI_VIDEO
            scene.visual.drawn_with = animation.TAKE_MARK

    await asyncio.gather(*(one(k, seg) for k, seg in enumerate(segments)))
