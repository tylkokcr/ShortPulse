"""A planned story animated: several shots at a time, as one take.

The animated mode used to draw each shot as a still and then move it
(image-to-video, a few seconds a clip): every shot a picture that sways,
and the cut between two of them a jump between two pictures. The faceless
stories it is compared with are animation — people walk, a cup slides off a
tray and breaks, the camera cuts to a close-up and back.

A multi-shot video model does that from references. Given the story's
people (their sheets) and places (their plates) as reference images and a
prompt that lists three or four shots with their timing, Seedance 2.0 draws
one 8-12 s take with those cuts in it, the faces and rooms the references'
(tested 2026-12-07 on a sinking-ship story: the steward, the girl and her
toy rabbit, the corridor and the deck all held across shots and takes).

So a story's beats are grouped into segments (consecutive, at most
SEGMENT_MAX_S of narration and SEGMENT_MAX_BEATS beats), each segment is
one generation timed to its beats' voices, and the take is cut back into
one clip per beat at the voices' lengths — which is what lets captions,
cards, music and assembly run exactly as they do for any scene, and the
clips play back to back as the take they were cut from.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import math
from dataclasses import dataclass
from pathlib import Path

from app.schemas.project import Scene

logger = logging.getLogger(__name__)

SEGMENT_MAX_S = 12.0
SEGMENT_MAX_BEATS = 4
# The model takes whole seconds, 4 at the least; the take is cut to the
# voices afterwards, so a little over is free and a little under is not.
MIN_TAKE_S = 4
MAX_TAKE_S = 15
MAX_REFERENCES = 9
# The model's own limits on audio references: three, 15 s between them.
MAX_AUDIOS = 3
MAX_AUDIO_S = 15.0
# scene.visual.drawn_with on a clip cut from a take: the renderer leaves it
# as it is (no punch-in at its start — that would jolt the middle of a take).
TAKE_MARK = "animation-take"


def clip_lengths(scenes: list[Scene], audio_s: dict[int, float], gap_s: float) -> dict[int, float]:
    """Each beat's clip length exactly as render_engine.render_scenes will
    make it: its voice, the gap, and a breath more where the next line is
    someone else's."""
    out: dict[int, float] = {}
    for i, scene in enumerate(scenes):
        nxt = scenes[i + 1] if i + 1 < len(scenes) else None
        handover = bool(nxt is not None and scene.speaker and nxt.speaker and nxt.speaker != scene.speaker)
        out[scene.index] = audio_s[scene.index] + gap_s + (0.25 if handover else 0.0)
    return out


@dataclass
class Segment:
    scenes: list[Scene]
    durations: list[float]  # each beat's clip length: its voice and the gap

    @property
    def total(self) -> float:
        return sum(self.durations)

    @property
    def take_s(self) -> int:
        return min(MAX_TAKE_S, max(MIN_TAKE_S, math.ceil(self.total + 0.2)))


def plan_segments(scenes: list[Scene], durations: dict[int, float]) -> list[Segment]:
    """Consecutive beats grouped into takes of at most SEGMENT_MAX_S and
    SEGMENT_MAX_BEATS. A beat longer than a take on its own is a take of
    its own (cut at MAX_TAKE_S; the clip then holds its last frame)."""
    out: list[Segment] = []
    current: list[Scene] = []
    lengths: list[float] = []
    for scene in scenes:
        length = durations[scene.index]
        if current and (sum(lengths) + length > SEGMENT_MAX_S or len(current) == SEGMENT_MAX_BEATS):
            out.append(Segment(current, lengths))
            current, lengths = [], []
        current.append(scene)
        lengths.append(length)
    if current:
        out.append(Segment(current, lengths))
    return out


def _uri(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".mp3", ".wav", ".m4a"):
        kind = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4"}[suffix]
    else:
        kind = "image/jpeg" if suffix in (".jpg", ".jpeg") else "image/png"
    return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode()


def speaking_lines(segment: Segment) -> dict[int, Path]:
    """The take's spoken lines whose speaker is in the picture, by beat
    index: each is given to the model as an audio reference so the lips
    move with it (tested 2026-12-07). The model re-voices what it hears and
    changes words, so its sound is never used — the clips are cut silent
    and our own line plays over them at the same time."""
    out: dict[int, Path] = {}
    total = 0.0
    for scene, length in zip(segment.scenes, segment.durations, strict=True):
        path = Path(scene.audio.audio_path) if scene.audio.audio_path else None
        if (
            scene.speaker in (None, "narrator")
            or scene.speaker not in scene.cast
            or path is None
            or not path.is_file()
            or len(out) == MAX_AUDIOS
            or total + length > MAX_AUDIO_S
        ):
            continue
        out[scene.index] = path
        total += length
    return out


def segment_request(
    segment: Segment,
    sheets: dict[str, Path],
    looks: dict[str, str],
    place_for,
    style_name: str,
    lines_spoken: dict[int, Path] | None = None,
) -> tuple[str, list[Path], list[Path]]:
    """The prompt for one take, the reference images it names, in order
    (the people in its shots, then the places), and the spoken lines it
    lip-syncs (speaking_lines)."""
    lines_spoken = lines_spoken or {}
    audios: list[Path] = []
    refs: list[Path] = []
    names: list[str] = []
    for scene in segment.scenes:
        for name in scene.cast:
            if name in sheets and name not in names and sheets[name].is_file():
                names.append(name)
    places: list[Path] = []
    for scene in segment.scenes:
        plate = place_for(scene)
        if plate is not None and plate.is_file() and plate not in places:
            places.append(plate)
    names = names[:4]
    places = places[: MAX_REFERENCES - len(names)]
    lines = [
        f"{style_name} animation, in exactly the drawing style of the reference images.",
    ]
    for name in names:
        refs.append(sheets[name])
        look = looks.get(name, "")
        lines.append(f"[Image{len(refs)}] is one of the people in this story ({look}).")
    place_tag: dict[Path, str] = {}
    for plate in places:
        refs.append(plate)
        place_tag[plate] = f"[Image{len(refs)}]"
        lines.append(f"[Image{len(refs)}] is a place in this story; keep its layout, furniture and colours.")
    start = 0.0
    for k, (scene, length) in enumerate(zip(segment.scenes, segment.durations, strict=True), start=1):
        end = start + length
        plate = place_for(scene)
        where = f" In {place_tag[plate]}." if plate in place_tag else ""
        if scene.index in lines_spoken and scene.speaker in names:
            # A spoken line is a close-up of the speaker alone. With two
            # faces in the shot the model moved whichever faced the camera
            # — the listener's lips on the speaker's line (2026-12-17).
            audios.append(lines_spoken[scene.index])
            me = f"[Image{names.index(scene.speaker) + 1}]"
            lines.append(
                f"Shot {k}, {start:.1f}-{end:.1f}s:{where} Close-up of {me} alone in the frame, "
                f"face turned to the camera, saying the line in [Audio{len(audios)}] with the "
                f"lips moving exactly with it from the first frame of the shot; no other face "
                f"in view. The moment: {scene.visual.prompt.strip()}"
            )
            start = end
            continue
        who = ""
        if scene.cast:
            people = [f"[Image{names.index(n) + 1}]" for n in scene.cast if n in names]
            if people:
                who = " With " + " and ".join(people) + "."
        lines.append(
            f"Shot {k}, {start:.1f}-{end:.1f}s:{where}{who} {scene.visual.prompt.strip()}"
        )
        start = end
    lines.append(
        "Cut between the shots. Smooth, continuous character animation with natural movement, "
        "acting and expressions; the camera moves with the action. The same faces, hair and "
        "clothes as the references in every shot, and nobody else unless a shot asks for them. "
        "No text, no captions, no speech bubbles, no watermark."
    )
    return "\n".join(lines), refs, audios


async def animate_segment(
    segment: Segment,
    prompt: str,
    refs: list[Path],
    out_path: Path,
    settings,
    aspect_ratio: str = "9:16",
    audios: list[Path] | None = None,
    resolution: str | None = None,
) -> Path:
    """One take, downloaded to `out_path`."""
    from app.engines.visual_engine import _download, _replicate_output_url, _replicate_predict

    prediction = await _replicate_predict(
        {
            "version": settings.replicate_story_animation_model,
            "input": {
                "prompt": prompt,
                "reference_images": [_uri(p) for p in refs],
                "duration": segment.take_s,
                "resolution": resolution or settings.story_animation_resolution,
                "aspect_ratio": aspect_ratio,
                # The voices are ours (ElevenLabs, acted line by line); the
                # model's own Turkish was unintelligible in the test.
                "generate_audio": False,
                **({"reference_audios": [_uri(p) for p in audios]} if audios else {}),
            },
        },
        settings,
        timeout_s=1200,
    )
    await _download(_replicate_output_url(prediction), out_path)
    return out_path


async def cut_take(take: Path, segment: Segment, outputs: list[Path], ffmpeg: str = "ffmpeg") -> None:
    """The take cut into one clip per beat, at the beats' lengths. The last
    clip runs to the end of the take; the renderer holds its last frame if
    the voice outlasts it."""
    start = 0.0
    for k, (length, out) in enumerate(zip(segment.durations, outputs, strict=True)):
        last = k == len(outputs) - 1
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(take)]
        if not last:
            args += ["-t", f"{length:.3f}"]
        args += [
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            str(out),
        ]
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
        )
        _, err = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"Could not cut the take: {err.decode(errors='ignore')[:300]}")
        start += length
