"use client";

import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  Coins,
  Film,
  HelpCircle,
  Image as ImageIcon,
  UserRound,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { createProject, getCredits, InsufficientCreditsError, listArtStyles, makePlan } from "@/lib/api";
import { EPISODE_SHAPE, type FormatChoice } from "@/lib/series";
import { LANGUAGE_OPTIONS, type ArtStyle, type CreditSummary, type StoryPlan } from "@/lib/types";
import { useArtStyleText } from "@/lib/artStyleText";
import { AppShell } from "@/components/layout/AppShell";
import { IdeaButton } from "@/components/editor/IdeaButton";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { PlanCard } from "@/components/studio/PlanCard";
import { Button } from "@/components/ui/Button";
import { priceKey } from "@/lib/pricing";

/**
 * Starting a series: the premise and the few things a series needs that a
 * one-off video does not — its genre, where it happens, the look of people
 * the viewer will see forty times — and an honest summary of what one
 * episode is (two minutes, ~45 shots) and costs.
 */
export default function NewSeriesPage() {
  return (
    <RequireAuth>
      <NewSeries />
    </RequireAuth>
  );
}

const GENRES = ["thriller", "drama", "mystery", "comedy", "romance", "outbreak"] as const;
// What if? kinds: the map is one of them, not the format.
const KINDS = ["place", "science", "history", "life"] as const;
const STYLE_DEFAULT: Record<FormatChoice, string> = { story: "vector", what_if: "flat" };
const FORMAT_ICONS = { what_if: HelpCircle, story: BookOpen } as const;
// Photographs of people in a drama read as deepfakes; pixel art cannot act.
const STYLE_HIDDEN = new Set(["photoreal", "pixel"]);
const SERIES_LANGUAGES = new Set(["tr", "en", "pl", "de"]);

// "puppet": the people drawn once in a few poses and placed into the rooms
// by code (engines/puppets.py) — faces never change. Story only.
type Mode = "ai_video" | "puppet" | "fast_hybrid";
type Length = "short" | "medium";

function NewSeries() {
  const t = useTranslations("app.series");
  const tsc = useTranslations("studio.script");
  const tc = useTranslations("studio.compose");
  const text = useArtStyleText();
  const locale = useLocale();
  const router = useRouter();

  const [format, setFormat] = useState<FormatChoice>(() => {
    if (typeof window === "undefined") return "story";
    const asked = new URLSearchParams(window.location.search).get("format");
    return asked === "what_if" ? "what_if" : "story";
  });
  const [kind, setKind] = useState<(typeof KINDS)[number]>("place");
  const [topic, setTopic] = useState("");
  const [genre, setGenre] = useState<string>("thriller");
  const [setting, setSetting] = useState("");
  const [language, setLanguage] = useState(SERIES_LANGUAGES.has(locale) ? locale : "en");
  const [style, setStyle] = useState(STYLE_DEFAULT[format]);
  // A story is animated by default; a What if? is stills, as it always was.
  const [mode, setMode] = useState<Mode>(format === "story" ? "ai_video" : "fast_hybrid");
  const [length, setLength] = useState<Length>(format === "story" ? "medium" : "short");
  // A What if? planned as a story first (backend engines/story_plan), and
  // shown as a plan for approval before anything is spent. On by default
  // since the studio went plan-first (2026-12-07).
  const [planned, setPlanned] = useState(true);
  const [plan, setPlan] = useState<StoryPlan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [styles, setStyles] = useState<ArtStyle[]>([]);
  const [credits, setCredits] = useState<CreditSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listArtStyles().then(setStyles).catch(() => setStyles([]));
    getCredits().then(setCredits).catch(() => setCredits(null));
  }, []);

  function pickFormat(next: FormatChoice) {
    setFormat(next);
    setStyle(STYLE_DEFAULT[next]);
    setMode(next === "story" ? "ai_video" : "fast_hybrid");
    setLength(next === "story" ? "medium" : "short");
    const url = new URL(window.location.href);
    url.searchParams.set("format", next);
    window.history.replaceState(null, "", url);
  }

  const price = useMemo(() => {
    const key =
      mode === "puppet" ? `story:puppet:${length}` : priceKey(format, mode, length, planned);
    return credits?.pricing?.[key];
  }, [credits, format, mode, length, planned]);
  const shape = EPISODE_SHAPE[format][length];

  // A story series and a planned What if? are shown as a plan first, and
  // nothing is spent until it is approved. A story series then stops once
  // more, for its cast to be looked at once the people are drawn.
  const asksForPlan = format === "story" || planned;

  async function askForPlan() {
    setPlanning(true);
    setError(null);
    try {
      const { plan } = await makePlan({
        topic: topic.trim(),
        format,
        language,
        video_length: length,
        art_style: style,
        ...(format === "story" ? { genre, setting: setting.trim() || null } : {}),
      });
      setPlan(plan);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("failed"));
    } finally {
      setPlanning(false);
    }
  }

  async function start(approved?: StoryPlan, preview = false) {
    setBusy(true);
    setError(null);
    try {
      const created = await createProject({
        story_plan: approved ?? null,
        preview,
        topic: topic.trim(),
        script_format: format,
        language,
        art_style: style,
        visual_mode: mode === "puppet" ? "fast_hybrid" : mode,
        puppet: format === "story" && mode === "puppet",
        structured_story: format === "what_if" && planned,
        // Stops once the people are drawn, for a look before the episode is
        // made: the project page shows them (components/series/CastReview).
        review_cast: format === "story",
        video_length: length,
        aspect_ratio: "9:16",
        // What if? carries its kind the way a series carries its genre.
        series_genre: format === "story" ? genre : kind,
        series_setting: format === "story" ? setting.trim() || null : null,
        info_graphics: format === "what_if" ? true : null,
      });
      router.push(`/project/${created.config.id}`);
    } catch (err) {
      setError(
        err instanceof InsufficientCreditsError
          ? t("insufficient", { required: err.required, balance: err.balance })
          : err instanceof Error
            ? err.message
            : t("failed")
      );
      setBusy(false);
    }
  }

  const styleName = (() => {
    const found = styles.find((st) => st.id === style);
    return found ? text(found).name : style;
  })();
  const ready = topic.trim().length >= 3 && !busy && !planning;
  const pill = (on: boolean) =>
    clsx(
      "rounded-full px-3 py-1.5 text-xs font-medium transition-colors",
      on ? "bg-white text-black" : "bg-white/[0.05] text-white/55 hover:text-white"
    );

  return (
    <AppShell section="series">
      <div className="animate-fade-up">
        <h1 className="text-[34px] font-bold leading-[1.05] sm:text-5xl">
          {t.rich(format === "story" ? "newTitleRich" : "newWhatIfTitleRich", {
            mark: (chunks) => <span className="mark">{chunks}</span>,
          })}
        </h1>
        <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-white/50">
          {t(format === "story" ? "newIntro" : "newWhatIfIntro")}
        </p>
      </div>

      {/* Which kind: two pills, the way the studio picks its mode. */}
      <div className="animate-fade-up mt-6 flex gap-1">
        {(["what_if", "story"] as const).map((id) => {
          const Icon = FORMAT_ICONS[id];
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                pickFormat(id);
                setPlan(null);
              }}
              aria-pressed={format === id}
              className={clsx(
                "flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors",
                format === id ? "bg-surface-hover text-white" : "text-white/45 hover:text-white/80"
              )}
            >
              <Icon size={15} />
              {t(`formats.${id}.name`)}
            </button>
          );
        })}
      </div>

      <div className="mt-8 flex flex-col gap-5">
        {plan ? (
          <PlanCard
            plan={plan}
            onChange={setPlan}
            onApprove={() => void start(plan)}
            onReplan={askForPlan}
            onBack={() => setPlan(null)}
            price={price}
            lengthLabel={t("summary.seconds", { seconds: shape.seconds })}
            styleLabel={styleName}
            busy={busy}
            replanning={planning}
            onPreview={
              credits?.free_preview && format === "what_if" && mode === "ai_video"
                ? () => void start(plan, true)
                : undefined
            }
          />
        ) : (
          <div className="animate-fade-up rounded-3xl bg-surface p-3 ring-1 ring-inset ring-white/[0.06] transition-shadow focus-within:ring-accent/40 sm:p-4">
            <textarea
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              rows={2}
              maxLength={200}
              placeholder={format === "story" ? tsc("storyPlaceholder") : t(`kinds.${kind}.placeholder`)}
              aria-label={t(format === "story" ? "premise.story" : "premise.what_if")}
              className="block w-full resize-none bg-transparent px-2 pt-1 text-base leading-relaxed text-white outline-none placeholder:text-white/30 sm:text-[17px]"
            />
            {/* The one choice that changes what gets written: a story's
                genre, a What if?'s kind. */}
            <div className="mt-3 flex flex-wrap items-center gap-1.5">
              <IdeaButton
                className="rounded-full bg-white/[0.05]"
                format={format}
                language={language}
                flavour={format === "story" ? genre : kind}
                onIdea={setTopic}
              />
              {format === "story"
                ? GENRES.map((g) => (
                    <button key={g} type="button" onClick={() => setGenre(g)} aria-pressed={genre === g} className={pill(genre === g)}>
                      {t(`genres.${g}`)}
                    </button>
                  ))
                : KINDS.map((k) => (
                    <button
                      key={k}
                      type="button"
                      onClick={() => setKind(k)}
                      aria-pressed={kind === k}
                      title={t(`kinds.${k}.hint`)}
                      className={pill(kind === k)}
                    >
                      {t(`kinds.${k}.name`)}
                    </button>
                  ))}
            </div>
            <div className="mt-3 flex flex-col gap-2 border-t border-white/[0.05] pt-3 sm:flex-row sm:items-center">
              {/* Everything else, as one line that opens. */}
              <button
                type="button"
                onClick={() => setSettingsOpen((v) => !v)}
                aria-expanded={settingsOpen}
                className="flex min-w-0 items-center gap-1.5 rounded-full px-2 py-1.5 text-left text-xs text-white/50 transition-colors hover:text-white"
              >
                <span className="truncate">
                  {[
                    styleName,
                    t(`motions.${mode}.name`),
                    LANGUAGE_OPTIONS.find((l) => l.code === language)?.label ?? language,
                    t("summary.seconds", { seconds: shape.seconds }),
                  ].join(" · ")}
                </span>
                <ChevronDown size={14} className={clsx("shrink-0 transition-transform", settingsOpen && "rotate-180")} />
              </button>
              <Button
                variant="gradient"
                onClick={() => (asksForPlan ? void askForPlan() : void start())}
                disabled={!ready}
                className="w-full sm:ml-auto sm:w-auto"
              >
                {busy || planning ? (
                  planning ? tc("planning") : t("creating")
                ) : (
                  <>
                    {asksForPlan ? tc("plan") : t("createWhatIf")}
                    {!asksForPlan && price !== undefined && (
                      <span className="flex items-center gap-1 rounded-full bg-black/15 px-2 py-0.5 text-xs">
                        <Coins size={12} />
                        {price}
                      </span>
                    )}
                    <ArrowRight size={16} />
                  </>
                )}
              </Button>
            </div>
          </div>
        )}

        {error && (
          <p className="rounded-2xl bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</p>
        )}

        {!plan && settingsOpen && (
          <div className="animate-fade-up flex flex-col gap-7 rounded-3xl bg-surface p-5 ring-1 ring-inset ring-white/[0.04] sm:p-6">
            {/* Look */}
            <div>
              <span className="mb-2.5 block text-sm font-medium text-white/70">{t("style")}</span>
              <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                {styles
                  .filter((st) => !STYLE_HIDDEN.has(st.id))
                  .map((st) => (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => setStyle(st.id)}
                      aria-pressed={style === st.id}
                      title={text(st).description}
                      className="group flex flex-col gap-1.5 text-left"
                    >
                      <span
                        className={clsx(
                          "relative block overflow-hidden rounded-xl ring-2 transition-all",
                          style === st.id ? "ring-accent" : "ring-transparent group-hover:ring-white/20"
                        )}
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={`/art-styles/${st.sample}`} alt="" loading="lazy" className="aspect-[9/16] w-full object-cover" />
                        {style === st.id && (
                          <span className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-accent">
                            <Check size={12} className="text-black" />
                          </span>
                        )}
                      </span>
                      <span className="px-0.5 text-xs font-medium text-white/75">{text(st).name}</span>
                    </button>
                  ))}
              </div>
            </div>

            {/* Motion */}
            <div>
              <span className="mb-2.5 block text-sm font-medium text-white/70">{t("motion")}</span>
              <div className={clsx("grid grid-cols-1 gap-2", format === "story" ? "sm:grid-cols-3" : "sm:grid-cols-2")}>
                {(format === "story"
                  ? (["ai_video", "puppet", "fast_hybrid"] as const)
                  : (["ai_video", "fast_hybrid"] as const)
                ).map((m) => {
                  const Icon = m === "ai_video" ? Film : m === "puppet" ? UserRound : ImageIcon;
                  const cost =
                    credits?.pricing?.[
                      m === "puppet" ? `story:puppet:${length}` : priceKey(format, m, length, planned)
                    ];
                  return (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setMode(m)}
                      aria-pressed={mode === m}
                      className={clsx(
                        "flex items-start gap-3 rounded-2xl p-3.5 text-left transition-colors",
                        mode === m ? "bg-accent/[0.12] ring-1 ring-inset ring-accent/50" : "bg-surface-raised hover:bg-surface-hover"
                      )}
                    >
                      <Icon size={16} className="mt-0.5 shrink-0 text-accent" />
                      <span className="flex-1">
                        <span className="flex items-center justify-between gap-2 text-sm font-medium">
                          {t(`motions.${m}.name`)}
                          {cost !== undefined && (
                            <span className="text-xs text-white/45">{t("credits", { count: cost })}</span>
                          )}
                        </span>
                        <span className="mt-0.5 block text-xs leading-relaxed text-white/45">{t(`motions.${m}.hint`)}</span>
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
              {/* Length */}
              <div>
                <span className="mb-2.5 block text-sm font-medium text-white/70">{t("length")}</span>
                <div className="flex gap-1.5">
                  {(["short", "medium"] as const).map((l) => (
                    <button key={l} type="button" onClick={() => setLength(l)} aria-pressed={length === l} className={pill(length === l)}>
                      {t(`lengths.${l}`, { seconds: EPISODE_SHAPE[format][l].seconds })}
                    </button>
                  ))}
                </div>
              </div>
              {/* Language */}
              <div>
                <span className="mb-2.5 block text-sm font-medium text-white/70">{t("language")}</span>
                <div className="flex flex-wrap gap-1.5">
                  {LANGUAGE_OPTIONS.filter((l) => SERIES_LANGUAGES.has(l.code)).map((l) => (
                    <button key={l.code} type="button" onClick={() => setLanguage(l.code)} aria-pressed={language === l.code} className={pill(language === l.code)}>
                      {l.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {format === "story" && (
              <div>
                <label className="mb-2.5 block text-sm font-medium text-white/70">
                  {t(genre === "outbreak" ? "setting.outbreak" : "setting.story")}{" "}
                  <span className="text-white/35">{t("optional")}</span>
                </label>
                <input
                  value={setting}
                  onChange={(e) => setSetting(e.target.value)}
                  placeholder={t(genre === "outbreak" ? "settingPlaceholder.outbreak" : "settingPlaceholder.story")}
                  maxLength={80}
                  className="w-full rounded-xl bg-surface-raised px-3.5 py-2.5 text-sm outline-none ring-1 ring-inset ring-white/[0.06] focus:ring-accent/50"
                />
              </div>
            )}

            {format === "what_if" && (
              <label className="flex cursor-pointer items-start gap-3">
                <input
                  type="checkbox"
                  checked={planned}
                  onChange={(e) => setPlanned(e.target.checked)}
                  className="mt-0.5 h-4 w-4 shrink-0 rounded accent-accent"
                />
                <span className="flex flex-col gap-1">
                  <span className="text-sm font-medium text-white/85">{tsc("storyMode.label")}</span>
                  <span className="text-xs leading-relaxed text-white/45">{tsc("storyMode.hint")}</span>
                </span>
              </label>
            )}
          </div>
        )}

        {format === "story" && !plan && (
          <p className="px-1 text-xs leading-relaxed text-white/40">
            {t("summary.shotsLine", { shots: shape.shots })} {t("summary.next")}
          </p>
        )}
      </div>
    </AppShell>
  );
}
