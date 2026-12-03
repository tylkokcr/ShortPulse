"""Audio & subtitle-timing engine.

Two responsibilities:
  1. Synthesize voiceover audio per scene with `edge-tts` (free, no API key,
     good quality neural voices). Piper/XTTS are wired as alternate
     providers for fully-offline or voice-cloning use cases.
  2. Run `faster-whisper` over the synthesized audio to extract word-level
     timestamps, which the subtitle engine uses to build karaoke-style
     highlight animations.
"""

from __future__ import annotations

import difflib
import logging
import re
import subprocess
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from app.schemas.project import Scene, Segment, TTSProvider, VoiceConfig, Word

logger = logging.getLogger(__name__)

# faster-whisper loads a multi-hundred-MB model; keep a process-wide cache
# so every scene transcription doesn't reload it from disk.
_whisper_model_cache: dict[str, object] = {}
# Voiceovers are synthesised a few at once; transcription, which shares the
# cached model (and its first load) between their threads, goes one at a
# time.
_whisper_lock = threading.Lock()

_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"  # pictographs, transport, symbols, emoticons v2+
    "\U00002600-\U000027BF"  # misc symbols & dingbats
    "\U0001F1E6-\U0001F1FF"  # regional indicator symbols (flags)
    "\U0001F900-\U0001F9FF"  # supplemental symbols & pictographs
    "️"  # variation selector-16
    "‍"  # zero-width joiner (composite emoji)
    "]+",
    flags=re.UNICODE,
)


def clean_text_for_tts(text: str) -> str:
    """Strip emoji and stray formatting before handing text to the TTS
    engine.

    Some TTS voices (edge-tts included) speak an emoji's literal Unicode
    name ("smiling face with smiling eyes") instead of skipping it, and
    will read markdown/stage-direction characters aloud too. LLM-generated
    lines occasionally include these despite prompt instructions not to,
    so scrub them here rather than relying on the LLM alone.
    """
    cleaned = _EMOJI_PATTERN.sub("", text)
    # Parenthetical/bracketed asides the model sometimes slips into the
    # voiceover line itself, e.g. "(smiling)", "[pause]" — these are almost
    # never core sentence content, so drop them entirely.
    cleaned = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", cleaned)
    # Markdown emphasis/heading/strikethrough markers — unlike the asides
    # above, `*word*`/`_word_` usually wrap real words the model meant to
    # say, just typographically emphasized, so strip only the marker
    # characters rather than deleting the text they wrap.
    cleaned = re.sub(r"[#*_~`]+", "", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


async def synthesize_scene_audio(
    scene: Scene,
    voice: VoiceConfig,
    output_dir: Path,
    language: str = "en",
    context: tuple[str, str] | None = None,
) -> Path:
    """Generate the voiceover audio for a single scene and return its path.

    Extension follows the engine — Piper writes WAV, the others MP3 —
    since everything downstream (whisper, ffmpeg) reads either.
    """
    suffix = "wav" if voice.provider == TTSProvider.PIPER else "mp3"
    output_path = output_dir / f"scene_{scene.index:02d}.{suffix}"
    text = scene.audio.voiceover_line
    if voice.provider == TTSProvider.ELEVENLABS and scene.audio.tone:
        # The acting notes go in front of the line, as v3 reads them.
        tags = [t.strip() for t in scene.audio.tone.split(",") if t.strip()][:2]
        text = "".join(f"[{t}] " for t in tags) + text
    await synthesize_line(text, voice, output_path, language, context=context)
    return output_path


async def synthesize_line(
    text: str,
    voice: VoiceConfig,
    output_path: Path,
    language: str = "en",
    length_scale: float | None = None,
    context: tuple[str, str] | None = None,
) -> Path:
    """Speak one line to `output_path`.

    `context` is the lines either side, which ElevenLabs reads to pitch
    this one as part of a conversation rather than as a line on its own.

    Split out of `synthesize_scene_audio` so the voice-preview endpoint
    goes through the same provider dispatch a real render does — a preview
    produced by a different code path is a preview that can lie.

    `length_scale` stretches or compresses the delivery: below 1 is faster,
    above 1 is slower. Only Piper honours it, and only dubbing asks for it,
    where a translated sentence has to land inside the slot the original
    occupied. Left unset everywhere else, which is the voice's natural pace.
    """
    # ElevenLabs acts a line from tags at its front ("[whispers] ...").
    # The cleaning below drops anything bracketed — rightly, for asides the
    # model slips into a line — and it dropped these too: every acted line
    # of the first ElevenLabs episodes reached it without its direction.
    tags = ""
    if voice.provider == TTSProvider.ELEVENLABS:
        match = re.match(r"^((?:\[[a-z ]{2,20}\]\s*)+)", text)
        if match:
            tags, text = match.group(1).strip() + " ", text[match.end():]
    cleaned = tags + clean_text_for_tts(text)

    if voice.provider == TTSProvider.OPENAI:
        await _synthesize_openai(cleaned, voice, output_path)
    elif voice.provider == TTSProvider.MINIMAX:
        await _synthesize_minimax(cleaned, voice, output_path, language)
    elif voice.provider == TTSProvider.ELEVENLABS:
        await _synthesize_elevenlabs(cleaned, voice, output_path, language, context)
    elif voice.provider == TTSProvider.EDGE_TTS:
        await _synthesize_edge_tts(cleaned, voice, output_path)
    elif voice.provider == TTSProvider.PIPER:
        await _synthesize_piper(cleaned, voice, output_path, language, length_scale)
    elif voice.provider == TTSProvider.COQUI_XTTS:
        await _synthesize_xtts(cleaned, voice, output_path)
    else:
        raise ValueError(f"Unsupported TTS provider: {voice.provider}")

    return output_path


ELEVENLABS_VOICE_PREFIX = "elevenlabs:"
# The voices Replicate's elevenlabs/v3 offers, by name.
_ELEVENLABS_PRESETS = frozenset(
    "Rachel Drew Clyde Paul Aria Domi Dave Roger Fin Sarah James Jane Juniper Arabella Hope "
    "Bradford Reginald Gaming Austin Kuon Blondie Priyanka Alexandra Monika Mark Grimblewood".split()
)


async def _synthesize_elevenlabs(
    text: str,
    voice: VoiceConfig,
    output_path: Path,
    language: str,
    context: tuple[str, str] | None = None,
) -> None:
    """One line through ElevenLabs v3 on Replicate, as MP3, acted from the
    tags at its front, at ELEVENLABS_STABILITY."""
    from app.core.config import get_settings
    from app.engines.visual_engine import _replicate_output_url, _replicate_predict

    settings = get_settings()
    name = voice.voice_id.removeprefix(ELEVENLABS_VOICE_PREFIX) or "Hope"
    if settings.elevenlabs_api_key and name not in _ELEVENLABS_PRESETS:
        # An account voice (an id like "21m00Tcm4TlvDq8ikWAM", not one of
        # Replicate's preset names): straight to ElevenLabs.
        await _synthesize_elevenlabs_direct(
            text, name, output_path, language, settings, _eleven_speed(voice.rate)
        )
        return
    if not settings.replicate_api_token:
        raise RuntimeError("ElevenLabs narration needs REPLICATE_API_TOKEN")
    spoken = re.sub(r"\s*(?:…|\.{3})\s*", "… ", text).strip()
    speed = _eleven_speed(voice.rate)
    prediction = await _replicate_predict(
        {
            "version": settings.elevenlabs_tts_model,
            "input": {
                "prompt": spoken,
                "voice": name,
                "language_code": (language or "en").split("-")[0],
                "stability": ELEVENLABS_STABILITY,
                "speed": speed,
                # previous_text/next_text are in the schema, but v3 refuses
                # them ("not yet supported with the 'eleven_v3' model"):
                # an episode failed on it. `context` waits for that.
            },
        },
        settings,
    )
    import httpx

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(_replicate_output_url(prediction))
        response.raise_for_status()
        output_path.write_bytes(response.content)


# v3's "natural" setting (it takes 0, 0.5 or 1). "Creative" (0.0) was
# chosen when the first acted episodes had no feeling at 0.4 — but those
# lines had lost their tags to the text cleanup, which was the real cause.
# With the tags arriving, 0.0 stuttered: repeated syllables and broken-off
# words mid-line in the first puppet episode. 0.5 still acts the tags.
ELEVENLABS_STABILITY = 0.5


def _eleven_speed(rate: str | None) -> float:
    """A VoiceConfig rate ("+8%") as ElevenLabs' speed, within its 0.7-1.2."""
    match = re.fullmatch(r"([+-]\d+)%", rate or "")
    return min(1.2, max(0.7, 1 + int(match.group(1)) / 100)) if match else 1.0


async def _synthesize_elevenlabs_direct(
    text: str, voice_id: str, output_path: Path, language: str, settings, speed: float = 1.0
) -> None:
    """One line through the ElevenLabs API with an account voice, as MP3:
    v3, acted from the tags at the front of the line, at
    ELEVENLABS_STABILITY."""
    import asyncio

    import httpx

    spoken = re.sub(r"\s*(?:…|\.{3})\s*", "… ", text).strip()
    payload = {
        "text": spoken,
        "model_id": "eleven_v3",
        "language_code": (language or "en").split("-")[0],
        "voice_settings": {"stability": ELEVENLABS_STABILITY, "speed": speed},
    }
    async with httpx.AsyncClient(timeout=90) as client:
        for attempt in range(3):
            response = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                params={"output_format": "mp3_44100_128"},
                headers={"xi-api-key": settings.elevenlabs_api_key},
                json=payload,
            )
            if response.status_code in (429, 500, 502, 503) and attempt < 2:
                await asyncio.sleep(3 * (attempt + 1))
                continue
            if response.status_code >= 400:
                # Name the reason: quota, a voice the plan cannot use…
                raise RuntimeError(
                    f"ElevenLabs refused the line ({response.status_code}): "
                    f"{response.text[:300]}"
                )
            output_path.write_bytes(response.content)
            return


OPENAI_VOICE_PREFIX = "openai:"
MINIMAX_VOICE_PREFIX = "minimax:"

# ProjectConfig.language to MiniMax's `language_boost`, which makes any of
# its voices speak that language with the right accent rather than
# guessing it from the text.
_MINIMAX_LANGUAGE = {
    "en": "English", "tr": "Turkish", "es": "Spanish", "fr": "French", "de": "German",
    "pt": "Portuguese", "ja": "Japanese", "ar": "Arabic", "ru": "Russian",
    "it": "Italian", "pl": "Polish",
}


async def _synthesize_minimax(
    text: str, voice: VoiceConfig, output_path: Path, language: str
) -> None:
    """One line through MiniMax Speech on Replicate, as MP3. Goes through the
    same prediction call the image generation uses, so it shares its retry,
    rate-limit and deadline handling."""
    import httpx

    from app.core.config import get_settings
    from app.engines.visual_engine import _replicate_output_url, _replicate_predict

    settings = get_settings()
    if not settings.replicate_api_token:
        raise RuntimeError("MiniMax narration needs REPLICATE_API_TOKEN")
    name = voice.voice_id.removeprefix(MINIMAX_VOICE_PREFIX) or settings.minimax_tts_voice
    # An ellipsis is where the script wants a held breath; MiniMax takes
    # pauses as <#seconds#>.
    spoken = re.sub(r"\s*(?:…|\.{3})\s*", " <#0.5#> ", text).strip()
    # VoiceConfig.rate ("-5%") as MiniMax's speed multiplier.
    match = re.fullmatch(r"([+-]\d+)%", voice.rate or "")
    speed = min(1.2, max(0.8, 1 + int(match.group(1)) / 100)) if match else 1.0
    prediction = await _replicate_predict(
        {
            "version": settings.minimax_tts_model,
            "input": {
                "text": spoken,
                "voice_id": name,
                "language_boost": _MINIMAX_LANGUAGE.get(language.split("-")[0], "Automatic"),
                "emotion": "auto",
                "speed": speed,
            },
        },
        settings,
    )
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(_replicate_output_url(prediction))
        response.raise_for_status()
        output_path.write_bytes(response.content)


async def _synthesize_openai(text: str, voice: VoiceConfig, output_path: Path) -> None:
    """One line through OpenAI's speech endpoint, as MP3. The voice id is
    "openai:<name>"; the instructions carry the delivery."""
    import asyncio

    import httpx

    from app.core.config import get_settings

    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OpenAI narration needs OPENAI_API_KEY")
    name = voice.voice_id.removeprefix(OPENAI_VOICE_PREFIX) or settings.openai_tts_voice
    payload: dict[str, str] = {
        "model": settings.openai_tts_model,
        "voice": name,
        "input": text,
        "response_format": "mp3",
    }
    if voice.instructions:
        payload["instructions"] = voice.instructions
    async with httpx.AsyncClient(timeout=90) as client:
        # A rate limit or a 5xx is worth one more try; anything else is the
        # request itself and will fail the same way again.
        for attempt in range(3):
            response = await client.post(
                "https://api.openai.com/v1/audio/speech",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json=payload,
            )
            if response.status_code in (429, 500, 502, 503) and attempt < 2:
                await asyncio.sleep(2 * (attempt + 1))
                continue
            response.raise_for_status()
            output_path.write_bytes(response.content)
            return


async def _synthesize_edge_tts(text: str, voice: VoiceConfig, output_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(
        text=text,
        voice=voice.voice_id,
        rate=voice.rate,
        pitch=voice.pitch,
    )
    await communicate.save(str(output_path))


# Default Piper voice per language. Every entry is a real medium-quality
# voice in rhasspy/piper-voices (MIT), verified present in that repo's
# voices.json. Piper covers 10 of the 11 languages ShortPulse offers —
# Japanese has no Piper voice, which _resolve_piper_voice reports clearly
# rather than failing deep inside synthesis.
# Repo layout is "<lang>/<locale>/<speaker>/<quality>/<name>" — the leading
# language directory is easy to miss and yields a 404 without it.
PIPER_VOICE_BY_LANGUAGE: dict[str, str] = {
    "en": "en/en_US/ryan/medium/en_US-ryan-medium",
    "tr": "tr/tr_TR/dfki/medium/tr_TR-dfki-medium",
    "es": "es/es_ES/davefx/medium/es_ES-davefx-medium",
    "fr": "fr/fr_FR/tom/medium/fr_FR-tom-medium",
    "de": "de/de_DE/thorsten/medium/de_DE-thorsten-medium",
    "pt": "pt/pt_BR/faber/medium/pt_BR-faber-medium",
    "ar": "ar/ar_JO/kareem/medium/ar_JO-kareem-medium",
    "ru": "ru/ru_RU/dmitri/medium/ru_RU-dmitri-medium",
    "it": "it/it_IT/paola/medium/it_IT-paola-medium",
    "pl": "pl/pl_PL/darkman/medium/pl_PL-darkman-medium",
}

_PIPER_REPO = "rhasspy/piper-voices"

# Loading a voice costs a few hundred ms and every scene reuses the same
# one, so keep them for the process lifetime (same reasoning as the
# faster-whisper cache above).
_piper_voice_cache: dict[str, object] = {}


def _resolve_piper_voice(voice: VoiceConfig, language: str) -> str:
    """Piper voice key for this request.

    `voice.voice_id` wins if it already looks like a Piper voice (a path or
    a bare voice name); otherwise fall back to the language default. This
    lets the same VoiceConfig.voice_id field carry an edge-tts name like
    "tr-TR-AhmetNeural" without it being mistaken for a Piper voice.
    """
    candidate = (voice.voice_id or "").strip()
    if candidate and ("/" in candidate or candidate.endswith(".onnx")):
        return candidate

    key = PIPER_VOICE_BY_LANGUAGE.get(language)
    if key is None:
        raise ValueError(
            f"Piper has no voice for language {language!r}. "
            f"Supported: {sorted(PIPER_VOICE_BY_LANGUAGE)}. "
            "Pick another TTS provider for this language."
        )
    return key


def _load_piper_voice(voice_key: str):
    """Load (downloading and caching on first use) a Piper ONNX voice."""
    if voice_key in _piper_voice_cache:
        return _piper_voice_cache[voice_key]

    from huggingface_hub import hf_hub_download
    from piper import PiperVoice

    if voice_key.endswith(".onnx") and Path(voice_key).exists():
        model_path, config_path = voice_key, f"{voice_key}.json"
    else:
        # Repo paths are "<locale>/<speaker>/<quality>/<name>"; the model and
        # its config sit side by side under that prefix.
        base = voice_key[: -len(".onnx")] if voice_key.endswith(".onnx") else voice_key
        logger.info("Downloading Piper voice %s", base)
        model_path = hf_hub_download(_PIPER_REPO, f"{base}.onnx")
        config_path = hf_hub_download(_PIPER_REPO, f"{base}.onnx.json")

    _piper_voice_cache[voice_key] = PiperVoice.load(model_path, config_path=config_path)
    return _piper_voice_cache[voice_key]


async def _synthesize_piper(
    text: str,
    voice: VoiceConfig,
    output_path: Path,
    language: str = "en",
    length_scale: float | None = None,
) -> None:
    """Fully local synthesis with a Piper ONNX voice (MIT licensed).

    Unlike edge-tts this runs entirely on the machine — no network call, no
    third-party terms to comply with — which is what makes it viable as the
    default for a hosted service.

    `VoiceConfig.rate` is deliberately not consulted here: it is an edge-tts
    string ("+10%") and Piper expresses the same idea as a multiplier on
    phoneme length. `length_scale` is that multiplier, passed explicitly by
    the one caller that needs it rather than inferred from a field shaped
    for a different engine.
    """
    import asyncio
    import wave

    voice_key = _resolve_piper_voice(voice, language)

    def _run() -> None:
        piper_voice = _load_piper_voice(voice_key)
        syn_config = None
        if length_scale is not None:
            from piper import SynthesisConfig

            syn_config = SynthesisConfig(length_scale=length_scale)
        # Piper emits WAV; the rest of the pipeline is format-agnostic since
        # ffmpeg reads whatever the scene clip step is handed.
        with wave.open(str(output_path), "wb") as wav:
            piper_voice.synthesize_wav(text, wav, syn_config=syn_config)

    await asyncio.to_thread(_run)


async def _synthesize_xtts(text: str, voice: VoiceConfig, output_path: Path) -> None:
    """Voice-cloning fallback using Coqui XTTS-v2. `voice.voice_id` is a
    path to a reference speaker .wav clip."""
    from TTS.api import TTS  # heavy import, deferred to keep API startup fast

    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
    tts.tts_to_file(
        text=text,
        speaker_wav=voice.voice_id,
        language="en",
        file_path=str(output_path),
    )


def _get_whisper_model(model_size: str, device: str, compute_type: str):
    cache_key = f"{model_size}:{device}:{compute_type}"
    if cache_key not in _whisper_model_cache:
        from faster_whisper import WhisperModel

        logger.info("Loading faster-whisper model %s on %s", model_size, device)
        _whisper_model_cache[cache_key] = WhisperModel(
            model_size, device=device, compute_type=compute_type
        )
    return _whisper_model_cache[cache_key]


def _report(on_progress: Callable[[float], None] | None, at_s: float, total_s: float) -> None:
    """How far through the audio Whisper is, 0 to 1. Its segments arrive
    in order as a generator, so the end of the latest one is exactly how
    much has been read — the one honest progress figure a long
    transcription has, and on an hour of audio it is most of the wait."""
    if on_progress is not None and total_s:
        on_progress(min(max(at_s / total_s, 0.0), 1.0))


def transcribe_segments(
    audio_path: Path,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    language: str | None = None,
    on_language: Callable[[str], None] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> list[Segment]:
    """Transcribe into sentences, each carrying its own words.

    `transcribe_word_timestamps` below flattens Whisper's segments away,
    which is right for captions — they are chunked by word count, not by
    sentence. Dubbing cannot use that: it translates a sentence at a time
    and has to put the replacement back in the slot the original occupied.
    So this keeps what the other one discards. Same model, same cache, one
    pass either way.

    Segments with no words are dropped rather than kept as empty slots:
    Whisper emits them for music and silence, and there is nothing to
    translate or re-speak in one.
    """
    model = _get_whisper_model(model_size, device, compute_type)
    segments, info = model.transcribe(str(audio_path), word_timestamps=True, language=language)
    # What Whisper decided it was hearing — the language asked for when
    # one was given, its own detection when not. Reported rather than
    # returned so neither function's shape changes for its other callers.
    if on_language is not None:
        on_language(info.language)

    out: list[Segment] = []
    for segment in segments:
        _report(on_progress, segment.end, info.duration)
        words = [
            Word(
                text=word.word.strip(),
                start_ms=round(word.start * 1000),
                end_ms=round(word.end * 1000),
                confidence=getattr(word, "probability", None),
            )
            for word in segment.words or []
        ]
        words = join_split_numbers(words)
        if not words:
            continue
        out.append(
            Segment(
                text=segment.text.strip(),
                # Whisper's own segment bounds can sit a little outside the
                # first and last word; the words are what the caption track
                # is drawn from, so take the tighter pair and keep the two
                # consistent.
                start_ms=min(round(segment.start * 1000), words[0].start_ms),
                end_ms=max(round(segment.end * 1000), words[-1].end_ms),
                words=words,
            )
        )
    return out


# ---------------------------------------------------------------------------
# Hosted transcription (OpenAI Whisper API)
# ---------------------------------------------------------------------------

_OPENAI_TRANSCRIBE_URL = "https://api.openai.com/v1/audio/transcriptions"
# The API takes files of at most 25MB. Twenty minutes of 32kbps mono MP3 is
# under 5MB, so a chunk never comes near it, and a failed chunk costs a
# twentieth of an hour to retry rather than the whole file.
_CHUNK_S = 1200

# verbose_json names the language in English ("turkish"); the rest of the
# app speaks ISO 639-1.
_LANGUAGE_NAMES = {
    "english": "en", "turkish": "tr", "spanish": "es", "french": "fr", "german": "de",
    "portuguese": "pt", "arabic": "ar", "russian": "ru", "italian": "it", "japanese": "ja",
    "chinese": "zh", "polish": "pl", "dutch": "nl", "korean": "ko", "hindi": "hi",
    "ukrainian": "uk", "swedish": "sv", "greek": "el", "romanian": "ro", "czech": "cs",
    "indonesian": "id", "persian": "fa", "hebrew": "he", "azerbaijani": "az",
}


def _bare(token: str) -> str:
    return re.sub(r"[^\w]", "", token.lower())


# A decimal or thousands part Whisper heard as its own word: ".2", ",000".
_NUMBER_TAIL = re.compile(r"^[.,]\d")


def join_split_numbers(words: list[Word]) -> list[Word]:
    """Put numbers Whisper split back together.

    It hears "3.2" as "3" and ".2", "10,000" as "10" and ",000", and the
    caption then read "3 .2" with a space no one wrote. A piece that starts
    with a separator and a digit, after a word ending in a digit, belongs to
    it; so does a bare "%".
    """
    out: list[Word] = []
    for word in words:
        prev = out[-1] if out else None
        if prev is not None and prev.text[-1:].isdigit() and (
            _NUMBER_TAIL.match(word.text) or word.text == "%"
        ):
            confidences = [c for c in (prev.confidence, word.confidence) if c is not None]
            out[-1] = prev.model_copy(
                update={
                    "text": prev.text + word.text,
                    "end_ms": max(prev.end_ms, word.end_ms),
                    "confidence": min(confidences) if confidences else None,
                }
            )
        else:
            out.append(word)
    return out


def _fold(text: str) -> str:
    """Letters and digits only, lower-cased: what alignment compares."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def align_to_script(words: list[Word], script: str) -> list[Word]:
    """The script's own words, at the times Whisper heard them.

    A generated voiceover reads a script we wrote, but its captions came
    from Whisper listening back to it — so they said "as sick" where the
    script said "acidic", "cumulonibus", "3 .2". The text is known; only
    the timing has to come from listening. Both are folded to letters and
    digits and matched character by character, so a word Whisper split,
    merged or misheard still finds its place; each script word spans the
    times of the characters it matched, and a word with no match at all
    (a number Piper read out as words) is placed between its neighbours.
    """
    tokens = script.split()
    if not tokens or not words:
        return words

    heard_chars: list[str] = []
    heard_times: list[tuple[int, int]] = []
    for word in words:
        folded = _fold(word.text)
        span = max(1, word.end_ms - word.start_ms)
        for i, ch in enumerate(folded):
            heard_chars.append(ch)
            heard_times.append(
                (
                    word.start_ms + span * i // len(folded),
                    word.start_ms + span * (i + 1) // len(folded),
                )
            )

    script_chars: list[str] = []
    owner: list[int] = []
    for t, token in enumerate(tokens):
        for ch in _fold(token):
            script_chars.append(ch)
            owner.append(t)

    spans: list[list[int] | None] = [None] * len(tokens)
    matcher = difflib.SequenceMatcher(None, script_chars, heard_chars, autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            t = owner[block.a + k]
            start, end = heard_times[block.b + k]
            have = spans[t]
            spans[t] = [start, end] if have is None else [min(have[0], start), max(have[1], end)]

    first, last = words[0].start_ms, words[-1].end_ms
    out: list[Word] = []
    t = 0
    while t < len(tokens):
        found = spans[t]
        if found is not None:
            start, end = found
            out.append(Word(text=tokens[t], start_ms=start, end_ms=max(end, start + 40)))
            t += 1
            continue
        # A run of unmatched words: share the gap between the neighbours.
        run_end = t
        while run_end < len(tokens) and spans[run_end] is None:
            run_end += 1
        gap_start = out[-1].end_ms if out else first
        nxt = spans[run_end] if run_end < len(tokens) else None
        gap_end = nxt[0] if nxt is not None else last
        if gap_end - gap_start < 40 * (run_end - t):
            gap_end = gap_start + 40 * (run_end - t)
        weights = [max(1, len(_fold(tok))) for tok in tokens[t:run_end]]
        total = sum(weights)
        at = gap_start
        for k, weight in zip(range(t, run_end), weights, strict=True):
            length = (gap_end - gap_start) * weight // total
            out.append(Word(text=tokens[k], start_ms=at, end_ms=at + max(40, length)))
            at += length
        t = run_end

    # Matched characters can arrive out of order across a split word; keep
    # the track monotonic so no caption starts before the one before it.
    for i in range(1, len(out)):
        if out[i].start_ms < out[i - 1].start_ms:
            out[i] = out[i].model_copy(update={"start_ms": out[i - 1].start_ms})
        if out[i].end_ms <= out[i].start_ms:
            out[i] = out[i].model_copy(update={"end_ms": out[i].start_ms + 40})
    return out


def _punctuate(words: list[Word], sentence: str) -> list[Word]:
    """The API's words come without punctuation and the sentence with it;
    captions drawn from the words alone had no full stops and capitals in
    the middle of lines. Each word takes the sentence's spelling of itself,
    matched in order, so "geldin" becomes "geldin." where the sentence ends.
    A word the sentence does not have is left as it came."""
    tokens = sentence.split()
    out: list[Word] = []
    at = 0
    for word in words:
        target = _bare(word.text)
        found = None
        for k in range(at, min(at + 4, len(tokens))):
            if _bare(tokens[k]) == target:
                found = k
                break
        if found is None:
            out.append(word)
            continue
        out.append(word.model_copy(update={"text": tokens[found]}))
        at = found + 1
    return out


def _segments_from_verbose(data: dict, offset_s: float) -> list[Segment]:
    """The API's segments and words, put back together: it returns them as
    two separate lists, each word timed but not assigned to a sentence."""
    words = [
        Word(
            text=str(w.get("word", "")).strip(),
            start_ms=round((float(w["start"]) + offset_s) * 1000),
            end_ms=round((float(w["end"]) + offset_s) * 1000),
        )
        for w in data.get("words") or []
        if str(w.get("word", "")).strip()
    ]
    out: list[Segment] = []
    index = 0
    for seg in data.get("segments") or []:
        start_ms = round((float(seg["start"]) + offset_s) * 1000)
        end_ms = round((float(seg["end"]) + offset_s) * 1000)
        inside: list[Word] = []
        while index < len(words) and words[index].start_ms < end_ms:
            if words[index].start_ms >= start_ms - 300:
                inside.append(words[index])
            index += 1
        if not inside:
            continue
        inside = _punctuate(join_split_numbers(inside), str(seg.get("text", "")))
        out.append(
            Segment(
                text=str(seg.get("text", "")).strip(),
                start_ms=min(start_ms, inside[0].start_ms),
                end_ms=max(end_ms, inside[-1].end_ms),
                words=inside,
            )
        )
    return out


def transcribe_segments_openai(
    audio_path: Path,
    api_key: str,
    ffmpeg_binary: str = "ffmpeg",
    language: str | None = None,
    on_language: Callable[[str], None] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> list[Segment]:
    """`transcribe_segments`, done by the OpenAI Whisper API. Blocking; run
    it in a thread. Raises on any failure, so the caller can fall back to
    the local model rather than fail the render."""
    import httpx

    with tempfile.TemporaryDirectory() as work:
        pattern = Path(work) / "part_%03d.mp3"
        subprocess.run(
            [ffmpeg_binary, "-nostdin", "-v", "error", "-y", "-i", str(audio_path), "-vn",
             "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "32k",
             "-f", "segment", "-segment_time", str(_CHUNK_S), "-reset_timestamps", "1",
             str(pattern)],
            check=True, capture_output=True,
        )
        parts = sorted(Path(work).glob("part_*.mp3"))
        if not parts:
            raise RuntimeError("No audio to transcribe")
        out: list[Segment] = []
        offset = 0.0
        heard: str | None = None
        with httpx.Client(timeout=httpx.Timeout(600.0, connect=20.0)) as client:
            for n, part in enumerate(parts):
                fields: dict[str, str | list[str]] = {
                    "model": "whisper-1",
                    "response_format": "verbose_json",
                    "timestamp_granularities[]": ["segment", "word"],
                }
                if language:
                    fields["language"] = language
                response = client.post(
                    _OPENAI_TRANSCRIBE_URL,
                    headers={"Authorization": f"Bearer {api_key}"},
                    data=fields,
                    files={"file": (part.name, part.read_bytes(), "audio/mpeg")},
                )
                response.raise_for_status()
                data = response.json()
                if heard is None and data.get("language"):
                    heard = _LANGUAGE_NAMES.get(str(data["language"]).lower(), str(data["language"])[:2])
                out.extend(_segments_from_verbose(data, offset))
                offset += float(data.get("duration") or _CHUNK_S)
                if on_progress is not None:
                    on_progress((n + 1) / len(parts))
    if on_language is not None:
        on_language(language or heard or "en")
    return out


def shift_segments(segments: list[Segment], offset_s: float) -> list[Segment]:
    """Move a transcript of a trimmed window back onto the original clock.

    A window transcription is timed from the window's own start, and
    everything downstream seeks into the **original** file — `cut_clip`
    takes `moment.start_s` and hands it straight to ffmpeg. Left
    unshifted, a moment found at 0:30 of a window that began at 20:00
    would cut the wrong half-minute of the video, silently, and only for
    the users who moved the slider.

    So the rule is: timings are absolute against the source from here on,
    and this is the one place that is true by construction. A zero offset
    returns the list untouched, which is the whole-source case.
    """
    if not offset_s:
        return segments

    offset_ms = round(offset_s * 1000)
    return [
        segment.model_copy(
            update={
                "start_ms": segment.start_ms + offset_ms,
                "end_ms": segment.end_ms + offset_ms,
                "words": [
                    word.model_copy(
                        update={
                            "start_ms": word.start_ms + offset_ms,
                            "end_ms": word.end_ms + offset_ms,
                        }
                    )
                    for word in segment.words
                ],
            }
        )
        for segment in segments
    ]


def transcribe_word_timestamps(
    audio_path: Path,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    language: str | None = None,
    on_language: Callable[[str], None] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> list[Word]:
    """Run faster-whisper on a rendered voiceover clip and return
    word-level timing. Runs synchronously (CPU/GPU-bound); call via
    asyncio.to_thread from async code paths.

    `language` is an ISO 639-1 code (matches ProjectConfig.language, e.g.
    "tr", "es") — passing it skips Whisper's own language-detection pass
    and avoids the rare case where a short clip gets misdetected.
    """
    model = _get_whisper_model(model_size, device, compute_type)
    segments, info = model.transcribe(str(audio_path), word_timestamps=True, language=language)
    # What Whisper decided it was hearing — the language asked for when
    # one was given, its own detection when not. Reported rather than
    # returned so neither function's shape changes for its other callers.
    if on_language is not None:
        on_language(info.language)

    words: list[Word] = []
    for segment in segments:
        _report(on_progress, segment.end, info.duration)
        for word in segment.words or []:
            words.append(
                Word(
                    text=word.word.strip(),
                    start_ms=round(word.start * 1000),
                    end_ms=round(word.end * 1000),
                    confidence=getattr(word, "probability", None),
                )
            )
    return words


async def process_scene_audio(
    scene: Scene,
    voice: VoiceConfig,
    output_dir: Path,
    whisper_model_size: str = "small",
    whisper_device: str = "cpu",
    whisper_compute_type: str = "int8",
    language: str | None = None,
    context: tuple[str, str] | None = None,
) -> Scene:
    """Full audio pipeline for one scene: synthesize -> transcribe -> attach
    timing data. Returns the scene with `audio.audio_path` and
    `audio.words` populated in place.
    """
    import asyncio

    audio_path = await synthesize_scene_audio(scene, voice, output_dir, language or "en", context)
    def transcribe_serially() -> list[Word]:
        with _whisper_lock:
            return transcribe_word_timestamps(
                audio_path, whisper_model_size, whisper_device, whisper_compute_type, language
            )

    words = await asyncio.to_thread(transcribe_serially)

    # The captions say what the script says; Whisper only says when.
    words = align_to_script(words, scene.audio.voiceover_line)
    scene.audio.audio_path = str(audio_path)
    scene.audio.words = words
    # Note this is the end of the last transcribed *word*, not the length of
    # the audio file — Whisper puts that boundary at the final vowel, so it
    # runs short by 80-250ms. Good enough for a rough estimate, wrong as a
    # clip length: cutting a scene here clips the trailing consonant. The
    # renderer probes the file instead (render_engine._scene_duration_s) and
    # overwrites this with the real encoded duration once the clip exists.
    scene.audio.duration_ms = words[-1].end_ms if words else int(scene.duration_s * 1000)
    return scene
