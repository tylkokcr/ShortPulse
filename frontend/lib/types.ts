/**
 * TypeScript mirror of backend/app/schemas/project.py.
 * Keep these two files in sync manually whenever the Pydantic schema changes.
 */

export type VisualMode = "ai_video" | "fast_hybrid" | "stock_media";

/**
 * Whether the deployment can run a mode, and why not if it can't.
 *
 * The reason is written for whoever runs the install — a self-hoster
 * missing a Python package — and is shown as an explanation rather than
 * hidden, so a vanished option is never a mystery.
 */
export interface VisualModeAvailability {
  mode: VisualMode;
  available: boolean;
  reason: string | null;
  /** "replicate" when the mode runs over an API here, "local" on the
   *  machine's own GPU; null for stock footage. */
  backend?: "replicate" | "local" | null;
}
export type TTSProvider = "openai" | "edge_tts" | "piper" | "coqui_xtts";
export type LLMProvider = "ollama" | "openai";
export type AspectRatio = "9:16" | "1:1" | "16:9";
export type VideoLength = "short" | "medium" | "long";

/** Matches backend/app/engines/script_engine.py's LANGUAGE_NAMES keys. */
export type LanguageCode = "en" | "tr" | "es" | "fr" | "de" | "pt" | "ja" | "ar" | "ru" | "it" | "pl";

export interface LanguageOption {
  code: LanguageCode;
  label: string;
}

/**
 * Languages with a local Piper voice, mirroring
 * audio_engine.PIPER_VOICE_BY_LANGUAGE. The backend resolves the actual
 * voice model from the language, so no voice id is sent from here.
 *
 * Japanese ("ja") is deliberately absent: the script engine can write it,
 * but Piper ships no Japanese voice, and the only alternative today is
 * edge-tts, which has no commercial licence. Re-add it once a licensed
 * local engine covers Japanese (Kokoro-82M does).
 */
export const LANGUAGE_OPTIONS: LanguageOption[] = [
  { code: "en", label: "English" },
  { code: "tr", label: "Türkçe" },
  { code: "es", label: "Español" },
  { code: "fr", label: "Français" },
  { code: "de", label: "Deutsch" },
  { code: "pt", label: "Português" },
  { code: "ar", label: "العربية" },
  { code: "ru", label: "Русский" },
  { code: "it", label: "Italiano" },
  { code: "pl", label: "Polski" },
];

export type RenderStage =
  | "queued"
  | "script_generation"
  | "audio_synthesis"
  | "transcription"
  | "visual_generation"
  | "subtitle_generation"
  | "assembly"
  | "review"
  | "done"
  | "failed";

/** "review": a story's first episode, stopped for the owner to approve its
 *  cast before the rest is made (components/series/CastReview). */
export type ProjectStatus = "draft" | "rendering" | "review" | "complete" | "failed";

export interface Word {
  text: string;
  start_ms: number;
  end_ms: number;
  confidence?: number | null;
  /** Opens a caption line. Set by the render and by the editor, so the
   *  lines the editor shows are the lines the video is burned with. */
  starts_line?: boolean;
}

export interface SceneAudio {
  voiceover_line: string;
  audio_path?: string | null;
  duration_ms?: number | null;
  words: Word[];
}

/** Credit for a stock clip. Pexels' API terms require a visible link back
 *  to Pexels and, where possible, to the photographer — so this must be
 *  rendered, not just carried. */
export interface StockAttribution {
  provider: string;
  provider_url: string;
  author?: string | null;
  author_url?: string | null;
  source_url?: string | null;
}

export interface SceneVisual {
  prompt: string;
  negative_prompt?: string | null;
  mode: VisualMode;
  asset_path?: string | null;
  /** Stock scenes only; AI-generated visuals have nobody to credit. */
  attribution?: StockAttribution | null;
  /** How many times this scene's visual has been re-rolled since the
   *  render. 0 for everything that came out of the pipeline untouched. */
  revision?: number;
}

export interface Scene {
  id: string;
  index: number;
  duration_s: number;
  visual: SceneVisual;
  audio: SceneAudio;
  /** The optional closing card. Drawn locally from the operator's own
   *  text rather than generated, so there is nothing to re-roll. */
  is_outro?: boolean;
  /** A story's: who is in the picture, and who says the line. */
  cast?: string[];
  speaker?: string | null;
}

/** Title, description and hashtags for the post itself, as opposed to
 *  anything in the video. Written by the same LLM call as the script so
 *  that an unattended render always has something to publish with; absent
 *  on uploads, which skip the LLM, and on anything rendered before
 *  publishing existed. */
export interface PostCopy {
  title: string;
  description: string;
  /** Stored bare, without the leading '#' — each platform applies its
   *  own. */
  hashtags: string[];
}

export interface ScriptOutput {
  topic: string;
  hook: string;
  scenes: Scene[];
  total_duration_s: number;
  call_to_action?: string | null;
  post?: PostCopy | null;
  /** A series (the outbreak format): who it follows and which episode. */
  character?: { name: string; look: string } | null;
  cast?: CastMember[];
  episode?: number;
}

export interface VoiceConfig {
  provider: TTSProvider;
  voice_id: string;
  rate: string;
  pitch: string;
}

export interface LLMConfig {
  provider: LLMProvider;
  model: string;
  base_url: string;
  api_key?: string | null;
  temperature: number;
}

export interface SubtitleStyle {
  font_family: string;
  font_size: number;
  primary_color: string;
  highlight_color: string;
  outline_color: string;
  outline_width: number;
  position: string;
  max_words_per_line: number;
  uppercase: boolean;
  /** Fill a box behind the words instead of outlining them, with
   *  `outline_color` as the box and `highlight_color` marking the active
   *  word's block rather than its letters. */
  box?: boolean;
  shadow?: number;
  letter_spacing?: number;
}

export interface MusicConfig {
  enabled: boolean;
  /** Id from GET /api/music. The server resolves it to a path — clients
   *  can't name arbitrary files, so `track_path` is response-only. */
  track_id?: string | null;
  track_path?: string | null;
  volume_db: number;
  duck_on_voice: boolean;
}

/** One entry in the background-music library. */
export interface MusicTrack {
  id: string;
  name: string;
  /** The subdirectory it came from — a mood. Null for a top-level file,
   *  which is where the bundled default sits. */
  category?: string | null;
}

/** One art style. `sample` is a filename under /art-styles, produced by
 *  the real pipeline rather than sourced elsewhere. */
export interface ArtStyle {
  id: string;
  name: string;
  description: string;
  sample: string;
  is_default: boolean;
}

/** A selectable Piper voice. `id` goes straight into VoiceConfig.voice_id.
 *  Piper's catalog records no gender or tone, so the only descriptors here
 *  are the ones it actually publishes — hence the audio preview. */
export interface Voice {
  id: string;
  name: string;
  language: string;
  region: string;
  quality: string;
  is_default: boolean;
}

export interface OutroConfig {
  enabled: boolean;
  text?: string | null;
  logo_path?: string | null;
  background_color: string;
  accent_color: string;
}

/** Where the video came from. An upload skips generation entirely and
 *  only runs the captioning tail of the pipeline. */
export type ProjectSource = "generated" | "upload" | "beat_edit";

/** What was asked of a beat edit (backend BeatEditSpec). */
export interface BeatEditSpec {
  clip_count: number;
  music_track_id?: string | null;
  music_uploaded: boolean;
  duration_s: number;
  style: "energetic" | "cinematic" | "calm";
  look?: "vivid" | "teal" | "golden" | "night" | "mono" | "retro" | null;
  music_start_s?: number | null;
}

export type ScriptFormat = "free" | "what_if" | "outbreak" | "story";

export interface ProjectConfig {
  id: string;
  topic: string;
  source: ProjectSource;
  beat_edit?: BeatEditSpec | null;
  /** "youtube" when made from a video fetched off a YouTube link — never
   *  posted through the platform connections. */
  source_origin?: string | null;
  raw_script?: string | null;
  aspect_ratio: AspectRatio;
  fps: number;
  visual_mode: VisualMode;
  /** Id from GET /api/art-styles. Only affects the locally generated
   *  modes — stock footage is whatever the videographer shot. */
  art_style: string;
  video_length: VideoLength;
  /** The kind of video the topic is written as (backend ScriptFormat). */
  script_format?: ScriptFormat;
  language: string;
  llm: LLMConfig;
  voice: VoiceConfig;
  subtitles: SubtitleStyle;
  /** Bleep the strong language and mask it as *** in the captions.
   *  Off unless asked for: it silences part of the audio. */
  censor_profanity?: boolean;
  /** What the uploader wants the clip picker to look for, in their own
   *  words. Only read on an extraction; empty is the normal case. */
  clip_guidance?: string;
  /** The stretch of the source an extraction read, in seconds. Resolved
   *  by the server against its own probe, so `clip_to_s` is a real
   *  position on every project stored since windows existed — null only
   *  on the ones that predate them and on jobs that read the whole
   *  video. */
  clip_from_s?: number;
  clip_to_s?: number | null;
  /** A quick zoom that settles at the top of each generated scene. On
   *  unless turned off — a held frame reads as a slideshow. */
  zoom_punch?: boolean;
  info_graphics?: boolean | null;
  /** The episode this one continues (outbreak series). */
  continues_from?: string | null;
  /** A series' genre and setting, from the series form. */
  series_genre?: string | null;
  series_setting?: string | null;
  /** A story drawn as puppets: each person drawn once, faces never change. */
  puppet?: boolean;
  /** A free or "what if?" topic planned as a story first. */
  structured_story?: boolean;
  /** The plan approved in the studio; the render writes its shots from it. */
  story_plan?: StoryPlan | null;
  /** Stop once the cast is drawn, for the owner to approve it. */
  review_cast?: boolean;
  /** The account's one free animated preview: the opening only, charged nothing. */
  preview?: boolean;
  cast_approved?: boolean;
  /** How many faces have been drawn again in the review; the server caps it. */
  cast_redraws?: number;
  music: MusicConfig;
  outro: OutroConfig;
  created_at: string;
}

/** Words timed against the finished video. Materialised after the first
 *  render so captions can be corrected and reburned without re-running the
 *  pipeline. */
export interface CaptionTrack {
  words: Word[];
  style: SubtitleStyle;
}

export type OverlayPosition = "top" | "middle" | "bottom";

/** Text the user placed themselves, as opposed to the transcript. Both are
 *  drawn by libass from the same .ass file, which is why one burn-in pass
 *  covers both. */
export interface TextOverlay {
  text: string;
  start_ms: number;
  end_ms: number;
  position: OverlayPosition;
  font_size: number;
  color: string;
}

export type Layout = "full" | "split_v";

export interface EditSpec {
  layout: Layout;
  captions?: CaptionTrack | null;
  overlays: TextOverlay[];
  /** Server-derived path to the bottom clip. Present once one is uploaded;
   *  the client never sends it, only the layout that uses it. */
  secondary_path?: string | null;
}

/** One verdict on a render. `scene_index` null means the video as a
 *  whole. Private to the person who left it. */
export interface SceneFeedback {
  scene_index: number | null;
  rating: "up" | "down";
  reason?: string | null;
  note?: string | null;
  stars?: number | null;
}

export interface Project {
  config: ProjectConfig;
  status: ProjectStatus;
  script?: ScriptOutput | null;
  output_path?: string | null;
  error?: string | null;
  /** The uploaded video this project started from, if it wasn't generated. */
  source_path?: string | null;
  /** The projects a clip extraction produced, in the order they appear in
   *  the source. Empty on every other kind of project — an extraction is
   *  the only one that finishes holding ids instead of a video. */
  clip_project_ids?: string[];
  /** Whether one of this project's scenes can be re-drawn, and the
   *  sentence to show when it can't. Computed server-side from what is
   *  still on disk — every video rendered before re-rolling existed is a
   *  permanent no, and every other one becomes a no when its working
   *  files are swept. Never assume true. */
  can_regenerate?: boolean;
  regenerate_blocked_reason?: string | null;
  /** How many renders start before this one. `null` means the question
   *  doesn't apply — already running, finished, or never queued — while
   *  0 means next in line, which is a different thing worth saying. */
  queue_ahead?: number | null;
  /** Rough seconds until this one starts. An estimate, shown as "about". */
  queue_wait_s?: number | null;
  /** This viewer's own verdicts, so a flagged scene isn't asked about twice. */
  feedback?: SceneFeedback[];
  captions?: CaptionTrack | null;
  /** The user's edits on top of what was generated. Absent until they make
   *  one, at which point it — not `captions` — is what the video shows. */
  edit?: EditSpec | null;
  /** Credits this render was charged. Always 0 on a self-hosted install,
   *  where there is no billing. */
  credits_cost: number;
  /** Seconds of finished video, recorded when the render completed.
   *  Null on anything with no video of its own — still rendering, failed,
   *  or an extraction — and on every project made before the column
   *  existed. */
  duration_s?: number | null;
  /** The user's folder for it (lib/folders), if they filed it. */
  folder_id?: string | null;
}

/**
 * GET /api/projects/{id}/timings — per-stage wall clock, written by the
 * pipeline next to the output. Empty for renders that predate it and for
 * uploads that failed before the report was written, so every field is
 * optional.
 */
export interface RenderTimings {
  total_s?: number;
  stages_s?: Record<string, number>;
  stage_share_pct?: Record<string, number>;
  video_duration_s?: number;
  scene_count?: number;
  word_count?: number;
  visual_mode?: string;
  diffusion_device?: string;
  language?: string;
  // Beat edits
  tempo_bpm?: number;
  cuts?: number;
  style?: string;
  music_start_s?: number;
}

/** GET /api/credits. `enabled: false` means self-hosted — hide the credit
 *  UI entirely rather than showing a balance of zero. */
export interface CreditSummary {
  enabled: boolean;
  /** What the packs are priced in. Sent by the server so the UI never
   *  hardcodes a currency symbol. */
  currency?: string;
  /** Whether the shown price already contains VAT. */
  tax_included?: boolean;
  balance: number;
  entries: CreditEntry[];
  /** Keyed `"<visual_mode>:<video_length>"`, so the UI can quote a price
   *  before the user submits. */
  pricing: Record<string, number>;
  /** Served even when `enabled` is false, so the marketing page renders
   *  the same prices the ledger would charge. */
  packs: CreditPack[];
  /** Whether this account still has its free animated preview. */
  free_preview?: boolean;
}

/**
 * The price list as served to someone with no account.
 *
 * Deliberately carries no balance and no history: it is the one
 * credit-related response a deployment with REQUIRE_AUTH serves
 * anonymously, so it holds only what a shop window holds.
 */
export interface PublicPricing {
  /** Whether this install can actually sell — a self-hosted one can't,
   *  and shouldn't be advertising prices as if it could. */
  sold: boolean;
  currency: string;
  tax_included: boolean;
  packs: CreditPack[];
  pricing: Record<string, number>;
  /** Modes this install can render. The pricing copy quotes videos-per-pack
   *  per mode, and a mode that isn't here is one the API refuses to sell. */
  modes: VisualMode[];
  /** Credits a new account is granted, so the free-tier copy quotes the
   *  number this deployment actually gives rather than one from whenever
   *  the page was written. */
  signup_credits: number;
}

/** An account's invite link and how it has done (backend referrals). */
export interface ReferralSummary {
  code: string;
  joined: number;
  rewarded: number;
  reward: number;
  cap: number;
}

/** One-off purchase — nothing here renews, and credits never expire. */
export interface CreditPack {
  id: string;
  credits: number;
  /** What a checkout started now charges. */
  price_cents: number;
  popular: boolean;
  /** Only during a sale: the regular price, struck through. */
  regular_price_cents?: number | null;
  sale_ends_at?: string | null;
}

export interface CreditEntry {
  id: number;
  delta: number;
  reason: "purchase" | "grant" | "render" | "refund" | "adjustment" | "regenerate";
  project_id?: string | null;
  note?: string | null;
  created_at: string;
}

export interface RenderProgress {
  project_id: string;
  stage: RenderStage;
  progress_pct: number;
  message: string;
  current_scene?: number | null;
  total_scenes?: number | null;
  output_path?: string | null;
  error?: string | null;
  updated_at: string;
  /** A long step described by the client: "transcribing", with how far
   *  through it is and the seconds left at the speed so far. */
  phase?: string | null;
  phase_fraction?: number | null;
  eta_s?: number | null;
  /** The numbers in the phase's sentence, e.g. { n: 2, total: 4 }. */
  phase_args?: Record<string, number | string> | null;
}

// --------------------------------------------------------------------------
// Sane client-side defaults, mirroring the Pydantic field defaults.
// --------------------------------------------------------------------------

// Piper: fully local and MIT licensed. An empty voice_id tells the backend
// to pick the default voice for the project's language.
export const DEFAULT_VOICE_CONFIG: VoiceConfig = {
  provider: "piper",
  voice_id: "",
  rate: "+0%",
  pitch: "+0Hz",
};

export const DEFAULT_LLM_CONFIG: LLMConfig = {
  provider: "ollama",
  model: "llama3",
  base_url: "http://localhost:11434",
  temperature: 0.8,
};

export const DEFAULT_SUBTITLE_STYLE: SubtitleStyle = {
  font_family: "Montserrat",
  font_size: 84,
  primary_color: "&H00FFFFFF",
  highlight_color: "&H0000D7FF",
  outline_color: "&H00000000",
  outline_width: 4,
  position: "bottom_third",
  max_words_per_line: 4,
  uppercase: true,
};

export const DEFAULT_MUSIC_CONFIG: MusicConfig = {
  enabled: true,
  track_id: null,
  volume_db: -18.0,
  duck_on_voice: true,
};

export const DEFAULT_OUTRO_CONFIG: OutroConfig = {
  enabled: false,
  text: null,
  logo_path: null,
  background_color: "#0a0a0a",
  accent_color: "#ff5c1a",
};

// --------------------------------------------------------------------------
// Publishing
// --------------------------------------------------------------------------

/** Platforms this deployment is configured for. Absent ones are not shown
 *  at all rather than shown disabled — see /api/social/platforms. */
export type SocialPlatform = "youtube" | "instagram" | "facebook" | "tiktok";

export interface SocialConnection {
  id: string;
  platform: SocialPlatform;
  display_name: string | null;
  auto_publish: boolean;
  /** False until something has actually gone out through this connection.
   *  While it is false the first automatic post is held for approval, so
   *  the UI has to explain why a toggle that is on hasn't posted yet. */
  has_published: boolean;
  /** TikTok only: this account can be posted to directly (the deployment
   *  offers it and the account granted it). Otherwise TikTok gets a draft. */
  direct_post?: boolean;
}

/** GET /social/connections/{id}/tiktok — what TikTok says this account may
 *  post, which the panel must show and obey before a direct post. */
export interface TikTokCreator {
  nickname: string;
  username: string;
  avatar_url: string;
  privacy_levels: TikTokPrivacy[];
  comment_disabled: boolean;
  duet_disabled: boolean;
  stitch_disabled: boolean;
  max_duration_s: number;
}

export type TikTokPrivacy =
  | "PUBLIC_TO_EVERYONE"
  | "MUTUAL_FOLLOW_FRIENDS"
  | "FOLLOWER_OF_CREATOR"
  | "SELF_ONLY";

/** The choices a direct TikTok post is sent with — every one made by the
 *  person; nothing here has a default that switches something on. */
export interface TikTokChoices {
  privacy_level: TikTokPrivacy;
  allow_comment: boolean;
  allow_duet: boolean;
  allow_stitch: boolean;
  brand_organic: boolean;
  brand_content: boolean;
}

export type SocialPostStatus =
  | "scheduled"
  | "awaiting_review"
  | "queued"
  | "uploading"
  | "published"
  | "failed";

export interface SocialPost {
  id: string;
  platform: SocialPlatform;
  status: SocialPostStatus;
  title: string | null;
  /** What the platform actually applied, which is not always what was
   *  asked for: an unaudited app can be forced to private or self-only. */
  privacy: string;
  url: string | null;
  error: string | null;
  /** For the planner, which lists posts across projects and accounts. */
  project_id?: string | null;
  account_name?: string | null;
  description?: string | null;
  /** ISO time a planned post goes out; null for one posted straight away. */
  scheduled_at?: string | null;
  published_at?: string | null;
}

/** A file kept in My files. */
export interface MediaFile {
  id: string;
  kind: "video" | "audio";
  name: string;
  size_bytes: number;
  duration_s: number | null;
  width: number | null;
  height: number | null;
  created_at: string;
  /** Where it came from: uploaded, fetched from a link, or from YouTube. */
  origin?: "upload" | "link" | "youtube";
  /** Set on YouTube imports, which are kept for a day. */
  expires_at?: string | null;
}

export interface MediaList {
  files: MediaFile[];
  used_bytes: number;
  quota_bytes: number;
}

export interface MediaUrls {
  url: string;
  poster_url: string | null;
  expires_at: number;
}

// --------------------------------------------------------------------------
// Trends (backend services/trends.py)
// --------------------------------------------------------------------------

export interface TrendExample {
  id: string;
  title: string;
  channel: string;
  thumbnail: string | null;
  views: number;
  views_per_hour: number;
}

export interface Trend {
  name: string;
  kind: "topic" | "format" | "sound" | "person";
  status: "rising" | "peak" | "fading";
  why: string;
  ideas: string[];
  fits: "generate" | "edit" | "both";
  examples: TrendExample[];
}

export interface TrendReport {
  region: string;
  lang: string;
  generated_at: string;
  fetched_at: string;
  summary: string;
  trends: Trend[];
  songs: { title: string; artist: string; url: string | null; artwork: string | null }[];
}

/** Someone in a story series. `look` is the English the image model draws
 *  them from. */
export interface CastMember {
  name: string;
  role?: string;
  gender?: string;
  age?: number | null;
  look: string;
  voice_id?: string | null;
}

/** A voice a story's cast member can be given, from the review. */
export interface CastVoice {
  voice_id: string;
  name: string;
  kind: "woman" | "man" | "older_woman" | "older_man" | "girl" | "boy";
  preview_url?: string | null;
}

/** A planned story as POST /api/plan returns it (engines/story_plan.py). */
export interface StoryPlanCharacter {
  id: string;
  name: string;
  role: string;
  gender: string;
  age: number;
  look: string;
  traits: string[];
  introduce: boolean;
}

export interface StoryPlan {
  title: string;
  story: { setup: string; conflict: string; rising: string; turn: string; resolution: string };
  narrator: string;
  pov?: string;
  characters: StoryPlanCharacter[];
  locations: { id: string; look: string }[];
  style: string;
  music_mood: string;
  keep_out: string;
  counter?: { label: string; start: number; end: number } | null;
}
