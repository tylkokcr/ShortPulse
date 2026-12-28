"use client";

import type { Folder as UserFolder } from "@/lib/api";
import { DRAG_TYPE } from "@/lib/folders";
import { MoveToFolder } from "@/components/folders/MoveToFolder";
import { useEffect, useState } from "react";
import { BookOpen, Biohazard, Folder, Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { getMediaUrl } from "@/lib/api";
import { seriesTitle, type Series, type SeriesFolder } from "@/lib/series";

/** The poster of a series' latest finished episode, once it is fetched. */
function usePoster(series: Series): string | null {
  const shown = [...series.episodes].reverse().find((e) => e.status === "complete");
  const id = shown?.config.id;
  const [poster, setPoster] = useState<string | null>(null);
  useEffect(() => {
    if (!id) return;
    let live = true;
    getMediaUrl(id)
      .then((m) => live && setPoster(m.poster_url ?? null))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [id]);
  return poster;
}

function Poster({ series, className = "" }: { series: Series; className?: string }) {
  const poster = usePoster(series);
  const Icon = series.format === "story" ? BookOpen : Biohazard;
  return (
    <div className={`overflow-hidden rounded-2xl bg-surface ring-1 ring-inset ring-white/[0.05] ${className}`}>
      {poster ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={poster} alt="" className="h-full w-full object-cover" />
      ) : (
        <div className="flex h-full items-center justify-center bg-gradient-to-b from-surface-raised to-background">
          <Icon size={26} className="text-white/20" />
        </div>
      )}
    </div>
  );
}

/** One series on the hub: its latest episode's poster, its name, how many
 *  episodes, and whether one is still being made. */
export function SeriesCard({
  series,
  folders,
  onMove,
}: {
  series: Series;
  /** The account's folders: a series is filed whole, every episode. */
  folders?: UserFolder[];
  onMove?: (ids: string[], folderId: string | null) => void;
}) {
  const t = useTranslations("app.series");
  const ids = series.episodes.map((e) => e.config.id);
  const filedIn = series.episodes.find((e) => e.folder_id)?.folder_id ?? null;
  const last = series.episodes.at(-1) ?? series.episodes[0];
  const working = last.status === "rendering" || last.status === "draft";
  const Icon = series.format === "story" ? BookOpen : Biohazard;

  return (
    <div
      className="relative"
      draggable={Boolean(onMove)}
      onDragStart={(e) => {
        e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(ids));
        e.dataTransfer.effectAllowed = "move";
      }}
    >
    {folders && onMove && (
      <MoveToFolder
        folders={folders}
        current={filedIn}
        onMove={(folderId) => onMove(ids, folderId)}
        className="absolute right-1 top-1 z-10 rounded-lg bg-black/55 backdrop-blur"
        down
      />
    )}
    <Link href={`/series/${series.id}`} className="group flex flex-col gap-2">
      <div className="relative aspect-[9/16]">
        <Poster series={series} className="h-full transition-opacity group-hover:opacity-90" />
        <span className="absolute left-2 top-2 rounded-md bg-black/60 px-1.5 py-0.5 text-[10px] font-medium text-white/80 backdrop-blur">
          {t("episodes", { count: series.episodes.length })}
        </span>
        {working && (
          <span className="absolute bottom-2 left-2 flex items-center gap-1 rounded-md bg-black/60 px-1.5 py-0.5 text-[10px] text-white/80 backdrop-blur">
            <Loader2 size={10} className="animate-spin" />
            {t("working")}
          </span>
        )}
      </div>
      <div className="flex items-start gap-1.5">
        <Icon size={12} className="mt-0.5 shrink-0 text-accent" />
        <span className="line-clamp-2 text-xs font-medium leading-snug">{seriesTitle(series)}</span>
      </div>
    </Link>
    </div>
  );
}

/** Several series from one idea: their posters stacked like a folder's
 *  pages, the idea, and how many. Opens on the hub itself. */
export function FolderCard({ folder, onOpen }: { folder: SeriesFolder; onOpen: () => void }) {
  const t = useTranslations("app.series");
  const [front, ...rest] = folder.series;
  const behind = rest.slice(0, 2);

  return (
    <button type="button" onClick={onOpen} className="group flex flex-col gap-2 text-left">
      <div className="relative aspect-[9/16]">
        {behind.map((s, i) => (
          <Poster
            key={s.id}
            series={s}
            className={`absolute inset-0 opacity-50 transition-transform duration-300 ${
              i === 0
                ? "translate-x-[6%] -translate-y-[3%] rotate-[4deg] group-hover:rotate-[6deg]"
                : "-translate-x-[6%] -translate-y-[2%] -rotate-[4deg] group-hover:-rotate-[6deg]"
            }`}
          />
        ))}
        <Poster series={front} className="absolute inset-0 shadow-[0_8px_24px_rgba(0,0,0,.5)]" />
        <span className="absolute left-2 top-2 flex items-center gap-1 rounded-md bg-black/60 px-1.5 py-0.5 text-[10px] font-medium text-white/80 backdrop-blur">
          <Folder size={10} />
          {t("folderCount", { count: folder.series.length })}
        </span>
      </div>
      <div className="flex items-start gap-1.5">
        <Folder size={12} className="mt-0.5 shrink-0 text-accent" />
        <span className="line-clamp-2 text-xs font-medium leading-snug">{folder.topic}</span>
      </div>
    </button>
  );
}
