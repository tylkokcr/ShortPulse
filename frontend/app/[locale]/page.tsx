"use client";

import { useEffect, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  Frame,
  FileText,
  Palette,
  Music as MusicIcon,
  Wand2,
  Upload,
  Scissors,
} from "lucide-react";
import clsx from "clsx";
import { Link, useRouter } from "@/i18n/navigation";
import { createProject, InsufficientCreditsError, makePlan } from "@/lib/api";
import type { StoryPlan } from "@/lib/types";
import { Composer } from "@/components/studio/Composer";
import { PlanCard } from "@/components/studio/PlanCard";
import { useShortPulseStore } from "@/lib/store";
import { Button } from "@/components/ui/Button";
import { AppShell } from "@/components/layout/AppShell";
import { LanguageSelector } from "@/components/editor/LanguageSelector";
import { OutroToggle } from "@/components/editor/OutroToggle";
import { CensorToggle } from "@/components/editor/CensorToggle";
import { PunchToggle } from "@/components/editor/PunchToggle";
import { GraphicsToggle } from "@/components/editor/GraphicsToggle";
import { VisualSelector } from "@/components/visual/VisualSelector";
import { CaptionStyleSelector } from "@/components/editor/CaptionStyleSelector";
import { CaptionPlacement } from "@/components/editor/CaptionPlacement";
import { presetById } from "@/lib/captionStyles";
import { useCaptionPresetText } from "@/lib/captionPresetText";
import { ArtStyleSelector } from "@/components/editor/ArtStyleSelector";
import { NegativePrompt } from "@/components/editor/NegativePrompt";
import { AspectRatioSelector } from "@/components/editor/AspectRatioSelector";
import { MusicSelector } from "@/components/editor/MusicSelector";
import { VoiceSelector } from "@/components/editor/VoiceSelector";
import { RenderSummary } from "@/components/editor/RenderSummary";
import { UploadPanel } from "@/components/editor/UploadPanel";
import { BeatEditPanel } from "@/components/editor/BeatEditPanel";
import { TrendsPanel } from "@/components/trends/TrendsPanel";
import { SettingsDrawer } from "@/components/editor/SettingsDrawer";
import { FieldDisclosure } from "@/components/editor/FieldDisclosure";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { Tour } from "@/components/tour/Tour";
import { priceKey } from "@/lib/pricing";
import { useArtStyleText } from "@/lib/artStyleText";

export default function HomePage() {
  return (
    <RequireAuth>
      <CreateVideo />
    </RequireAuth>
  );
}

type Mode = "generate" | "upload" | "beat";

/** The emphasised span inside a heading. `t.rich` hands the tag's contents
 *  back as chunks, which keeps the accented word *inside* the sentence —
 *  the alternative is splitting each heading into three keys and asking a
 *  translator to keep the word order the English happened to have. */
const accent = (chunks: React.ReactNode) => (
  <span className="text-accent-emphasis">{chunks}</span>
);

/** A word marked as with a highlighter, in the accent (globals.css .mark). */
const mark = (chunks: React.ReactNode) => <span className="mark">{chunks}</span>;

/** The four groups the drawer holds, in the order it stacks them. The
 *  rows on the page and the sections inside the panel are drawn from
 *  this one list, so a group cannot exist in the summary and not in the
 *  panel it claims to open. */
/**
 * The five panels, in the order the decisions get made.
 *
 * `format` and `look` were one row called "Look & language", and it was
 * the row that broke the rule the rest of them follow: four rows of
 * identical weight over panels of wildly different size — 1634px behind
 * that one against 748px behind Length. A row is a promise about how much
 * is behind it, so the six fields became two panels of three.
 *
 * The split is also the real seam. Frame and language are decided once
 * and rarely revisited; the visual style, art style and captions are what
 * somebody comes back to change.
 */
const GROUPS = [
  { id: "format", icon: Frame },
  { id: "look", icon: Palette },
  { id: "audio", icon: MusicIcon },
  { id: "finishing", icon: Wand2 },
] as const;

type GroupId = (typeof GROUPS)[number]["id"];

function CreateVideo() {
  const t = useTranslations("studio");
  const router = useRouter();
  const { draft, setDraft, toProjectConfig, credits } = useShortPulseStore();
  const adoptUiLanguage = useShortPulseStore((s) => s.adoptUiLanguage);
  const locale = useLocale();
  // The video is made in the reader's language until they pick another.
  useEffect(() => adoptUiLanguage(locale), [adoptUiLanguage, locale]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>("generate");
  // Which group the panel is scrolled to, and null for closed. One piece
  // of state rather than an open flag beside a selection: "open at
  // nothing" is not a state this can be in.
  const [drawerGroup, setDrawerGroup] = useState<GroupId | null>(null);
  // The caption tab owns its own drawer — every value in it is that
  // panel's state — but the shell is what reserves the column for it.
  const [uploadAsideOpen, setUploadAsideOpen] = useState(false);

  const artStyleText = useArtStyleText();
  const captionName = useCaptionPresetText()(presetById(draft.captionPreset)).name;
  const [planning, setPlanning] = useState(false);
  // The plan on screen, waiting for a yes; null while the box is showing.
  const [plan, setPlan] = useState<StoryPlan | null>(null);

  async function handleGenerate(approved?: StoryPlan, preview = false) {
    setSubmitting(true);
    setError(null);
    try {
      const project = await createProject({
        ...toProjectConfig(),
        story_plan: approved ?? null,
        preview,
      });
      router.push(`/project/${project.config.id}`);
    } catch (err) {
      setError(
        err instanceof InsufficientCreditsError
          ? t("errors.insufficient", { required: err.required, balance: err.balance })
          : err instanceof Error
            ? err.message
            : t("errors.createFailed")
      );
      setSubmitting(false);
    }
  }

  // Quoted from the same table the backend charges from, so the number
  // shown here is the number taken. Absent on a self-hosted install.
  const price = credits?.enabled
    ? credits.pricing[
        priceKey(
          draft.scriptFormat,
          draft.visualMode,
          draft.videoLength,
          draft.structuredStory && !draft.rawScript.trim()
        )
      ]
    : undefined;

  const lengthLabel = t(`length.${draft.videoLength}`);
  const musicLabel = draft.musicEnabled
    ? (draft.musicTrackId ?? t("summary.defaultTrack"))
    : t("summary.musicOff");
  // The id is a repo path; its second-to-last segment is the speaker name.
  const voiceLabel = draft.voiceId
    ? (draft.voiceId.split("/").at(-2) ?? t("summary.voiceFallback"))
    : t("summary.defaultVoice");

  // The fields themselves. Plain JSX rather than components per group:
  // every selector already reads the draft from the store, so there is
  // no state to thread and nothing here to re-render around.
  const GROUP_FIELDS: Record<GroupId, React.ReactNode> = {
    format: (
      <>
        <Field label={t("fields.aspectRatio")}>
          <AspectRatioSelector />
        </Field>
        <Field label={t("fields.language")}>
          <LanguageSelector />
        </Field>
        {/* Captions sit with the format, not at the foot of the look
            panel, where nobody found them. Folded: eleven preset tiles
            plus placement is a big block with an answer already. */}
        <FieldDisclosure label={t("fields.captionStyle")} value={captionName}>
          <CaptionStyleSelector />
          {/* Placement below the looks rather than beside them: you pick a
              style, then decide where it sits — and it survives changing
              your mind about the style. */}
          <CaptionPlacement
            className="mt-3"
            position={draft.captionPosition}
            fontSize={draft.captionFontSize ?? presetById(draft.captionPreset).style.font_size}
            onChange={({ position, fontSize }) =>
              setDraft({ captionPosition: position, captionFontSize: fontSize })
            }
          />
        </FieldDisclosure>
      </>
    ),
    look: (
      <>
        <Field label={t("fields.visualStyle")}>
          <VisualSelector />
        </Field>
        <Field label={t("fields.artStyle")}>
          <ArtStyleSelector />
        </Field>
        <Field label={t("fields.negativePrompt")}>
          <NegativePrompt />
        </Field>
      </>
    ),
    audio: (
      <>
        {/* Both already have an answer, and both answers are usually the
            default — so the panel states them and opens the catalogue
            only if you disagree. Expanded, this was 1676px for two
            decisions nobody had asked to revisit. */}
        <FieldDisclosure label={t("fields.voice")} value={voiceLabel}>
          <VoiceSelector />
        </FieldDisclosure>
        <FieldDisclosure label={t("fields.music")} value={musicLabel}>
          <MusicSelector />
        </FieldDisclosure>
      </>
    ),
    finishing: (
      <>
        <OutroToggle />
        {draft.scriptFormat !== "free" && (
          <GraphicsToggle
            className="border-t border-border pt-4"
            checked={draft.infoGraphics}
            onChange={(infoGraphics) => setDraft({ infoGraphics })}
          />
        )}
        <PunchToggle
          className="border-t border-border pt-4"
          checked={draft.zoomPunch}
          onChange={(zoomPunch) => setDraft({ zoomPunch })}
        />
        <CensorToggle
          className="border-t border-border pt-4"
          checked={draft.censorProfanity}
          onChange={(censorProfanity) => setDraft({ censorProfanity })}
        />
      </>
    ),
  };

  const summaries: Record<GroupId, string> = {
    format: `${draft.aspectRatio} · ${draft.language.toUpperCase()} · ${captionName}`,
    look: `${draft.visualMode.replace("_", " ")} · ${draft.artStyle}`,
    audio: t("summary.audio", { voice: voiceLabel, music: musicLabel }),
    finishing: [
      draft.outroEnabled ? t("summary.outroOn") : t("summary.outroOff"),
      ...(draft.scriptFormat !== "free"
        ? [draft.infoGraphics ? t("graphics.summaryOn") : t("graphics.summaryOff")]
        : []),
      draft.zoomPunch ? t("punch.summaryOn") : t("punch.summaryOff"),
      draft.censorProfanity ? t("censor.summaryOn") : t("censor.summaryOff"),
    ].join(" · "),
  };

  const planned =
    draft.structuredStory && !draft.rawScript.trim() && draft.visualMode !== "stock_media";

  /** The ✨ box's button: a plan for a planned story, otherwise straight on. */
  async function handleSubmit() {
    if (needsAcknowledgement()) return;
    if (!planned) {
      await handleGenerate();
      return;
    }
    setPlanning(true);
    setError(null);
    try {
      const { plan } = await makePlan({
        topic: draft.topic,
        format: "free",
        language: draft.language,
        video_length: draft.videoLength,
        art_style: draft.artStyle,
      });
      setPlan(plan);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("errors.planFailed"));
    } finally {
      setPlanning(false);
    }
  }

  /** Animated video bills a third party per second; it is confirmed in
   *  the look panel, so an unconfirmed one opens it instead of rendering. */
  function needsAcknowledgement() {
    if (draft.visualMode === "ai_video" && !draft.aiVideoAcknowledged) {
      setDrawerGroup("look");
      return true;
    }
    return false;
  }

  const styleName = artStyleText({ id: draft.artStyle, name: draft.artStyle, description: "" }).name;

  return (
    <AppShell
      section="studio"
      asideOpen={
        mode === "generate" ? drawerGroup !== null : mode === "upload" && uploadAsideOpen
      }
      aside={
        mode === "generate" ? (
          <SettingsDrawer
            open={drawerGroup !== null}
            onClose={() => setDrawerGroup(null)}
            icon={GROUPS.find((g) => g.id === drawerGroup)?.icon}
            title={drawerGroup ? t(`groups.${drawerGroup}`) : ""}
          >
            {/* One group at a time; the chips under the box are the list. */}
            {drawerGroup && GROUP_FIELDS[drawerGroup]}
          </SettingsDrawer>
        ) : undefined
      }
    >
        <div className="animate-fade-up">
          {mode === "generate" ? (
            <>
              <h1 className="text-[34px] font-bold leading-[1.05] sm:text-5xl">
                {t.rich("generate.title", { mark })}
              </h1>
              <p className="mt-3 max-w-lg text-[15px] leading-relaxed text-white/50">
                {t("generate.intro")}
              </p>
            </>
          ) : (
            <>
              <h1 className="text-[34px] font-bold leading-[1.05] sm:text-5xl">
                {t.rich(mode === "beat" ? "beat.title" : "upload.title", { accent })}
              </h1>
              <p className="mt-3 max-w-lg text-[15px] leading-relaxed text-white/50">
                {t(mode === "beat" ? "beat.intro" : "upload.intro")}
              </p>
            </>
          )}
        </div>

        <ModeTabs mode={mode} onChange={setMode} />

        {mode === "upload" && (
          <div className="animate-fade-up mt-8">
            <UploadPanel onAsideOpenChange={setUploadAsideOpen} />
          </div>
        )}

        {mode === "beat" && (
          <div className="animate-fade-up mt-8">
            <div className="mb-6">
              <TrendsPanel mode="edit" />
            </div>
            <BeatEditPanel />
          </div>
        )}

        {mode === "generate" && (
          <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_260px] lg:items-start">
            <div className="flex min-w-0 flex-col gap-5">
              {plan ? (
                <PlanCard
                  plan={plan}
                  onChange={setPlan}
                  onApprove={() => {
                    if (!needsAcknowledgement()) void handleGenerate(plan);
                  }}
                  onReplan={handleSubmit}
                  onBack={() => setPlan(null)}
                  price={price}
                  lengthLabel={lengthLabel}
                  styleLabel={styleName}
                  busy={submitting}
                  replanning={planning}
                  onPreview={
                    credits?.free_preview && draft.visualMode === "ai_video"
                      ? () => {
                          if (!needsAcknowledgement()) void handleGenerate(plan, true);
                        }
                      : undefined
                  }
                />
              ) : (
                <div className="animate-fade-up" data-tour="composer" style={{ animationDelay: "60ms" }}>
                  <Composer
                    planned={planned}
                    busy={planning || submitting}
                    price={price}
                    onSubmit={handleSubmit}
                    below={GROUPS.map((group) => (
                      <button
                        key={group.id}
                        type="button"
                        onClick={() => setDrawerGroup(group.id)}
                        title={summaries[group.id]}
                        aria-pressed={drawerGroup === group.id}
                        className={clsx(
                          "flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors",
                          drawerGroup === group.id
                            ? "bg-white text-black"
                            : "bg-white/[0.05] text-white/60 hover:bg-white/[0.09] hover:text-white"
                        )}
                      >
                        <group.icon size={13} />
                        {t(`groups.${group.id}`)}
                      </button>
                    ))}
                  />
                </div>
              )}

              {error && (
                <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-red-500/10 px-4 py-3 text-sm text-red-300">
                  <span>{error}</span>
                  {error.includes("credit") && (
                    <Link href="/credits" className="ml-auto">
                      <Button size="sm" variant="secondary">
                        {t("cta.topUp")}
                      </Button>
                    </Link>
                  )}
                </div>
              )}

              {!plan && (
                <div className="animate-fade-up" style={{ animationDelay: "120ms" }}>
                  <TrendsPanel mode="generate" />
                </div>
              )}
            </div>

            {/* The caption style and frame, live — desktop only: on a phone
                it pushed the box below the fold. */}
            <div className="animate-fade-up hidden lg:sticky lg:top-24 lg:block" style={{ animationDelay: "200ms" }}>
              <RenderSummary />
            </div>
          </div>
        )}

      <Tour />
    </AppShell>
  );
}

/**
 * Two ways to get a captioned vertical video: describe one, or bring one.
 * Presented as a switch rather than two pages because the choice is the
 * first thing someone makes, and burying half the product behind a nav
 * link hides the half that needs no setup at all.
 */
function ModeTabs({ mode, onChange }: { mode: Mode; onChange: (m: Mode) => void }) {
  const t = useTranslations("studio");
  const tabs: { id: Mode; label: string; icon: typeof FileText }[] = [
    { id: "generate", label: t("tabs.generate"), icon: Wand2 },
    // Names both things it does. Dubbing has been in here since it was
    // written — a language field inside this tab — and a tab promising
    // captions gave nobody a reason to open it and find out.
    { id: "upload", label: t("tabs.upload"), icon: Upload },
    // Your own clips cut to a track. Third because it is the newest, not
    // the least: the first two are what most people came for.
    { id: "beat", label: t("tabs.beat"), icon: Scissors },
  ];

  return (
    // `flex` rather than `inline-flex` below sm so the two halves share the
    // width evenly instead of each wrapping its label onto a second line,
    // which is what "Generate from a topic" did at 390px.
    <div className="animate-fade-up mt-6 flex gap-1 overflow-x-auto [scrollbar-width:none] sm:inline-flex [&::-webkit-scrollbar]:hidden">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          data-tour={`tab-${tab.id}`}
          onClick={() => onChange(tab.id)}
          aria-pressed={mode === tab.id}
          className={clsx(
            // Three tabs share a phone's width, so a label may wrap there.
            "flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full px-3.5 py-2 text-[13px] font-medium transition-colors duration-200 sm:px-4 sm:text-sm",
            mode === tab.id
              ? "bg-surface-hover text-white"
              : "text-white/45 hover:text-white/80"
          )}
        >
          <tab.icon size={15} className="shrink-0" />
          {tab.label}
        </button>
      ))}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="mb-1.5 block text-sm font-medium text-white/70">{label}</label>
      {children}
    </div>
  );
}

