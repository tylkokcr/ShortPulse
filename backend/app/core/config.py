"""Application-wide settings, loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = BACKEND_ROOT / "app" / "storage" / "projects"
# "Airport Lounge" by Kevin MacLeod (incompetech.com), CC BY 3.0 — see
# app/assets/music/ATTRIBUTION.md.
DEFAULT_MUSIC_TRACK = BACKEND_ROOT / "app" / "assets" / "music" / "Airport Lounge.mp3"
# Shipped with the app rather than relied upon from the OS. `Montserrat` is
# the caption font every project defaults to, and it is not installed on a
# typical machine — libass silently substitutes whatever fontconfig offers,
# so the same project rendered on a laptop and in a container came out in
# different typefaces. Passing this to the `ass` filter makes the output
# depend on the repository instead of the host. OFL 1.1; see OFL.txt.
FONTS_DIR = BACKEND_ROOT / "app" / "assets" / "fonts"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM
    #
    # These are the *only* values the script engine ever runs with. Whatever
    # a request carries in `config.llm` is discarded at the HTTP boundary
    # and replaced with this — see projects.create_project. A client-chosen
    # `base_url` is a server-side fetch to an address the client picked.
    llm_provider: str = "ollama"
    llm_model: str = "llama3"
    ollama_base_url: str = "http://localhost:11434"
    # Required when llm_provider is "openai". A hosted deployment usually
    # wants this: an 8B model needs ~6GB of RAM and, on a modest VPS CPU,
    # takes longer to write the script than the rest of the render takes to
    # produce the video.
    openai_api_key: str | None = None
    # The model that writes scripts whose worth is their facts — the
    # "what if?" format — when the provider is OpenAI. gpt-4.1-mini, asked
    # for a number per scene, supplied them whether or not it knew one;
    # a script is a few hundred words, so the larger model costs well
    # under a cent more a video. Empty: llm_model for everything.
    fact_llm_model: str = "auto"
    # "auto": the first of these the account can use (asked of OpenAI once
    # an hour), falling back to llm_model. A name instead pins one. Middle
    # tiers first — a "what if?" script is three calls, and the flagship
    # tier would cost more than the visuals.
    fact_llm_candidates: list[str] = [
        "gpt-5.6-terra", "gpt-5.4", "gpt-5.6-luna", "gpt-5.2", "gpt-5.1", "gpt-5", "gpt-4.1",
    ]
    # Narration through OpenAI's speech model when there is a key. False
    # keeps every generated video on Piper.
    openai_tts: bool = True
    openai_tts_model: str = "gpt-4o-mini-tts"
    # The voice a generated video gets when nobody picked one.
    openai_tts_voice: str = "ash"
    # Narration through MiniMax Speech on Replicate, preferred over OpenAI
    # when both are configured. About $0.0001 a character, ~$0.08 a minute.
    minimax_tts: bool = True
    minimax_tts_model: str = (
        "minimax/speech-2.6-hd:f8d19a70bcf8809cdaa7abfe82e4d73840a21dc0697717f1462a8a31b1c1da13"
    )
    minimax_tts_voice: str = "English_CaptivatingStoryteller"
    # ElevenLabs v3 on Replicate, for a story's cast: the one model tried
    # that acts a line — "[scared]" moved a man's voice from 85 to 188 Hz
    # where MiniMax's emotions left it within 84-125.
    elevenlabs_tts_model: str = "elevenlabs/v3"
    # The ElevenLabs account's own key: native voices from the Voice Library
    # for a story's cast (services/elevenlabs_voices). Without it a story
    # is voiced by OpenAI, and the Replicate path above remains for the
    # preset voices.
    elevenlabs_api_key: str | None = None
    # A language's own MiniMax voice, where one was chosen by ear.
    minimax_voice_by_language: dict[str, str] = {
        "tr": "Turkish_Trustworthyman",
        "de": "German_FriendlyMan",
    }
    # The YouTube Data API key the trends section reads most-popular charts
    # with (services/trends.py). Without one there is no trends section.
    youtube_api_key: str | None = None
    # Regions collected even when nobody has asked for them lately, so the
    # first visitor of the day does not wait for a collection.
    trends_default_regions: list[str] = ["TR", "US", "DE", "PL"]
    # Who transcribes an upload: "local" (faster-whisper on this machine),
    # "openai" (the Whisper API), or "auto" — the API when a key is set and
    # there is enough audio for it to matter, this machine otherwise.
    # Local Whisper on a 4-core VPS read a 46-minute podcast in about half
    # an hour, at 330% CPU, with the render queue stopped behind it; the API
    # reads it in a minute or two for about $0.28.
    transcription_provider: str = "auto"
    # Under this much audio "auto" stays local: a caption job of a minute
    # takes seconds here and costs nothing.
    hosted_transcription_min_s: float = 180.0

    # TTS / ASR
    whisper_model_size: str = "small"
    # A bigger model for uploads short enough to afford it. small mishears
    # product words — "lama yünü" came back "Lama Yunu", "ithal kumaş"
    # "İtal Kumaş" — and every caption and translation inherits that;
    # medium got the same clip right at about 2.5x the time. Uploads are
    # where the words were not written by us, and the short ones are most
    # of them, so they get the accurate model and a long extraction (up to
    # an hour of podcast, read to pick moments) keeps the fast one. Empty
    # turns it off.
    whisper_short_model_size: str = "medium"
    whisper_short_max_s: float = 180.0
    whisper_device: str = "cpu"  # "cuda" if a GPU is available
    whisper_compute_type: str = "int8"

    # Visual generation
    pexels_api_key: str | None = None
    pixabay_api_key: str | None = None
    # fast_hybrid image model. Defaults to a photorealistic SDXL fine-tune,
    # which needs full guidance and ~25 steps — measurably slower per scene
    # (~59s vs ~5s on Apple Silicon) but reads as an actual photograph
    # rather than a glossy render.
    #
    # For the fast alternative, set in .env:
    #   SDXL_MODEL_ID=stabilityai/sdxl-turbo
    #   SDXL_MODEL_VARIANT=
    #   SDXL_NUM_INFERENCE_STEPS=4
    #   SDXL_GUIDANCE_SCALE=0.0
    # Note that turbo's guidance_scale=0.0 makes diffusers disable
    # classifier-free guidance, so negative prompts have no effect there.
    sdxl_model_id: str = "SG161222/RealVisXL_V4.0"
    sdxl_model_variant: str | None = "fp16"  # halves download + resident size
    sdxl_num_inference_steps: int = 25
    sdxl_guidance_scale: float = 7.0
    ltx_video_model_id: str = "Lightricks/LTX-Video"
    diffusion_device: str = "cpu"

    # Which implementation runs fast_hybrid:
    #   "local"     — diffusers on this machine, needs torch + diffusers.
    #   "replicate" — the same checkpoint on Replicate's hosted inference.
    #
    # A preference rather than a requirement: visual_engine.image_backend
    # falls through to whichever backend this install can actually run, so
    # the container (a token, no torch) and a GPU box (torch, no token)
    # both need nothing set here. Only a machine with both has a choice to
    # express, and this is where it says so.
    #
    # Like the LLM block above, the token is read from here and never from
    # a request. There is deliberately no field for it on ProjectConfig:
    # the `llm` block had to be *discarded* at the HTTP boundary once a
    # client-chosen base_url turned out to be a server-side fetch, and a
    # field that does not exist cannot be forgotten about later.
    visual_provider: str = "local"
    replicate_api_token: str | None = None
    # FLUX.1 [dev], over RealVisXL (an SDXL fine-tune) since 2026-11-04:
    # it draws what the prompt says — a night sky without a Moon, the
    # number of people asked for — where SDXL filled a scene with whatever
    # usually belongs in it. About $0.025 an image against ~$0.004.
    #
    # An official model, so a bare owner/name: Replicate keeps those
    # stable and does not take version hashes for them. A community model
    # still has to be pinned "owner/name:hash" — its owner can revise what
    # the name points at, and a revised input schema is a 422 on every
    # scene. Which input schema to send is decided by the name (see
    # visual_engine.is_flux).
    replicate_image_model: str = "black-forest-labs/flux-dev"
    # Asked when the model above fails a scene, before giving up on a
    # generated picture: a scene that falls through to stock footage is a
    # live-action clip in the middle of a drawn video. FLUX's first image
    # on a freshly started instance took 50-110s, and one of them in the
    # first real render did not come back at all. Empty to go straight to
    # stock. RealVisXL_V4.0, the model before FLUX — also the one to set
    # above to go back.
    replicate_fallback_image_model: str = (
        "adirik/realvisxl-v4.0:"
        "85a58cc71587cc27539b7c83eb1ce4aea02feedfb9a9fae0598cebc110a3d695"
    )
    # Draws a series' character into a scene from their character sheet, so
    # the same face, hair and clothes come back in every scene and every
    # episode (FLUX.1 Kontext [dev], ~$0.025 an image, like FLUX itself).
    replicate_reference_model: str = "black-forest-labs/flux-kontext-dev"
    # Wall clock for one image, covering the retries, the queue and the
    # generation. A prediction still running when this expires is
    # cancelled: it bills for the seconds it burns whether or not anyone
    # is waiting for the result.
    #
    # Measured rather than guessed: an image bills ~3.5s of predict time,
    # but the first request after the model has gone cold took 88s of wall
    # clock to come back, and a rate-limited one adds Retry-After: 10 on
    # top of that. 120 left no room for both at once.
    replicate_timeout_s: float = 180.0
    # ai_video over the API: each scene's still is animated by this
    # image-to-video model. Hailuo 2.3 Fast since 2026-11-05: six seconds at
    # 768p, about $0.19 a scene, and on the same outbreak still the only
    # one of four that acted the line out at a sensible speed (Kling 2.5
    # Turbo Pro as good, 2.5x slower; Seedance moved the camera and
    # nothing else; Wan 2.2, the model before, drew the woman as a child at
    # 480p). The Wan id below is the cheap fallback, ~$0.05 a scene:
    # wan-video/wan-2.2-i2v-fast:4eaf2b01d3bf70d8a2e00b219efeb7cb415855ad18b7dacdc4cae664a73a6eea
    replicate_video_model: str = "minimax/hailuo-2.3-fast"
    # A story's shots: short, mostly people talking — see visual_engine.
    replicate_story_video_model: str = "bytedance/seedance-1-lite"
    # A story's pictures, drawn from the place and the people in them at
    # once: of four models given a kitchen and two cast sheets, Seedream
    # 4.5 kept the room and both faces and still chose its own angles
    # (Nano Banana drew every shot from the same wide angle). ~$0.04.
    replicate_story_image_model: str = "bytedance/seedream-4.5"
    # A planned story's animated mode (engines/animation): several shots
    # at once from the cast's sheets and the places' plates, as one take
    # with its own cuts. 720p: 480p was soft on a phone.
    replicate_story_animation_model: str = "bytedance/seedance-2.0-fast"
    story_animation_resolution: str = "720p"
    # Looks at each story shot beside the sheets of the people meant to be
    # in it, and has it redrawn when they are not those people: Seedream
    # alone still drew the husband as an old man in a hat or a bald baby in
    # some shots. Seven of seven right on a test of good and wrong frames.
    replicate_shot_checker_model: str = "google/gemini-2.5-flash"
    story_shot_draws: int = 3
    # A clip is 80s of predict time when warm, and a whole episode's
    # scenes are asked for at once.
    replicate_video_timeout_s: float = 480.0

    # Rendering
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    # Silence appended after each scene's voiceover. Scene clips are
    # concatenated back to back, so without a pause here one sentence ends
    # and the next begins in the same instant — it sounds like the narrator
    # is talking over themselves. 0.35s is a natural sentence break; raise
    # it for a slower read, set 0 to butt the lines together.
    scene_gap_s: float = 0.35
    default_fps: int = 30
    default_resolution: tuple[int, int] = (1080, 1920)

    # Persistence
    # Postgres connection string (Supabase gives you one under
    # Settings -> Database). Leave empty to keep projects in memory, which
    # is fine for a single-user local install but loses everything on
    # restart — including any render that was in flight.
    database_url: str | None = None

    # Auth (hosted deployment only)
    # Supabase project URL, e.g. https://abcdefgh.supabase.co. Setting it
    # turns on token verification; leaving it empty means anonymous access,
    # which is the self-hosted install. No secret is needed either way —
    # tokens are checked against the project's public JWKS.
    supabase_url: str | None = None
    # Reject unauthenticated requests outright. Must be true on any public
    # deployment: without it an anonymous caller looks like a self-hoster
    # and renders for free.
    require_auth: bool = False
    # Credits handed to a user the first time they authenticate.
    #
    # This was 15 when the giveaway was our own idle compute and the only
    # cost of a farmed address was electricity. Serving fast_hybrid from
    # Replicate turned it into cash: a signup is now up to ~30 generated
    # images, and a thousand throwaway accounts is a real invoice against
    # zero revenue. 5 still buys a full short render to judge the output
    # by, which is what the grant is for, while cutting the cost of an
    # abused signup by two thirds. Set a spend limit on the Replicate key
    # as well — this bounds one account, not the total.
    #
    # 50 since 2026-10-07, with every price doubled. What made a big grant
    # dangerous no longer holds: the grant cannot buy a Replicate render
    # (FREE_TIER_MODES — one generated video is on the house, the rest of
    # the paid modes need a purchase), so a farmed account is stock
    # searches and our own CPU, not an invoice.
    signup_credit_grant: int = 50
    # Signs the short-lived tokens in video URLs. A <video> tag can't send
    # an Authorization header, so playback of an owned project needs the
    # credential in the URL — same shape as an S3 presigned link. Leave
    # unset and one is generated per process: fine for a single local
    # instance, but links then break on restart and across replicas.
    media_url_secret: str | None = None
    # Who may read the site's numbers (GET /api/admin/stats): sign-in
    # emails, comma-separated. Unset, nobody can.
    admin_emails: str = ""
    media_url_ttl_s: int = 900

    # Payments (hosted deployment only)
    # Without a secret key there is no checkout: the endpoints report
    # themselves unavailable rather than half-working, and a self-hosted
    # install never sees them.
    stripe_secret_key: str | None = None
    # Verifies that a webhook really came from Stripe. Mandatory whenever
    # the webhook route is reachable — the handler grants credits, so an
    # unverified one is a free-credits endpoint for anyone who finds it.
    stripe_webhook_secret: str | None = None
    # What the packs are priced in. Changing it does not convert anything:
    # the numbers in credits.CREDIT_PACKS are reinterpreted in the new
    # currency, so 900 becomes €9.00 rather than the euro equivalent of $9.
    stripe_currency: str = "usd"
    # Let Stripe work out and collect VAT.
    #
    # Off by default because it fails the checkout outright unless Stripe
    # Tax is activated and an origin address is set in the dashboard —
    # better a deliberate switch than a payment page that 500s.
    #
    # Selling digital services to EU consumers means VAT at the *buyer's*
    # local rate, which is not something to work out by hand. Prices are
    # sent tax-inclusive, because EU consumer law wants the displayed price
    # to be the final one: a €9 pack stays €9 and the VAT comes out of it,
    # varying the net by country (19% in Germany, 27% in Hungary).
    stripe_automatic_tax: bool = False

    # Where Stripe returns the customer. Must be a URL of *this* app.
    checkout_success_url: str = "http://localhost:3000/library?purchase=ok"
    checkout_cancel_url: str = "http://localhost:3000/#pricing"

    # Social publishing (hosted deployment only)
    #
    # Where this deployment is reachable from the public internet, with no
    # trailing slash. Two things need it and neither can be derived from a
    # request:
    #
    #   * the OAuth redirect_uri sent to each platform, which has to match
    #     what is registered in their developer console exactly
    #   * the video URL Instagram and TikTok are handed, because both fetch
    #     the file themselves rather than accepting an upload
    #
    # That second one is why this cannot default to something harmless.
    # A localhost URL given to Instagram is a fetch from Instagram's
    # network to Instagram's own loopback, which fails as a media error
    # with nothing pointing back here.
    public_base_url: str = "http://localhost:3000"

    # Encrypts the platform tokens before they are written (see
    # services/social_tokens.py). Without it there is no publishing at
    # all: the endpoints report themselves unavailable rather than
    # storing somebody's YouTube credentials in plain text.
    #
    #     openssl rand -base64 48
    #
    # Changing it orphans every stored connection — users reconnect, which
    # is one OAuth round trip and the only honest recovery.
    social_token_secret: str | None = None

    # YouTube upload, via the Data API v3.
    #
    # A separate OAuth client from the one that signs users in, even
    # though both live in the same Google Cloud project. The sign-in
    # client is configured inside Supabase and redirects there; this one
    # redirects to our own API, because the tokens it returns must never
    # reach the browser.
    #
    # Note what an unaudited project can do: uploads succeed and are
    # forced to `private` regardless of what is asked for. That is not a
    # failure to handle, it is a state to report — see social_posts.privacy.
    youtube_client_id: str | None = None
    youtube_client_secret: str | None = None

    # Facebook Page video, via the Graph API.
    #
    # Facebook only. These used to configure Instagram as well, on the
    # reading that one Meta app served both — true of the Facebook Login
    # route to Instagram, and not of the one this deployment uses. See
    # the Instagram settings below.
    #
    # The gate is not a key, it is paperwork. Posting for anyone but the
    # app's own developer needs business verification, which needs a
    # registered business.
    meta_app_id: str | None = None
    meta_app_secret: str | None = None

    # Instagram Reels, via Instagram Business Login.
    #
    # Its own app id and secret, from the Instagram product's settings
    # rather than the Facebook app's — the "Manage messaging & content on
    # Instagram" use case issues a separate pair, and the Facebook ones
    # are refused by instagram.com's dialog. Configured independently of
    # Facebook above, because with this flavour the two genuinely are.
    #
    # The requirement on the *user* is a Business or Creator account.
    # Unlike the Facebook Login route it need not be linked to a Page.
    instagram_app_id: str | None = None
    instagram_app_secret: str | None = None

    # Extra words to bleep, comma-separated, added to whatever the
    # project's language list already holds. No fixed list fits every
    # channel — and the built-in ones are deliberately short, covering
    # what platforms act on rather than everything anyone finds rude.
    profanity_extra: str = ""

    # TikTok, via the Content Posting API.
    #
    # `client_key`, which is TikTok's name for what everyone else calls a
    # client id — the mismatch is theirs and is worth keeping visible
    # here rather than renaming it to match the others.
    #
    # Two things an unaudited client should be expected to do: drop
    # videos into the user's inbox as drafts rather than posting them,
    # and refuse the sixth user in any 24 hours. Both are states to
    # report, not failures to fix. Uploads also require this deployment's
    # domain to be verified under URL properties in TikTok's developer
    # portal, because TikTok fetches the file rather than receiving it.
    tiktok_client_key: str | None = None
    tiktok_client_secret: str | None = None
    # Ask for `video.publish` as well, and offer posting straight to the
    # account from the publish panel (with the choices TikTok requires
    # the person to make) beside sending a draft. Needs "Direct Post"
    # added to the app in TikTok's developer portal; until TikTok has
    # audited it, every direct post is forced to SELF_ONLY.
    tiktok_direct_post: bool = False

    # How long the signed URL handed to a platform stays valid. Longer
    # than the playback TTL above because nothing is watching this one:
    # the platform fetches on its own schedule, behind its own queue, and
    # a link that expired while it waited is a failure with no cause
    # visible from either side.
    social_media_url_ttl_s: int = 3600
    max_concurrent_publishes: int = 2

    # Error reporting (optional)
    # A render failure is caught and written to the project row, so the
    # exception never leaves the process — on a deployment that means the
    # first you hear of a broken pipeline is a user telling you. Unset,
    # nothing is sent anywhere.
    sentry_dsn: str | None = None
    sentry_environment: str = "development"

    # Throttling. Credits bound what a render costs, not how fast someone
    # can ask — one account could otherwise fill the render queue ahead of
    # everyone else. Counted per authenticated user, or per client address
    # when there is no user.
    render_submissions_per_hour: int = 30
    # Ideas, plans and post copy: free to the user, a model call to us.
    model_calls_per_hour: int = 40
    api_requests_per_minute: int = 120  # 15 minutes: long enough to watch, short enough to leak harmlessly

    # Server
    # Next.js dev falls back to 3001/3002 when 3000 is taken, so allow the
    # range rather than pinning a single port.
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3002",
    ]
    storage_root: Path = STORAGE_ROOT
    # A user's own files ("My files"). Beside the projects, not inside
    # them: everything directly under storage_root is a project directory,
    # and prune_storage.py deletes the ones with no project row. Same
    # volume, so a project can hard-link a file instead of copying it.
    # None means storage_root's sibling, `media`.
    media_root: Path | None = None
    # Per account. The files are kept until deleted, so this is what stops
    # one account filling the disk.
    media_quota_mb: int = 2048
    # One uploaded video. 200MB was too small for what people actually
    # bring — ten minutes of 1080p from a phone, a compilation to cut —
    # and a refusal after a long upload is the worst way to learn it.
    max_upload_mb: int = 1024
    # Fetching a video from a YouTube link (services/link_import.py). Off
    # by default: whether YouTube lets this server download at all has to
    # be tried on the server first, and turning it on is a decision about
    # YouTube's terms, not only a technical one.
    youtube_import_enabled: bool = False
    # The longest video a link may bring in — an extraction reads at most
    # a window of it, but the whole file is downloaded and stored.
    link_import_max_s: float = 3 * 3600
    # All the clips of one beat edit together.
    max_beat_edit_mb: int = 2048
    max_concurrent_renders: int = 2
    # On shutdown (a deploy), how long running renders are given to finish
    # before they are stopped and left to resume on the next start. Short,
    # because the API answers nothing while it waits.
    shutdown_drain_s: float = 30.0
    # How long a finished project keeps the files a scene re-roll needs —
    # its per-scene voiceover and clips, roughly 3-7MB on top of the ~28MB
    # a finished project already occupies. After this, prune_storage.py
    # sweeps them and the project can no longer be re-rolled.
    #
    # Thirty days because re-rolling is a "this render came out wrong"
    # action taken while the video is still unpublished. Nobody re-rolls a
    # scene from a video they posted two months ago, and the alternative —
    # keeping them forever — turns a bounded cost into an unbounded one.
    regeneration_retention_days: int = 30

    # Background music — used when MusicConfig.enabled is true but the
    # request didn't supply its own track_path.
    default_music_track_path: Path = DEFAULT_MUSIC_TRACK


@lru_cache
def get_settings() -> Settings:
    return Settings()


def project_dir(project_id: str) -> Path:
    """Root directory for a single project's generated assets.

    The id is validated at the schema (ProjectConfig.id is pattern-bound),
    but this function is the one that turns it into a path and mkdir's it,
    so it re-checks rather than trusting that every caller came through the
    schema. A migration backfill, a test, or a future endpoint that builds
    an id some other way would otherwise reopen the traversal this closes.
    The result must live directly under storage_root and nowhere else.
    """
    root = get_settings().storage_root.resolve()
    path = (root / project_id).resolve()
    if path.parent != root:
        raise ValueError(f"Unsafe project id: {project_id!r}")
    for sub in ("audio", "visuals", "subtitles", "output", "source"):
        (path / sub).mkdir(parents=True, exist_ok=True)
    return path


def media_root() -> Path:
    settings = get_settings()
    root = settings.media_root or settings.storage_root.parent / "media"
    root.mkdir(parents=True, exist_ok=True)
    return root
