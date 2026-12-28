"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, BookOpen, ChevronDown, Folder, HelpCircle, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Tour } from "@/components/tour/Tour";
import { FolderBar } from "@/components/folders/FolderBar";
import { useFolders } from "@/lib/folders";
import type { Folder as UserFolder } from "@/lib/api";
import { Link } from "@/i18n/navigation";
import { listProjects } from "@/lib/api";
import { groupFolders, groupSeries, hasVideo, type FormatChoice, type Series } from "@/lib/series";
import { AppShell } from "@/components/layout/AppShell";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { Button } from "@/components/ui/Button";
import { Reveal } from "@/components/ui/Reveal";
import { FolderCard, SeriesCard } from "@/components/series/SeriesCard";

/**
 * Formats: the kinds of video with rules and a look of their own — a one-off
 * What if?, and story series made in episodes, whose cast and places carry
 * over.
 *
 * Their own place rather than more chips in the studio's format row:
 * a series is something you come back to — episode two tomorrow — and
 * what you choose when starting one (a genre, a city, a look for people
 * you will see forty times) is not what a one-off video asks.
 */
export default function SeriesPage() {
  return (
    <RequireAuth>
      <SeriesHub />
    </RequireAuth>
  );
}

// An outbreak is a story genre now, chosen in the story form.
const FORMATS: { id: FormatChoice; icon: typeof BookOpen }[] = [
  { id: "what_if", icon: HelpCircle },
  { id: "story", icon: BookOpen },
];
// One sample per studio language for each card, so nobody is shown a
// format in a language they don't read.
const SAMPLE_LOCALES = new Set(["tr", "en", "pl", "de"]);

function SeriesHub() {
  const t = useTranslations("app.series");
  const tf = useTranslations("folders");
  const locale = useLocale();
  const lang = SAMPLE_LOCALES.has(locale) ? locale : "en";
  const sample = (id: FormatChoice) =>
    id === "what_if" ? `/showcase/whatif-${lang}` : `/series/${id}-${lang}`;
  const [series, setSeries] = useState<Series[] | null>(null);

  useEffect(() => {
    listProjects()
      .then((projects) => setSeries(groupSeries(projects)))
      .catch(() => setSeries([]));
  }, []);

  // The same folders as the library: filing a series files every episode.
  const onMoved = useCallback((ids: string[], folderId: string | null) => {
    setSeries(
      (all) =>
        all?.map((s) => ({
          ...s,
          episodes: s.episodes.map((e) => (ids.includes(e.config.id) ? { ...e, folder_id: folderId } : e)),
        })) ?? null
    );
  }, []);
  const { folders, create, update, remove, move } = useFolders(onMoved);
  const [folder, setFolder] = useState<string | null>(null);
  const inFolder = folders?.some((f) => f.id === folder) ? folder : null;
  const filed = series?.filter((s) => !inFolder || s.episodes.some((e) => e.folder_id === inFolder)) ?? null;
  const filing = folders ? { folders, onMove: (ids: string[], id: string | null) => void move(ids, id) } : undefined;

  return (
    <AppShell section="series" wide>
      <div className="animate-fade-up">
        <h1 className="text-[34px] font-bold leading-[1.05] sm:text-5xl">
          {t.rich("titleRich", { mark: (chunks) => <span className="mark">{chunks}</span> })}
        </h1>
        {/* Not on a phone: there the first screen belongs to the two
            formats themselves, both whole, buttons included. */}
        <p className="mt-3 hidden max-w-2xl text-[15px] leading-relaxed text-white/50 sm:block">{t("intro")}</p>
      </div>

      {/* The sample is the pitch, so it fills the card: the words sit on
          it, and the whole card is the way in. */}
      {/* A phone: each format a row — the sample as a small vertical
          video beside its name, line and button — so both fit on the
          first screen. */}
      <div className="mt-6 flex flex-col gap-3 md:hidden" data-tour="formats">
        {FORMATS.map((format, i) => (
          <Reveal key={format.id} delay={i * 80}>
            <Link
              href={`/series/new?format=${format.id}`}
              className="flex gap-4 rounded-3xl bg-surface p-3 ring-1 ring-inset ring-white/[0.04] active:bg-surface-hover"
            >
              <video
                src={`${sample(format.id)}.mp4`}
                poster={`${sample(format.id)}.jpg`}
                muted
                loop
                autoPlay
                playsInline
                preload="metadata"
                className="aspect-[9/16] w-[34%] max-w-[130px] shrink-0 rounded-2xl bg-black object-cover"
              />
              <div className="flex min-w-0 flex-1 flex-col py-1 pr-1">
                <span className="flex items-center gap-1.5 text-xs font-medium text-white/55">
                  <format.icon size={13} className="text-accent" />
                  {t(`formats.${format.id}.name`)}
                </span>
                <p className="mt-2 font-display text-lg font-bold leading-snug tracking-[-0.01em]">
                  {t(`formats.${format.id}.short`)}
                </p>
                <span className="mt-auto flex w-fit items-center gap-1.5 rounded-full bg-accent px-4 py-2 text-sm font-semibold text-black">
                  {t(format.id === "story" ? "start" : "startWhatIf")}
                  <ArrowRight size={14} />
                </span>
              </div>
            </Link>
          </Reveal>
        ))}
      </div>

      <div className="mt-8 hidden grid-cols-2 gap-5 md:grid" data-tour="formats">
        {FORMATS.map((format, i) => (
          <Reveal key={format.id} delay={i * 80}>
            <Link
              href={`/series/new?format=${format.id}`}
              className="group relative block h-[440px] overflow-hidden rounded-3xl bg-black"
            >
              <video
                src={`${sample(format.id)}.mp4`}
                poster={`${sample(format.id)}.jpg`}
                muted
                loop
                autoPlay
                playsInline
                preload="metadata"
                className="absolute inset-0 h-full w-full object-cover transition-transform duration-700 group-hover:scale-[1.03]"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/30 to-transparent" />
              <div className="absolute inset-x-0 bottom-0 flex flex-col gap-2 p-5 sm:p-7">
                <span className="flex w-fit items-center gap-1.5 rounded-full bg-black/50 px-3 py-1 text-xs font-medium text-white/85 backdrop-blur">
                  <format.icon size={13} />
                  {t(`formats.${format.id}.name`)}
                </span>
                <p className="max-w-md font-display text-xl font-bold leading-snug tracking-[-0.01em] sm:text-2xl">
                  {t(`formats.${format.id}.short`)}
                </p>
                <span className="mt-2 flex w-fit items-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-black transition-colors group-hover:bg-accent-hover">
                  {t(format.id === "story" ? "start" : "startWhatIf")}
                  <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" />
                </span>
              </div>
            </Link>
          </Reveal>
        ))}
      </div>

      <h2 className="mt-14 font-display text-2xl font-bold tracking-[-0.02em]" data-tour="my-series">
        {t("mine")}
      </h2>
      {series === null ? (
        <p className="mt-4 text-sm text-white/40">{t("loading")}</p>
      ) : series.length === 0 ? (
        <div className="mt-5 flex flex-col items-start gap-3 rounded-3xl bg-surface p-6">
          <p className="text-sm text-white/50">{t("none")}</p>
          <Link href="/series/new?format=story">
            <Button variant="secondary">
              <Plus size={15} />
              {t("startFirst")}
            </Button>
          </Link>
        </div>
      ) : (
        <>
          {folders && (
            <FolderBar
              folders={folders}
              selected={inFolder}
              onSelect={setFolder}
              onCreate={create}
              onUpdate={update}
              onDelete={remove}
              onDrop={(ids, id) => void move(ids, id)}
              allLabel={tf("allSeries")}
              countOf={(f) => series.filter((s) => s.episodes.some((e) => e.folder_id === f.id)).length}
            />
          )}
          {filed && filed.length === 0 ? (
            <p className="mt-8 max-w-sm text-sm text-white/40">{tf("emptySeries")}</p>
          ) : (
            <MySeries series={filed ?? []} filing={filing} />
          )}
        </>
      )}
      <Tour tour="series" />
    </AppShell>
  );
}

const GRID = "mt-5 grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-5";

/**
 * The account's series, tidied: series of one idea in a folder, and the
 * ones that never got a finished episode (failed, abandoned) folded away
 * at the bottom — still there, just not between the ones that worked.
 */
type Filing = { folders: UserFolder[]; onMove: (ids: string[], folderId: string | null) => void };

function MySeries({ series, filing }: { series: Series[]; filing?: Filing }) {
  const t = useTranslations("app.series");
  const [open, setOpen] = useState<string | null>(null);
  const made = series.filter(hasVideo);
  const unfinished = series.filter((s) => !hasVideo(s));
  const folders = groupFolders(made);
  const folder = folders.find((f) => f.key === open);

  if (folder) {
    return (
      <div className="animate-fade-up">
        <button
          type="button"
          onClick={() => setOpen(null)}
          className="mt-4 flex items-center gap-1.5 text-sm text-white/55 transition-colors hover:text-white"
        >
          <ArrowLeft size={14} />
          {t("allSeries")}
        </button>
        <p className="mt-3 flex items-center gap-2 text-lg font-semibold">
          <Folder size={18} className="text-accent" />
          {folder.topic}
        </p>
        <div className={GRID}>
          {folder.series.map((s, i) => (
            <Reveal key={s.id} delay={(i % 5) * 55}>
              <SeriesCard series={s} {...filing} />
            </Reveal>
          ))}
        </div>
      </div>
    );
  }

  return (
    <>
      {folders.length > 0 && (
        <div className={GRID}>
          {folders.map((f, i) => (
            <Reveal key={f.key} delay={(i % 5) * 55}>
              {f.series.length > 1 ? (
                <FolderCard folder={f} onOpen={() => setOpen(f.key)} />
              ) : (
                <SeriesCard series={f.series[0]} {...filing} />
              )}
            </Reveal>
          ))}
        </div>
      )}
      {unfinished.length > 0 && (
        <details className="group mt-10">
          <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 text-sm text-white/50 transition-colors hover:text-white">
            <ChevronDown size={15} className="transition-transform group-open:rotate-180" />
            {t("unfinished", { count: unfinished.length })}
          </summary>
          <div className={GRID}>
            {unfinished.map((s) => (
              <SeriesCard key={s.id} series={s} {...filing} />
            ))}
          </div>
        </details>
      )}
    </>
  );
}
