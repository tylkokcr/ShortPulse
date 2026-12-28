"use client";

import { Download, Loader2, Star } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { getMediaUrl, getProject, subscribeToRenderProgress } from "@/lib/api";
import { useShortPulseStore } from "@/lib/store";
import type { Project, RenderProgress, RenderStage } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Timeline } from "./Timeline";
import { RenderReport } from "./RenderReport";

const RATING_ID = "rate-this-video";

interface RenderPreviewProps {
  projectId: string;
  /** Shares the <video> element with a sibling TranscriptPanel so clicking
   * a scene can seek playback. Falls back to an internal ref when omitted. */
  videoRef?: RefObject<HTMLVideoElement | null>;
  onTimeUpdate?: (seconds: number) => void;
  /** The finished video's real length, once the browser has read it.
   *  The only measurement of it anywhere on this page — the script's
   *  total is what was asked of the model, not what the audio became. */
  onDuration?: (seconds: number) => void;
  /** Asked once the video exists: shown right under it, above the
   *  download, because below the report it was off the bottom of the
   *  column and nobody saw it (2026-12-18). */
  rating?: import("react").ReactNode;
}

/**
 * What to say to someone whose render hasn't started yet.
 *
 * Two renders run at a time and a generated one takes about five and a
 * half minutes, so a queue forms quickly and the person in it cannot see
 * any of that: the project sits at `draft`, no progress arrives because
 * no worker has picked it up, and every wait looks identical. A number
 * turns "this seems broken" into "this is busy", which is the difference
 * between closing the tab and leaving it open.
 *
 * The estimate is deliberately vague — "about 20 minutes" — because it is
 * an average over measured renders and will be out by a fifth either way.
 * A precise-looking number that slipped would be worse than a rough one
 * that holds.
 */
// Plain functions, not components, so they take the translator rather
// than reaching for a hook. The leading comma lives in the message: a
// language that puts the clause first cannot be served by gluing one on.
type Translator = (key: string, values?: Record<string, string | number>) => string;

function formatWait(seconds: number, t: Translator): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return t("queue.underMinute");
  if (minutes === 1) return t("queue.aboutMinute");
  return t("queue.aboutMinutes", { count: minutes });
}

function queueMessage(project: Project | null | undefined, t: Translator): string {
  const ahead = project?.queue_ahead;
  // Undefined means an older API or a self-hosted install with no queue
  // to ask; null means the project isn't waiting. Neither should invent
  // a position, so both fall back to what this said before.
  if (ahead === undefined || ahead === null) {
    return t("queue.waiting");
  }
  const wait = project?.queue_wait_s;
  const when = wait ? formatWait(wait, t) : "";
  if (ahead === 0) return t("queue.next", { when });
  return t("queue.ahead", { count: ahead, when });
}

/** "Transcribing: 40% · about 6 min left", in the reader's language —
 *  the server sends the numbers rather than a sentence for this step,
 *  because it is the one that can run for half an hour. */
function phaseText(
  progress: RenderProgress,
  t: ReturnType<typeof useTranslations<"app.preview">>
): string {
  const pct = Math.round((progress.phase_fraction ?? 0) * 100);
  const eta = progress.eta_s;
  const left =
    eta == null
      ? ""
      : eta < 60
        ? t("left.underMinute")
        : t("left.minutes", { count: Math.round(eta / 60) });
  const parts = [t("transcribing", { pct }), left].filter(Boolean).join(" · ");
  return eta != null && eta > 120 ? `${parts}\n${t("leaveNote")}` : parts;
}

export function RenderPreview({
  projectId,
  videoRef,
  onTimeUpdate,
  onDuration,
  rating,
}: RenderPreviewProps) {
  const t = useTranslations("app.preview");
  const { activeProject, setActiveProject, renderProgress, setRenderProgress, videoVersion } =
    useShortPulseStore();
  const internalVideoRef = useRef<HTMLVideoElement>(null);
  const resolvedVideoRef = videoRef ?? internalVideoRef;
  const [videoUrl, setVideoUrl] = useState<string | null>(null);

  useEffect(() => {
    // Progress lives in a single global slot, so anything left over from
    // the last project would be read as this one's. Clearing on mount is
    // what stops a finished video showing another render's stage.
    setRenderProgress(null);
    getProject(projectId).then(setActiveProject).catch(console.error);

    const unsubscribe = subscribeToRenderProgress(projectId, (progress) => {
      if (progress.project_id !== projectId) return;
      setRenderProgress(progress);
      if (progress.stage === "done" || progress.stage === "failed" || progress.stage === "review") {
        getProject(projectId).then(setActiveProject).catch(console.error);
      }
    });
    return unsubscribe;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const status = activeProject?.status;

  /**
   * Poll while a render is in flight.
   *
   * The WebSocket is the fast path, not a guarantee: it can be opened
   * after the stage it would have reported, dropped by a proxy, or miss
   * the final message — and when that happened the page sat on "Waiting to
   * start" or froze mid-stepper for a video that had already finished,
   * with nothing to recover it but a manual reload.
   *
   * The project row is the authority, so this asks it directly until it
   * reaches a terminal state, then stops.
   */
  useEffect(() => {
    if (status !== "rendering" && status !== "draft") return;
    const timer = window.setInterval(() => {
      getProject(projectId).then(setActiveProject).catch(() => {});
    }, 5000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, status]);

  // The video URL is signed and short-lived, so it can't be derived from
  // the project id — it has to be requested once the render is done.
  //
  // `videoVersion` is in the dependencies because status is not enough:
  // an edit and a scene re-roll both overwrite final.mp4 in place and
  // leave the project complete, so without it the player keeps showing
  // the video from before the change and the user concludes it did
  // nothing.
  useEffect(() => {
    if (activeProject?.status !== "complete") return;
    getMediaUrl(projectId).then((m) => setVideoUrl(m.url)).catch(console.error);
  }, [projectId, activeProject?.status, videoVersion]);

  const isDone = status === "complete";
  const isFailed = status === "failed" || renderProgress?.stage === "failed";

  // The stored status wins over the socket, not the other way round. A
  // project that has finished has finished, whatever the last progress
  // message happened to say — reading the socket first left the stepper
  // parked on "Visuals" under a video that was already playing.
  const timelineStage: RenderStage | undefined = isDone
    ? "done"
    : isFailed
      ? "failed"
      : status === "review"
        ? "review"
        : renderProgress?.stage;

  // Mint a fresh link rather than reusing the one the player got: a page
  // left open outlives the token, and a download that 403s looks like the
  // video is gone.
  async function download() {
    try {
      const { download_url } = await getMediaUrl(projectId);
      window.open(download_url, "_blank");
    } catch (err) {
      console.error(err);
    }
  }

  // The rating sits under the video, which on a laptop is just below the
  // fold. Brought into view once, when the video has played through (it
  // loops, so "ended" never fires: the wrap from its end to its start is
  // the end), and from the link beside "ready".
  const lastTime = useRef(0);
  const askedAfterWatching = useRef(false);
  function showRating() {
    document.getElementById(RATING_ID)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  return (
    <Card className="flex flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <span className="label">
          {isDone ? t("output") : isFailed ? t("failed") : status === "review" ? t("awaitingLabel") : t("rendering")}
        </span>
        {isDone ? (
          <span className="flex items-center gap-3">
            {rating && (
              <button
                type="button"
                onClick={showRating}
                className="flex items-center gap-1 text-[10px] text-white/50 transition-colors hover:text-accent"
              >
                <Star size={11} />
                {t("rateIt")}
              </button>
            )}
            <span className="flex items-center gap-1.5 tabular-nums text-[10px] text-live">
              <span className="h-1.5 w-1.5 bg-live" />
              {t("ready")}
            </span>
          </span>
        ) : !isFailed && renderProgress && status !== "review" ? (
          <span className="flex items-center gap-1.5 tabular-nums text-[10px] text-white/50">
            <Loader2 size={11} className="animate-spin" />
            {Math.round(renderProgress.progress_pct)}%
          </span>
        ) : null}
      </div>

      {/* Squared off and edge to edge: the video is the product, so it gets
          the full width of the panel rather than sitting inset in a
          rounded well like a thumbnail. */}
      <div data-tour="video" className="relative flex aspect-[9/16] w-full items-center justify-center overflow-hidden border border-border bg-black">
        {isDone && videoUrl ? (
          <video
            ref={resolvedVideoRef}
            src={videoUrl}
            controls
            autoPlay
            loop
            onTimeUpdate={(e) => {
              const { currentTime, duration } = e.currentTarget;
              onTimeUpdate?.(currentTime);
              if (
                rating &&
                !askedAfterWatching.current &&
                Number.isFinite(duration) &&
                lastTime.current > duration - 1.5 &&
                currentTime < 1
              ) {
                askedAfterWatching.current = true;
                showRating();
              }
              lastTime.current = currentTime;
            }}
            onLoadedMetadata={(e) => {
              // Infinity on a stream and NaN before the header is parsed;
              // neither is a length, and both would make a timeline of
              // the wrong size rather than no timeline.
              const seconds = e.currentTarget.duration;
              if (Number.isFinite(seconds) && seconds > 0) onDuration?.(seconds);
            }}
            className="h-full w-full object-contain"
          />
        ) : isFailed ? (
          <p className="p-4 text-center text-xs text-red-400">
            {renderProgress?.error ?? activeProject?.error ?? t("renderFailed")}
          </p>
        ) : (
          <p className="whitespace-pre-line p-4 text-center text-xs text-white/40">
            {isDone
              ? // Render finished, but the signed URL is still being fetched.
                // "Waiting to start" here would say the opposite of the truth.
                t("loadingVideo")
              : status === "review"
                ? // Stopped on purpose: the cast is waiting beside this.
                  t("awaitingCast")
              : renderProgress?.phase === "transcribing" && renderProgress.phase_fraction != null
                ? phaseText(renderProgress, t)
                : renderProgress?.phase && t.has(`phases.${renderProgress.phase}`)
                  ? // The server's sentence is English; the phase is said here.
                    t(`phases.${renderProgress.phase}`, renderProgress.phase_args ?? {})
                  : (renderProgress?.message ??
                // "draft" means accepted but not yet picked up by a
                // worker, which is a queue, not a stall — worth saying so
                // when renders run two at a time.
                (status === "draft" ? queueMessage(activeProject, t) : t("starting")))}
          </p>
        )}
      </div>

      {/* While it runs, the stepper is the content. Once it is done, the
          stage list has nothing left to say and the report below says it
          better, so the stepper goes away rather than sitting there fully
          lit forever. */}
      {!isDone && <Timeline currentStage={timelineStage} />}

      {isDone && (
        <>
          <div id={RATING_ID} className="scroll-mt-24">
            {rating}
          </div>
          <Button variant="secondary" onClick={download} data-tour="download">
            <Download size={16} />
            {t("download")}
          </Button>
          <RenderReport projectId={projectId} />
        </>
      )}
    </Card>
  );
}
