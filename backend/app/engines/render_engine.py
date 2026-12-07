"""FFmpeg assembly core: turns per-scene visual + audio assets and a
generated .ass subtitle track into the final vertical .mp4.

Pipeline:
  1. Normalize each scene into its own clip at the target resolution/fps:
       - still image  -> Ken Burns pan/zoom (`zoompan`) for `duration_s`.
       - video asset  -> scale-to-fill + center-crop, looped/trimmed to
                         `duration_s`.
     Each scene clip gets its own voiceover track muxed in.
  2. Concatenate scene clips (concat demuxer — cheap, no re-encode needed
     since every clip is produced with identical codec params).
  3. In a single final pass: burn in the .ass subtitles, mix background
     music under the voice track with sidechain-compression ducking, and
     encode to H.264/AAC.

All ffmpeg invocations run via asyncio subprocesses so the FastAPI event
loop stays responsive; callers should still expect this to be CPU-bound
and slow on the render machine.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.config import FONTS_DIR
from app.engines.subtitle_engine import absolute_words, build_ass_subtitles
from app.schemas.project import MusicConfig, Scene, SubtitleStyle, VisualMode
from app.services import profanity, reframe

logger = logging.getLogger(__name__)

# Every scene clip is encoded with these exact audio parameters. The
# concat step below stream-copies, which produces a corrupt AAC stream if
# clips disagree on sample rate or channel count — and they otherwise would,
# since TTS voices vary (Piper is 22.05kHz mono) and stock footage carries
# 48kHz stereo. Pinning them here is what makes the copy safe.
_CLIP_AUDIO_FORMAT = ("-ar", "48000", "-ac", "1")

# Move the moov atom (the index a player needs to know what's in the file)
# from the end to the front. Without it a browser has to download the whole
# file before it can show a single frame: a <video> element sits at
# readyState 0 with no error, looking like a broken player rather than a
# slow one. Costs one extra pass over the output at write time.
_FASTSTART = ("-movflags", "+faststart")

# The censor tone. 1kHz is the one broadcast has used for decades, which
# is the point: it reads as "this was removed on purpose" rather than as
# a fault in the audio.
BLEEP_HZ = 1000

_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


class RenderError(RuntimeError):
    pass


@dataclass
class RenderTarget:
    width: int = 1080
    height: int = 1920
    fps: int = 30


# Shared default so it isn't constructed in a function signature, where it
# would be evaluated once at import and shared anyway — just less visibly.
_DEFAULT_TARGET = RenderTarget()


async def _run_ffmpeg(args: list[str], ffmpeg_binary: str = "ffmpeg") -> None:
    cmd = [ffmpeg_binary, "-y", "-hide_banner", "-loglevel", "error", *args]
    logger.debug("ffmpeg %s", " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RenderError(f"ffmpeg failed ({' '.join(cmd)}):\n{stderr.decode(errors='ignore')}")


# Silence appended after each scene's voiceover so consecutive sentences
# don't run together. Without it every clip ended on the last syllable and
# the next one started in the same instant, which sounds like the narrator
# is interrupting themselves.
DEFAULT_SCENE_GAP_S = 0.35


async def _scene_duration_s(
    scene: Scene, ffprobe_binary: str = "ffprobe", gap_s: float = DEFAULT_SCENE_GAP_S
) -> float:
    """How long this scene's clip should run: the voiceover's real length
    plus a breath of silence.

    Measured from the audio file rather than `audio.duration_ms`, which at
    this point is the end of the *last transcribed word* — Whisper places
    that boundary at the final vowel, so trusting it cut 80-250ms off every
    scene, clipping trailing consonants and leaving no pause before the
    next line. The probe is the ground truth; the word timings stay useful
    for subtitles, which is what they were measured for.
    """
    if scene.audio.audio_path:
        try:
            return await _probe_duration_ms(Path(scene.audio.audio_path), ffprobe_binary) / 1000 + gap_s
        except RenderError:
            logger.warning(
                "Could not probe audio for scene %s; falling back to script timing",
                scene.index,
            )
    if scene.audio.duration_ms:
        return scene.audio.duration_ms / 1000 + gap_s
    return scene.duration_s


async def run_ffmpeg(args: list[str], ffmpeg_binary: str = "ffmpeg") -> None:
    """Run one ffmpeg invocation, raising RenderError on a non-zero exit.

    A thin public name for `_run_ffmpeg` so other services can build a
    filtergraph of their own (services/dubbing.py does) without either
    reaching into this module's privates or growing a second, differently
    behaved subprocess wrapper.
    """
    await _run_ffmpeg(args, ffmpeg_binary)


async def probe_duration_ms(path: Path, ffprobe_binary: str = "ffprobe") -> int:
    """Exact container duration in ms. Public alias of `_probe_duration_ms`."""
    return await _probe_duration_ms(path, ffprobe_binary)


async def _probe_duration_ms(path: Path, ffprobe_binary: str) -> int:
    """Exact container duration, in ms, of a rendered clip or an audio file.

    For clips: frame-rate quantization means one asked for e.g. 4.440s
    can't land there exactly (4.44s * 30fps = 133.2, not a whole frame
    count), so this reads back what actually got encoded and downstream
    timing (subtitles) is based on ground truth rather than the request.

    `format=duration` is a container property, so the `v:0` stream filter
    below doesn't exclude audio-only inputs — the same helper measures a
    voiceover file (see `_scene_duration_s`).
    """
    cmd = [
        ffprobe_binary,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "format=duration",
        "-of", "csv=p=0",
        str(path),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RenderError(f"ffprobe failed ({' '.join(cmd)}):\n{stderr.decode(errors='ignore')}")
    return round(float(stdout.decode().strip()) * 1000)


def _ken_burns_frames(
    image_path: Path, target: RenderTarget, index: int, total_frames: int, entrance: bool = False
):
    """The Ken Burns move as frames, drawn with OpenCV at the output size.

    ffmpeg's zoompan places its window on whole pixels, so it only moves
    smoothly over a hugely oversized source: the path below scales every
    still to 8000px wide (113 megapixels for a vertical one) and resamples
    that for every frame — about a minute a scene on the hosted server, a
    quarter of an hour for a ten-scene "what if?". An affine warp samples
    between pixels, so it moves just as smoothly (0.1px frame-to-frame
    wobble against zoompan's 0.11 at 8000px, measured) from an image the
    size of the frame. Same moves as the zoompan path: zoom in or out by
    turns, from the centre or the left edge, drifting slowly down.

    Yields BGR frames; None when OpenCV is not installed.
    """
    try:
        import cv2
    except ImportError:
        return None
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        return None
    width, height = target.width, target.height
    cover = max(width / image.shape[1], height / image.shape[0])
    # A little larger than the frame, so the drift has room at zoom 1.0.
    base_scale = cover * 1.04
    base = cv2.resize(
        image,
        (max(width, round(image.shape[1] * base_scale)), max(height, round(image.shape[0] * base_scale))),
        interpolation=cv2.INTER_AREA if base_scale < 1 else cv2.INTER_CUBIC,
    )
    bh, bw = base.shape[:2]
    zoom_start, zoom_end = (1.0, 1.15) if index % 2 == 0 else (1.15, 1.0)
    from_left = index % 4 >= 2

    def frames():
        import math

        import numpy as np

        fps = target.fps
        sweep = None
        if entrance and index > 0:
            # A diagonal coordinate across the frame, for the light that
            # sweeps over the opening of each scene.
            ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
            sweep = (xs + 0.45 * ys) / (width + 0.45 * height)
            warm = np.array([200, 228, 255], dtype=np.float32)  # BGR, a warm white
        for k in range(total_frames):
            f = k / max(total_frames - 1, 1)
            t = k / fps
            z = zoom_start + (zoom_end - zoom_start) * f
            if sweep is not None:
                # The cut lands: in 12% closer, settling in a fifth of a second.
                z *= 1 + 0.12 * math.exp(-t / 0.09)
            win_w, win_h = width / z, height / z
            x0 = 0.0 if from_left else (bw - win_w) / 2
            x0 = min(max(x0, 0.0), bw - win_w)
            y0 = min(max((bh - win_h) / 2 + f * 0.02 * bh, 0.0), bh - win_h)
            m = np.array([[z, 0, -x0 * z], [0, z, -y0 * z]], dtype=np.float32)
            frame = cv2.warpAffine(
                base, m, (width, height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT
            )
            if sweep is not None and t < 0.6:
                out = frame.astype(np.float32)
                flash = 0.55 * math.exp(-t / 0.05)
                if flash > 0.01:
                    out += (255 - out) * flash
                centre = -0.25 + (t / 0.6) * 1.5
                band = np.exp(-(((sweep - centre) / 0.09) ** 2)) * 0.32
                out += band[..., None] * (warm - out) * (1 - flash)
                frame = np.clip(out, 0, 255).astype(np.uint8)
            yield frame

    return frames()


async def _render_image_scene_clip(
    scene: Scene,
    target: RenderTarget,
    output_path: Path,
    ffmpeg_binary: str,
    duration: float,
    entrance: bool = False,
) -> None:
    """Ken Burns effect: slow zoom + pan across the still image, cropped to
    the vertical frame. Direction alternates per scene so consecutive
    clips don't all drift the same way."""
    total_frames = max(round(duration * target.fps), 1)
    exact = total_frames / target.fps
    frames = _ken_burns_frames(
        Path(str(scene.visual.asset_path)), target, scene.index, total_frames, entrance=entrance
    )
    if frames is not None:
        await _encode_frames(
            frames,
            target,
            [
                "-i", str(scene.audio.audio_path),
                "-t", f"{exact:.6f}",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-af", f"apad=whole_dur={exact:.6f}",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                *_CLIP_AUDIO_FORMAT,
                str(output_path),
            ],
            ffmpeg_binary,
        )
        return
    await _render_image_scene_clip_zoompan(scene, target, output_path, ffmpeg_binary, duration)


async def _encode_frames(frames, target: RenderTarget, rest: list[str], ffmpeg_binary: str) -> None:
    """Feed raw BGR frames to ffmpeg as its first input; `rest` is the rest
    of the command line. Runs in a thread — the frames are numpy work and
    the pipe write blocks."""
    import subprocess

    cmd = [
        ffmpeg_binary, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{target.width}x{target.height}", "-r", str(target.fps), "-i", "-",
        *rest,
    ]

    def run() -> None:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            for frame in frames:
                proc.stdin.write(frame.tobytes())
        except BrokenPipeError:
            pass
        finally:
            proc.stdin.close()
        stderr = proc.stderr.read() if proc.stderr else b""
        if proc.wait() != 0:
            raise RenderError(f"ffmpeg failed ({' '.join(cmd)}):\n{stderr.decode(errors='ignore')}")

    await asyncio.to_thread(run)


async def _render_image_scene_clip_zoompan(
    scene: Scene, target: RenderTarget, output_path: Path, ffmpeg_binary: str, duration: float
) -> None:
    """The same move through ffmpeg alone, for installs without OpenCV."""
    total_frames = max(round(duration * target.fps), 1)
    # The video track can only ever be a whole number of frames long, so
    # pin the audio to that exact same frame-quantized length (via apad +
    # a hard -t cutoff) instead of letting `-shortest` guess — relying on
    # `-shortest` left video and audio inside the same clip a few tens of
    # milliseconds apart, which snowballs into audible drift once several
    # scenes are concatenated (see render_scene_clip's duration probing).
    exact_duration = total_frames / target.fps

    zoom_start, zoom_end = (1.0, 1.15) if scene.index % 2 == 0 else (1.15, 1.0)
    # Oversize the source so zoompan always has room to pan without
    # revealing empty edges, then pan diagonally across the frame.
    pan_x = "iw/2-(iw/zoom/2)" if scene.index % 4 < 2 else "0"
    pan_y = f"'ih/2-(ih/zoom/2)+(on/{total_frames})*50'"

    zoompan = (
        f"scale=8000:-2,"
        f"zoompan=z='if(lte(on,1),{zoom_start},zoom+({zoom_end}-{zoom_start})/{total_frames})'"
        f":d={total_frames}:x={pan_x}:y={pan_y}:s={target.width}x{target.height}:fps={target.fps}"
    )
    video_filter = f"{zoompan},format=yuv420p"

    args = [
        "-loop", "1",
        "-i", str(scene.visual.asset_path),
        "-i", str(scene.audio.audio_path),
        "-t", f"{exact_duration:.6f}",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", video_filter,
        "-af", f"apad=whole_dur={exact_duration:.6f}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        *_CLIP_AUDIO_FORMAT,
        str(output_path),
    ]
    await _run_ffmpeg(args, ffmpeg_binary)


# The punch-in: how long it lasts and how far it starts out.
#
# 0.35s because it has to read as the cut landing rather than as a move —
# past about half a second the eye follows it as a camera push and the
# emphasis is gone. The two amounts alternate per scene so a six-scene
# video does not tick like a metronome.
PUNCH_S = 0.35
PUNCH_ZOOMS = (1.08, 1.05)


def punch_filter(scene_index: int, target: RenderTarget, duration_s: float) -> str:
    """A quick zoom that settles, at the top of a scene.

    This is what a short-form edit does at every cut and what the product
    was missing: a static frame held for four seconds reads as a
    slideshow, however good the picture is.

    `d=1` makes zoompan emit one frame per input frame, which is what
    turns a filter written for stills into one that works on video.
    Without `x`/`y` it would zoom into the top-left corner; those two
    expressions keep the centre still while the edges come in.

    Eased out, not linear: the move has to decelerate into its resting
    size or it stops dead and looks like a dropped frame.
    """
    zoom = PUNCH_ZOOMS[scene_index % len(PUNCH_ZOOMS)]
    # `it` is the input timestamp in seconds — `t` inside zoompan is the
    # output frame's, which advances differently under d=1.
    ease = f"pow(1-it/{PUNCH_S},2)"
    z = f"if(lt(it,{PUNCH_S}),1+{zoom - 1:.4f}*{ease},1)"
    return (
        f"zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":s={target.width}x{target.height}:fps={target.fps}"
    )


async def _render_video_scene_clip(
    scene: Scene,
    target: RenderTarget,
    output_path: Path,
    ffmpeg_binary: str,
    duration: float,
    punch: bool = True,
    ffprobe_binary: str | None = None,
) -> None:
    """Scale-to-fill + center-crop a stock/AI video clip to the target
    aspect ratio, looping it if it's shorter than the scene's voiceover.

    Not a generated clip: that is one take with a beginning and an end
    (she turns to the window), and looped it jumps back to the start in
    plain view. It is slowed by up to a third to fit, then holds its last
    frame."""
    # Same reasoning as _render_image_scene_clip: pin both streams to the
    # same frame-quantized length explicitly instead of trusting
    # `-shortest`, which left video and audio a few tens of ms apart.
    total_frames = max(round(duration * target.fps), 1)
    exact_duration = total_frames / target.fps

    # Stock and AI-video clips carry whatever motion was filmed and
    # nothing else — no cut, no emphasis. The punch is the whole
    # difference between a scene and a slide.
    # Not on a clip cut from an animated take (engines/animation): the cut
    # between two of them is the middle of one continuous shot.
    from_take = scene.visual.drawn_with == "animation-take"
    motion = f",{punch_filter(scene.index, target, exact_duration)}" if punch and not from_take else ""
    generated = str(scene.visual.mode) == VisualMode.AI_VIDEO and ffprobe_binary is not None
    fit = ""
    if generated:
        clip_s = await _probe_duration_ms(Path(str(scene.visual.asset_path)), str(ffprobe_binary)) / 1000
        stretch = min(max(exact_duration / clip_s, 1.0), 1.35) if clip_s > 0 else 1.0
        fit = (
            f"setpts={stretch:.4f}*PTS,"
            f"tpad=stop_mode=clone:stop_duration={exact_duration:.3f},"
        )
    video_filter = (
        f"{fit}scale={target.width}:{target.height}:force_original_aspect_ratio=increase,"
        f"crop={target.width}:{target.height}{motion},fps={target.fps},format=yuv420p"
    )

    args = [
        *([] if generated else ["-stream_loop", "-1"]),
        "-i", str(scene.visual.asset_path),
        "-i", str(scene.audio.audio_path),
        "-t", f"{exact_duration:.6f}",
        # Stock footage often carries its own audio track. Without an
        # explicit map, ffmpeg's default stream selection prefers it over
        # the voiceover (it picks the "best" audio stream, and a 48kHz
        # stereo camera track beats 22kHz mono TTS), silently dropping the
        # narration for that scene.
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", video_filter,
        "-af", f"apad=whole_dur={exact_duration:.6f}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        *_CLIP_AUDIO_FORMAT,
        str(output_path),
    ]
    await _run_ffmpeg(args, ffmpeg_binary)


async def render_scene_clip(
    scene: Scene,
    target: RenderTarget,
    output_dir: Path,
    ffmpeg_binary: str = "ffmpeg",
    ffprobe_binary: str = "ffprobe",
    scene_gap_s: float = DEFAULT_SCENE_GAP_S,
    punch: bool = True,
    duration_override_s: float | None = None,
    sound_effects: bool = False,
) -> Path:
    """Encode one scene into a clip the concat step can stream-copy.

    `duration_override_s` re-encodes a scene to a length that was already
    decided, which is what makes replacing one scene of a finished video
    safe. The frame count is round(duration * fps), so pinning the
    duration makes the new clip frame-identical to the one it replaces —
    the concatenated timeline does not move and no subtitle word has to be
    re-timed. Without it the same audio would be re-probed and almost
    certainly give the same answer, but "almost" is not a property you can
    build a caption track on.
    """
    if not scene.visual.asset_path or not scene.audio.audio_path:
        raise RenderError(f"Scene {scene.index} is missing visual or audio assets")

    ext = Path(scene.visual.asset_path).suffix.lower()
    output_path = output_dir / f"clip_{scene.index:02d}.mp4"

    # Probed once here rather than inside each renderer: the two paths must
    # agree on the clip length, and this keeps it to a single ffprobe call.
    duration = (
        duration_override_s
        if duration_override_s is not None
        else await _scene_duration_s(scene, ffprobe_binary, scene_gap_s)
    )

    # The scene's effects (graphics.mix_scene_sfx) go into the clip, not the
    # stored scene: its audio path stays the plain voice, which is what a
    # re-roll or a re-transcription should read.
    clip_scene = scene
    card_sounds = bool(
        scene.graphic and (scene.graphic.name_card or scene.graphic.phone or scene.graphic.choice)
    )
    if sound_effects or card_sounds:
        from app.engines import graphics

        mixed = await graphics.mix_scene_sfx(scene, output_dir, ffmpeg_binary)
        if mixed is not None:
            clip_scene = scene.model_copy(
                update={"audio": scene.audio.model_copy(update={"audio_path": str(mixed)})}
            )

    if ext in _IMAGE_EXTENSIONS:
        # The hit on every cut — punch, flash, a sweep of light — comes with
        # the info graphics: both belong to the "what if?" look.
        await _render_image_scene_clip(
            clip_scene, target, output_path, ffmpeg_binary, duration, entrance=sound_effects
        )
    elif ext in _VIDEO_EXTENSIONS:
        await _render_video_scene_clip(
            clip_scene, target, output_path, ffmpeg_binary, duration, punch=punch,
            ffprobe_binary=ffprobe_binary,
        )
    else:
        raise RenderError(f"Unrecognized visual asset type: {ext}")

    # Correct the bookkept duration to what actually got encoded so
    # subtitle timing (computed from cumulative scene durations) doesn't
    # drift out of sync with the real, frame-quantized clip lengths.
    scene.audio.duration_ms = await _probe_duration_ms(output_path, ffprobe_binary)

    return output_path


async def concat_scene_clips(clip_paths: list[Path], output_dir: Path, ffmpeg_binary: str = "ffmpeg") -> Path:
    """Stream-copy concat.

    Safe only because every clip above is produced with identical codec,
    resolution, fps, pix_fmt *and* audio parameters (see
    _CLIP_AUDIO_FORMAT). Copying mismatched AAC streams doesn't error — it
    silently emits a stream whose later packets decode as garbage.
    """
    concat_list_path = output_dir / "concat_list.txt"
    concat_list_path.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in clip_paths), encoding="utf-8"
    )
    output_path = output_dir / "concatenated.mp4"
    args = ["-f", "concat", "-safe", "0", "-i", str(concat_list_path), "-c", "copy", str(output_path)]
    await _run_ffmpeg(args, ffmpeg_binary)
    return output_path


# -14 LUFS integrated with peaks under -1.5 dBTP: the level the short-video
# platforms normalise to, so a video is neither turned down nor left quiet.
LOUDNESS_TARGET = -14.0
LOUDNESS_FILTER = f"loudnorm=I={LOUDNESS_TARGET}:TP=-1.5:LRA=11,aresample=48000"


async def finalize_render(
    concatenated_video: Path,
    subtitle_ass_path: Path,
    music: MusicConfig,
    output_path: Path,
    target: RenderTarget,
    ffmpeg_binary: str = "ffmpeg",
    secondary_video: Path | None = None,
    voice_track: Path | None = None,
    bleeps: list[tuple[float, float]] | None = None,
    normalize_loudness: bool = False,
) -> Path:
    """The single composite pass: lay out the frame, burn in the text, mix
    the audio, encode.

    `normalize_loudness` brings a video this app made to LOUDNESS_TARGET,
    where Reels, TikTok and Shorts sit. Off for someone's own upload: their
    sound is theirs.

    Everything that changes what the finished file looks like happens here,
    in one ffmpeg invocation, which is what makes an edit cheap enough to
    be free — see services/editing.py.

    With `secondary_video`, the frame becomes the split-screen format: this
    video on top, that one underneath, each scaled to fill its half and
    centre-cropped. The soundtrack stays the top one's. Silencing the
    bottom clip is not a stylistic choice — the format exists to put
    ambient footage under narration, and two voices at once is unwatchable.

    `voice_track` replaces the video's own audio instead of mixing with it,
    which is what a dub is. The picture is not touched, so it cannot drift;
    the caller is responsible for handing over a track as long as the video
    (services/dubbing.py builds one on a bed of silence for exactly that
    reason). Without it the audio comes from the video, as before.
    """
    # ass filter paths must have colons/backslashes escaped for the ffmpeg
    # filtergraph parser, particularly on Windows-style paths.
    def _escape(path: Path) -> str:
        return str(path).replace("\\", "/").replace(":", "\\:")

    # `fontsdir` points libass at the font shipped with the app. Without it
    # the caption typeface is whatever the host happens to have installed,
    # which on a machine with no Montserrat — including every container —
    # is a silent substitution rather than an error.
    subtitles_filter = (
        f"ass='{_escape(subtitle_ass_path)}':fontsdir='{_escape(FONTS_DIR)}'"
    )

    inputs: list[str] = []
    if secondary_video is not None:
        # Looped so a short clip underneath still covers the whole
        # narration rather than freezing on its last frame. `-shortest`
        # below is what stops the output being infinite.
        inputs += ["-stream_loop", "-1", "-i", str(secondary_video)]
    music_enabled = bool(music.enabled and music.track_path)
    if music_enabled:
        inputs += ["-i", str(music.track_path)]
    if voice_track is not None:
        inputs += ["-i", str(voice_track)]

    # Which stream the voice comes from. Input 0 is the video, so its own
    # audio is "0:a"; a replacement track is whatever index it landed on
    # after the optional secondary and music inputs above. Everything
    # downstream refers to the voice through this one name, so the mixing
    # below reads the same whether the speech is the original or a dub.
    voice_stream = "0:a"
    if voice_track is not None:
        voice_stream = f"{1 + (secondary_video is not None) + music_enabled}:a"

    # Bleeping happens to the voice before anything else touches it, so
    # the music mix and the dub path below both work unchanged — they
    # refer to the speech through one name and that name now points at
    # the censored copy.
    #
    # Two gates rather than a filter that swaps the signal: `volume=0`
    # enabled over the spans silences the speech there, and the same
    # expression negated silences the tone everywhere else. What comes
    # out is one or the other at every instant, never both.
    bleep_chain = ""
    if bleeps:
        spans = "+".join(f"between(t,{start:.3f},{end:.3f})" for start, end in bleeps)
        # The tone only has to last as far as the final bleep; `amix`
        # takes its length from the speech, which is the first input.
        tone_len = max(end for _, end in bleeps) + 1
        bleep_chain = (
            f"[{voice_stream}]volume=0:enable='{spans}'[voice_gated];"
            f"sine=frequency={BLEEP_HZ}:sample_rate=48000:duration={tone_len:.3f}[tone_raw];"
            f"[tone_raw]volume=0:enable='not({spans})'[tone_gated];"
            f"[voice_gated][tone_gated]amix=inputs=2:duration=first:normalize=0[speech];"
        )
        voice_stream = "speech"

    if secondary_video is not None:
        half = target.height // 2
        # setsar=1 on both: vstack refuses inputs whose sample aspect
        # ratios disagree, and stock footage frequently carries a
        # non-square one.
        video_chain = (
            f"[0:v]scale={target.width}:{half}:force_original_aspect_ratio=increase,"
            f"crop={target.width}:{half},setsar=1[top];"
            f"[1:v]scale={target.width}:{half}:force_original_aspect_ratio=increase,"
            f"crop={target.width}:{half},setsar=1[bot];"
            f"[top][bot]vstack=inputs=2[stacked];"
            f"[stacked]{subtitles_filter}[vout]"
        )
    else:
        video_chain = f"[0:v]{subtitles_filter}[vout]"

    if music_enabled:
        music_index = 2 if secondary_video is not None else 1
        # The ducked mix reads the voice twice — once to key the
        # compressor, once as the thing being mixed. An *input stream*
        # can be referenced twice and ffmpeg splits it for you; a
        # filtergraph label cannot, and the bleep chain above produces
        # one. Without this the censored copy was silently dropped from
        # one of the two and the swearing came back.
        split_chain = ""
        duck_source = mix_source = voice_stream
        if bleep_chain and music.duck_on_voice:
            split_chain = f"[{voice_stream}]asplit=2[voice_key][voice_mix];"
            duck_source, mix_source = "voice_key", "voice_mix"

        audio_chain = (
            f";{split_chain}"
            f"[{music_index}:a]volume={music.volume_db}dB,aloop=loop=-1:size=2e9[music];"
            + (
                f"[music][{duck_source}]sidechaincompress=threshold=0.05:ratio=8:attack=5:release=300[ducked];"
                if music.duck_on_voice
                else "[music]anull[ducked];"
            )
            # normalize=0 is essential: amix defaults to normalize=1, which
            # auto-attenuates every input by 1/n_inputs (here, ~halves both
            # the voice and the already-ducked music) to guard against
            # clipping — that's what made the mixed music barely audible
            # and the voice noticeably quieter than the no-music path.
            + f"[{mix_source}][ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        audio_map = ["-map", "[aout]"]
    else:
        audio_chain = ""
        # Explicit, not default: with a second video input ffmpeg's stream
        # selection would be free to prefer the bottom clip's audio track
        # over the narration (see _render_video_scene_clip for the same
        # trap costing a whole scene's voiceover). A dub makes that
        # explicitness load-bearing rather than defensive — the track we
        # want is not the one ffmpeg would pick.
        if voice_stream == "speech":
            # A filtergraph label, not an input stream — `-map` needs the
            # brackets that a bare "0:a" must not have.
            audio_map = ["-map", "[speech]"]
        else:
            audio_map = ["-map", voice_stream if voice_track is not None else "0:a?"]

    if normalize_loudness:
        # The mix's last label, or the speech itself when there is no
        # music, through loudnorm. Measured on the first story-mode video:
        # -25 dB mean against -17 for the eight Instagram stories it was
        # compared with, i.e. it played at well under half their volume.
        if audio_map[1] == "[aout]":
            audio_chain += f";[aout]{LOUDNESS_FILTER}[anorm]"
        else:
            source = audio_map[1].strip("[]").rstrip("?")
            audio_chain += f";[{source}]{LOUDNESS_FILTER}[anorm]"
        audio_map = ["-map", "[anorm]"]

    args = [
        "-i", str(concatenated_video),
        *inputs,
        "-filter_complex", video_chain + (f";{bleep_chain.rstrip(';')}" if bleep_chain else "") + audio_chain,
        "-map", "[vout]",
        *audio_map,
        "-c:v", "libx264",
        # veryfast, matching the scene clips above rather than out-ranking
        # them. This pass burns captions over material that has already
        # been through a veryfast encode, so `medium` here was polishing
        # detail that was spent two steps earlier — it bought 0.28% SSIM
        # for 2.4x the encode time, measured at this same CRF.
        #
        # It is the single largest CPU stage in a render (ffmpeg_assembly
        # is 35.5% of wall clock across the twelve renders in the timings
        # files), and it scales with video length rather than scene count,
        # so a long video paid the most for the least.
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-r", str(target.fps),
        "-c:a", "aac",
        "-b:a", "192k",
        *_FASTSTART,
    ]
    if music_enabled or secondary_video is not None:
        # Both add an input that outlasts the video on purpose (music
        # loops, the bottom clip loops), so the output needs an end.
        args.append("-shortest")
    args.append(str(output_path))

    await _run_ffmpeg(args, ffmpeg_binary)
    return output_path


async def render_project(
    scenes: list[Scene],
    subtitle_style: SubtitleStyle,
    subtitle_output_path: Path,
    music: MusicConfig,
    output_dir: Path,
    final_output_path: Path,
    target: RenderTarget = _DEFAULT_TARGET,
    ffmpeg_binary: str = "ffmpeg",
    ffprobe_binary: str = "ffprobe",
    scene_gap_s: float = DEFAULT_SCENE_GAP_S,
    on_scene_rendered=None,
    language: str = "en",
    punch: bool = True,
    censor: bool = False,
    censor_extra: str = "",
    graphics_plan=None,
) -> Path:
    """Full assembly: render each scene clip, THEN build subtitles (using
    each clip's real, frame-quantized duration rather than the pre-render
    estimate — see render_scene_clip), then concat and finalize with
    subtitles and music. `on_scene_rendered(index, total)` is an optional
    async callback for progress reporting (see render_manager.py)."""
    # Three clips encoding at once: one at a time, a 45-shot story spent
    # two to three minutes here on a machine with cores to spare.
    clip_limit = asyncio.Semaphore(3)
    rendered = 0

    async def one_clip(i: int, scene: Scene) -> Path:
        nonlocal rendered
        # A breath more where the next line is someone else's: back to back,
        # two voices in a dialogue ran into each other.
        nxt = scenes[i + 1] if i + 1 < len(scenes) else None
        handover = bool(
            nxt is not None and scene.speaker and nxt.speaker and nxt.speaker != scene.speaker
        )
        async with clip_limit:
            clip_path = await render_scene_clip(
                scene, target, output_dir, ffmpeg_binary, ffprobe_binary,
                scene_gap_s + (0.25 if handover else 0.0), punch=punch,
                sound_effects=graphics_plan is not None and getattr(graphics_plan, "effects", True),
            )
        rendered += 1
        if on_scene_rendered:
            await on_scene_rendered(rendered, len(scenes))
        return clip_path

    clip_paths: list[Path] = list(
        await asyncio.gather(*(one_clip(i, scene) for i, scene in enumerate(scenes)))
    )

    extra_styles: list[str] | None = None
    extra_events: list[str] | None = None
    if graphics_plan is not None:
        from app.engines import graphics

        extra_styles, extra_events = graphics.ass_extras(
            scenes, graphics_plan, subtitle_style, language, (target.width, target.height)
        )
    subtitle_ass_path = build_ass_subtitles(
        scenes,
        subtitle_style,
        subtitle_output_path,
        extra_styles=extra_styles,
        extra_events=extra_events,
        play_res=(target.width, target.height),
        # Casing rules differ by language — see subtitle_engine._uppercase.
        language=language,
        censor=censor,
        censor_extra=censor_extra,
    )

    # The same words the captions were built from, so the bleep lands on
    # the syllable the mask covers rather than near it.
    bleeps = (
        profanity.spans(absolute_words(scenes), language, censor_extra) if censor else None
    )

    concatenated = await concat_scene_clips(clip_paths, output_dir, ffmpeg_binary)
    return await finalize_render(
        concatenated,
        subtitle_ass_path,
        music,
        final_output_path,
        target,
        ffmpeg_binary,
        bleeps=bleeps,
        normalize_loudness=True,
    )


async def extract_poster(
    video_path: Path,
    output_path: Path,
    at_s: float = 1.5,
    width: int = 360,
    ffmpeg_binary: str = "ffmpeg",
    ffprobe_binary: str = "ffprobe",
) -> Path | None:
    """Still frame for the library grid and the <video> poster attribute.

    Seeks a little way in rather than to frame zero: the first frame of a
    Ken Burns pan is often the least representative one, and a stock clip
    frequently opens on a fade. `at_s` is clamped so a clip shorter than
    the seek point still yields a frame instead of an empty file.

    Returns None rather than raising. A project with no thumbnail is a
    cosmetic problem; a render that reports failure because a thumbnail
    didn't encode is a real one.
    """
    try:
        duration_ms = await _probe_duration_ms(video_path, ffprobe_binary)
        seek = min(at_s, max(duration_ms / 1000 - 0.1, 0))
        await _run_ffmpeg(
            [
                "-ss", f"{seek:.3f}",
                "-i", str(video_path),
                "-frames:v", "1",
                "-vf", f"scale={width}:-2:flags=lanczos",
                "-q:v", "4",
                str(output_path),
            ],
            ffmpeg_binary,
        )
        return output_path
    except (RenderError, OSError) as exc:
        logger.warning("Could not extract a poster frame from %s: %s", video_path, exc)
        return None


async def probe_dimensions(path: Path, ffprobe_binary: str = "ffprobe") -> tuple[int, int]:
    """Pixel dimensions of a video's first video stream.

    Needed wherever something is drawn *onto* existing footage rather than
    produced at a size we chose — a subtitle canvas has to match the frame
    it is composited over, or the text lands off-screen.
    """
    cmd = [
        ffprobe_binary,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0:s=x",
        str(path),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RenderError(f"ffprobe failed ({' '.join(cmd)}):\n{stderr.decode(errors='ignore')}")
    width, _, height = stdout.decode().strip().partition("x")
    return int(width), int(height)


def scaled_size(source: tuple[int, int], target: tuple[int, int]) -> tuple[int, int]:
    """What `force_original_aspect_ratio=increase` will produce.

    Needed outside ffmpeg because the crop path is expressed as a fraction
    of the width and has to become pixels in the *scaled* frame, not the
    source one. Mirrors the filter rather than guessing at it: the factor
    is whichever of the two ratios is larger, so both edges reach the
    target and one overhangs.
    """
    factor = max(target[0] / source[0], target[1] / source[1])
    return round(source[0] * factor), round(source[1] * factor)


def _escape_filter_path(path: Path) -> str:
    """A path, safe inside a filtergraph argument.

    ffmpeg's parser treats `:` as an option separator and `\\` as an
    escape, so a Windows drive letter or a directory with a colon in it
    silently truncates the filename. Project directories are uuids today,
    which is exactly the kind of fact that stops being true quietly.
    """
    return str(path).replace("\\", "/").replace(":", "\\:")


async def extract_audio_window(
    source: Path,
    destination: Path,
    start_s: float,
    duration_s: float,
    ffmpeg_binary: str = "ffmpeg",
) -> Path:
    """Pull one stretch of a video's audio out as a file Whisper can read.

    What makes a processing window worth having. Whisper decodes the whole
    container otherwise — transcription is the dominant cost of an
    extraction and the only part that scales with the source, so reading
    ten minutes of a fifty-minute podcast is the difference the user asked
    for, not a rounding of it.

    Audio only, mono, 16 kHz: exactly what the model resamples to anyway,
    and a hundredth of the bytes of a video trim.

    `-ss` before `-i` so the decoder seeks instead of decoding and
    discarding everything up to the start, as `cut_clip` does. The seek is
    sample-accurate here because the stream is being re-encoded and
    `-accurate_seek` is ffmpeg's default for that — which matters, since
    every timestamp that comes back is offset by `start_s` and a sloppy
    seek would move every clip boundary by the same error.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    await _run_ffmpeg(
        [
            "-ss",
            f"{start_s:.3f}",
            "-i",
            str(source),
            "-t",
            f"{max(duration_s, 0):.3f}",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(destination),
        ],
        ffmpeg_binary,
    )
    return destination


async def cut_clip(
    source: Path,
    destination: Path,
    start_s: float,
    end_s: float,
    target: tuple[int, int] | None = None,
    ffmpeg_binary: str = "ffmpeg",
    *,
    source_size: tuple[int, int] | None = None,
    subject: list[reframe.Sample] | None = None,
    fill: bool = False,
) -> Path:
    """Copy one stretch of a video out into a file of its own.

    Re-encodes rather than stream-copying. A copy can only cut on a
    keyframe, so it silently moves the start of the clip to wherever the
    last one happened to be — up to several seconds early on a normal
    upload, which puts the end of the previous sentence at the front of
    every clip. The extraction path has already decided where the thought
    begins; landing somewhere else to save CPU would throw that away.

    `-ss` before `-i` so the decoder seeks rather than decoding and
    discarding everything up to the start, which on an hour-long source is
    the difference between seconds and minutes.

    Reframed here, when `target` says to, and nowhere else. The cut is
    handed on to the upload pipeline, and that pipeline deliberately does
    not touch the picture — someone captioning a video they shot gets
    their own framing back. An extraction is the opposite case: the whole
    point is a landscape recording becoming a vertical clip, and there is
    no second re-encode to do it in. This one is already re-encoding.

    Centre-crop unless `subject` says otherwise. A speaker who sits off to
    one side is cropped off-centre by the middle of the frame — measurably
    so: on a test pan the subject left the frame entirely for a third of
    it. `services.reframe` finds where they are, and the path it returns
    is driven into the crop here. Absent — no detector installed, or
    nothing found in the footage — this is exactly what it always was.

    `fill` frames a landscape source whole-ish instead: three quarters of
    its width sharp in the middle, the rest of the frame the same picture
    blurred and darkened — the beat edit's framing. For clips chosen from
    the picture (a match reel, an animation), where there is no speaker to
    follow and a centre crop cuts the action, or the character, in half.
    """
    # scale-to-fill then crop, the same pair `_prepare_video_clip` uses:
    # `increase` makes the short edge reach the target and lets the long
    # one overhang. The crop then takes the middle of what overhangs, or
    # follows the subject across it when there is one to follow.
    script_path: Path | None = None
    wider = bool(source_size and target and source_size[0] * target[1] > source_size[1] * target[0])
    if target and fill and wider:
        width, height = target
        sharp = int(width * 4 / 3) // 2 * 2
        chain = (
            "split[s1][s2];"
            f"[s1]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=20:2,eq=brightness=-0.12:saturation=0.8[bg];"
            f"[s2]scale={sharp}:-2,crop={width}:ih[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    elif target and subject and source_size:
        scaled = scaled_size(source_size, target)
        script = reframe.sendcmd_script(subject, scaled[0], target[0])
        # Beside the clip it belongs to, and removed once ffmpeg has read
        # it — sendcmd takes a file, not a string, and a cut that fails
        # should not leave a stray script behind to confuse the next one.
        script_path = destination.with_suffix(".crop.txt")
        script_path.parent.mkdir(parents=True, exist_ok=True)
        script_path.write_text(script, encoding="utf-8")
        chain = (
            f"scale={target[0]}:{target[1]}:force_original_aspect_ratio=increase,"
            f"sendcmd=f={_escape_filter_path(script_path)},"
            f"crop={target[0]}:{target[1]}:0:0"
        )
    elif target:
        chain = (
            f"scale={target[0]}:{target[1]}:force_original_aspect_ratio=increase,"
            f"crop={target[0]}:{target[1]}"
        )
    else:
        chain = ""

    reframe_args = ["-vf", chain] if chain else []
    await _run_ffmpeg(
        [
            "-ss",
            f"{start_s:.3f}",
            "-i",
            str(source),
            "-t",
            f"{max(end_s - start_s, 0):.3f}",
            *reframe_args,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(destination),
        ],
        ffmpeg_binary,
    )
    if script_path is not None:
        script_path.unlink(missing_ok=True)
    return destination
