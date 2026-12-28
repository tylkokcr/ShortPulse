"use client";

import { use, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, ListTree, Pencil, Plus, Scissors } from "lucide-react";
import { useTranslations } from "next-intl";
import clsx from "clsx";
import { Link } from "@/i18n/navigation";
import { useShortPulseStore } from "@/lib/store";
import { Card } from "@/components/ui/Card";
import { AppShell } from "@/components/layout/AppShell";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { NextEpisode } from "@/components/series/NextEpisode";
import { RatingCard } from "@/components/render/RatingCard";
import { FullFromPreview } from "@/components/studio/FullFromPreview";
import { CastReview } from "@/components/series/CastReview";
import { RenderPreview } from "@/components/render/RenderPreview";
import { TranscriptPanel } from "@/components/render/TranscriptPanel";
import { StockCredits } from "@/components/render/StockCredits";
import { EditPanel } from "@/components/render/EditPanel";
import { PublishPanel } from "@/components/render/PublishPanel";
import { Tour } from "@/components/tour/Tour";
import { BeatEditDetails } from "@/components/render/BeatEditDetails";
import {
  getCredits,
  getProject,
  getStreamToken,
  regenerateScene,
  submitFeedback,
} from "@/lib/api";
import { InsufficientCreditsError } from "@/lib/api";
import type { Project } from "@/lib/types";

export default function ProjectPage(props: { params: Promise<{ id: string }> }) {
  // Next 15 made route params a promise. This is a client component, so it
  // unwraps with use() rather than await.
  const { id } = use(props.params);

  return (
    <RequireAuth>
      <Project id={id} />
    </RequireAuth>
  );
}

function Project({ id }: { id: string }) {
  const t = useTranslations("app.project");
  const tp = useTranslations("app.publish");
  const activeProject = useShortPulseStore((s) => s.activeProject);
  const bumpVideoVersion = useShortPulseStore((s) => s.bumpVideoVersion);
  const setActiveProject = useShortPulseStore((s) => s.setActiveProject);
  const setCredits = useShortPulseStore((s) => s.setCredits);

  const videoRef = useRef<HTMLVideoElement>(null);
  const [currentTime, setCurrentTime] = useState(0);
  // Read off the <video> once its header lands. 0 until then, which the
  // timeline reads as "fall back to the captions".
  const [videoDurationS, setVideoDurationS] = useState(0);
  const [tab, setTab] = useState<"scenes" | "edit">("scenes");

  // The store only holds a project this tab created. Arriving from the
  // library — or reloading — has to fetch it, and that is also what makes
  // the caption track available to edit.
  const [project, setProject] = useState<Project | null>(activeProject);
  useEffect(() => {
    if (activeProject?.config.id === id) {
      setProject(activeProject);
      return;
    }
    getProject(id).then(setProject).catch(() => {});
  }, [id, activeProject]);

  // Read from the fetched project rather than the store: the store only
  // holds what this tab created, so arriving from the library or reloading
  // would otherwise show "the scriptwriter is working on this" for a video
  // that finished days ago.
  const script = project?.script;

  // Which scene is being re-drawn, and what went wrong last time.
  const [regeneratingIndex, setRegeneratingIndex] = useState<number | null>(null);
  const [regenerateError, setRegenerateError] = useState<string | null>(null);

  // One signed credential for every scene frame on the page. The <img>
  // elements cannot send a header, and minting one per row would be a
  // dozen round trips for a token that is already scoped to the project.
  const [thumbToken, setThumbToken] = useState<string | null>(null);
  useEffect(() => {
    if (project?.status !== "complete") return;
    getStreamToken(id).then((t) => setThumbToken(t.token)).catch(() => setThumbToken(null));
  }, [id, project?.status]);

  // Keyed for lookup by row. Scene-level verdicts only — the one with a
  // null index is the video as a whole and belongs elsewhere.
  const verdicts = new Map<number, NonNullable<Project["feedback"]>[number]>();
  let videoVerdict: NonNullable<Project["feedback"]>[number] | undefined;
  for (const f of project?.feedback ?? []) {
    if (f.scene_index === null) videoVerdict = f;
    else verdicts.set(f.scene_index, f);
  }

  async function handleFlag(index: number, reason: string, note: string) {
    try {
      setProject(
        await submitFeedback(id, {
          scene_index: index,
          rating: "down",
          reason,
          note: note || null,
        })
      );
    } catch {
      // Deliberately quiet. A failed complaint is not worth a second
      // error on top of whatever the user was already unhappy about, and
      // the re-roll below it still works.
    }
  }

  async function handleRating(stars: number, note: string | null) {
    setProject(await submitFeedback(id, { stars, note }));
  }

  async function handleRegenerate(index: number, prompt: string, negativePrompt: string) {
    setRegeneratingIndex(index);
    setRegenerateError(null);
    try {
      const updated = await regenerateScene(id, index, {
        prompt: prompt || null,
        negative_prompt: negativePrompt,
      });
      setProject(updated);
      // final.mp4 was overwritten in place and the project is still
      // "complete", so nothing else would tell the player to re-fetch it.
      bumpVideoVersion();
      // And the balance in the header is now a credit out of date.
      getCredits().then(setCredits).catch(() => {});
    } catch (err) {
      setRegenerateError(
        err instanceof InsufficientCreditsError
          ? t("errors.insufficient", { balance: err.balance, required: err.required })
          : t("errors.regenerate")
      );
    } finally {
      setRegeneratingIndex(null);
    }
  }

  function handleSeek(seconds: number) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = seconds;
    video.play();
  }

  return (
    <AppShell section="project">
      {/* The column gap the page's own <main> used to carry. The shell
          owns padding and width; stacking is still this page's business. */}
      <div className="flex flex-col gap-6">
        {/* Back goes to the library: that is where a finished video lives
            and where someone opening one came from. It used to be the
            only link and it went to the studio, so on a phone — no rail —
            leaving a video meant starting a new one. */}
        <div className="flex items-center justify-between gap-3">
          <Link
            href="/library"
            className="flex w-fit items-center gap-1.5 text-sm text-white/50 transition-colors hover:text-white"
          >
            <ArrowLeft size={14} />
            {t("backToLibrary")}
          </Link>
          <Link
            href="/"
            className="flex items-center gap-1.5 rounded-full bg-white/[0.05] px-3 py-1.5 text-xs font-medium text-white/60 transition-colors hover:bg-white/[0.09] hover:text-white"
          >
            <Plus size={13} />
            {t("newVideo")}
          </Link>
        </div>

        {project && (
          <h1 className="animate-fade-up -mt-2 line-clamp-2 text-2xl font-bold leading-tight sm:text-3xl">
            {project.config.topic}
          </h1>
        )}

        {/* An extraction has no video of its own — it has children. The
            whole page below assumes a player and a scene list, neither of
            which exists here, so it is answered before any of it. */}
        {project?.clip_project_ids?.length ? (
          <ClipList project={project} />
        ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          {/* minmax(0, 1fr), not 1fr: a plain 1fr track will not shrink below
              its widest unbreakable child, so at 1074px — just past lg, where
              this column is narrowest — the page grew to 1224px and pushed
              the output panel off screen. min-w-0 lets the column's own
              children wrap or clip instead. */}
          <div className="animate-fade-up flex min-w-0 flex-col gap-4">
            {/* The status the player panel follows is the store's, so an
                approval goes there too — that is what starts its polling. */}
            {project?.status === "review" && (
              <CastReview
                project={project}
                onChange={(updated) => {
                  setProject(updated);
                  setActiveProject(updated);
                }}
              />
            )}
            <div className="flex w-fit gap-1">
              {([
                { id: "scenes", label: t("tabScenes"), icon: ListTree },
                { id: "edit", label: t("tabEdit"), icon: Pencil },
              ] as const).map((entry) => (
                <button
                  key={entry.id}
                  type="button"
                  data-tour={`tab-${entry.id}`}
                  onClick={() => setTab(entry.id)}
                  aria-pressed={tab === entry.id}
                  className={clsx(
                    "flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors duration-200",
                    tab === entry.id
                      ? "bg-surface-hover text-white"
                      : "text-white/45 hover:text-white/80"
                  )}
                >
                  <entry.icon size={14} />
                  {entry.label}
                </button>
              ))}
            </div>

            {tab === "scenes" && project?.config.source === "beat_edit" && project.config.beat_edit ? (
              <BeatEditDetails projectId={project.config.id} spec={project.config.beat_edit} />
            ) : tab === "scenes" ? (
              <Card className="flex flex-col gap-4 p-4">
                {!script ? (
                  <p className="text-sm text-white/40">
                    {project?.config.source === "upload"
                      ? t("uploadedNoScenes")
                      : project?.config.source === "beat_edit"
                        ? t("beatEditNoScenes")
                        : t("scriptWorking")}
                  </p>
                ) : (
                  <>
                    {regenerateError && (
                      <p className="mb-3 rounded-2xl bg-red-500/10 px-3 py-2 text-xs text-red-200">
                        {regenerateError}
                      </p>
                    )}
                    <TranscriptPanel
                      script={script}
                      currentTime={currentTime}
                      onSeek={handleSeek}
                      regenerate={{
                        canRegenerate: Boolean(project?.can_regenerate),
                        blockedReason: project?.regenerate_blocked_reason,
                        busyIndex: regeneratingIndex,
                        onRegenerate: handleRegenerate,
                      }}
                      feedback={{ verdicts, onFlag: handleFlag }}
                      projectId={id}
                      thumbToken={thumbToken}
                    />
                  </>
                )}
                {script && <StockCredits script={script} />}
              </Card>
            ) : project ? (
              <EditPanel
                project={project}
                onApplied={setProject}
                onSeek={handleSeek}
                currentTime={currentTime}
                videoDurationS={videoDurationS}
              />
            ) : (
              <Card className="text-sm text-white/40">{t("loading")}</Card>
            )}
          </div>

          {/* Kept in view beside a long scene list: a two-minute story is
              forty-odd scenes, and scrolling down to scene thirty left the
              video it was being checked against off the top of the page.
              Taller than the window (the publish panel under the player),
              it scrolls on its own. */}
          {/* First on a phone: the video is what somebody opened this page
              to see, and it sat under the whole scene list. */}
          <div className="order-first flex flex-col gap-4 lg:sticky lg:top-24 lg:order-none lg:max-h-[calc(100dvh-7rem)] lg:self-start lg:overflow-y-auto lg:pb-2 [scrollbar-width:thin]">
            <RenderPreview
              projectId={id}
              videoRef={videoRef}
              onTimeUpdate={setCurrentTime}
              onDuration={setVideoDurationS}
              rating={<RatingCard current={videoVerdict} onSubmit={handleRating} />}
            />
            {/* Only once there is a file to publish. Before that the panel
                would be offering to post a video that does not exist. */}
            {project?.status === "complete" &&
              (project.config.source_origin === "youtube" ? (
                // Made from a video fetched off YouTube: not posted through
                // our connections (backend services/link_import.py).
                <Card className="p-4 text-xs leading-relaxed text-white/50">{tp("fromYoutube")}</Card>
              ) : (
                <PublishPanel project={project} />
              ))}
            {project?.status === "complete" && project.config.preview && (
              <FullFromPreview project={project} />
            )}
            {project?.status === "complete" &&
              ((project.config.script_format === "outbreak" && project.script?.character) ||
                (project.config.script_format === "story" && project.script?.cast?.length)) && (
                <NextEpisode project={project} />
              )}
          </div>
        </div>
        )}
      </div>
      {/* Once the video is there: what can be done with it. Not on an
          extraction's page, which has clips instead of a video. */}
      {project?.status === "complete" && !project.clip_project_ids?.length && (
        <Tour
          tour="project"
          omit={[
            // Redrawing a scene needs scenes that were drawn.
            ...(project.can_regenerate ? [] : ["scenes"]),
          ]}
        />
      )}
    </AppShell>
  );
}

/**
 * What an extraction produced.
 *
 * Deliberately a list of links rather than a gallery with players in it.
 * Each clip is a full project — it has its own page with the breakdown,
 * the editor and the publish panel on it — and putting a second, lesser
 * view of the same thing here would make the real one look like a detour.
 */
function ClipList({ project }: { project: Project }) {
  const t = useTranslations("app.project");
  // Status words are the library's, so a clip mid-render reads the
  // same here as it does on its card there.
  const tl = useTranslations("app.library");
  const ids = useMemo(() => project.clip_project_ids ?? [], [project.clip_project_ids]);

  // The ids are all the parent stores, and a row reading "Clip 1" throws
  // away the thing that makes the list worth reading: the model named
  // each moment, and that name is the child's topic. Fetched rather than
  // denormalised onto the parent so a clip renamed later says so here.
  const [clips, setClips] = useState<Project[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    Promise.all(ids.map((id) => getProject(id).catch(() => null))).then((found) => {
      if (!cancelled) setClips(found.filter((p): p is Project => p !== null));
    });
    return () => {
      cancelled = true;
    };
  }, [ids]);

  return (
    <Card className="animate-fade-up flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <Scissors size={15} className="text-accent" />
        <h2 className="text-sm font-semibold">
          {t("clipsTitle", { count: ids.length })}
        </h2>
      </div>
      <p className="text-xs leading-relaxed text-white/40">
        {t("clipsIntro")}
      </p>
      <div className="flex flex-col gap-2">
        {ids.map((id, index) => {
          const clip = clips?.find((c) => c.config.id === id);
          return (
            <Link
              key={id}
              href={`/project/${id}`}
              className="group flex items-center gap-3 rounded-2xl ring-1 ring-inset ring-white/[0.07] px-4 py-3 transition-colors hover:border-accent/50 hover:bg-surface-hover"
            >
              <span className="tabular-nums text-[11px] text-white/25">{index + 1}</span>
              <span className="min-w-0 flex-1 truncate text-sm text-white/70 group-hover:text-white">
                {clip?.config.topic ?? t("clipFallback", { n: index + 1 })}
              </span>
              {/* Each clip queues separately, so this page is reachable
                  while some are still rendering. */}
              {clip && clip.status !== "complete" && (
                <span className="shrink-0 text-xs text-white/30 font-medium">
                  {tl(`status.${clip.status}`)}
                </span>
              )}
              <ArrowRight size={14} className="shrink-0 text-white/25 group-hover:text-accent" />
            </Link>
          );
        })}
      </div>
    </Card>
  );
}
