"use client";

import { Tour } from "@/components/tour/Tour";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  ExternalLink,
  Loader2,
  Pencil,
  Trash2,
} from "lucide-react";
import clsx from "clsx";
import { useLocale, useTranslations } from "next-intl";
import { cancelPost, getMyPosts, reschedulePost } from "@/lib/api";
import type { SocialPost } from "@/lib/types";
import { PLATFORM_ICONS, PLATFORM_LABELS } from "@/lib/platforms";
import { formatPlanTime, fromLocalInput, isFutureEnough, minPlanTime, toLocalInput } from "@/lib/planTime";
import { Link } from "@/i18n/navigation";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { AppShell } from "@/components/layout/AppShell";
import { RequireAuth } from "@/components/auth/RequireAuth";

/**
 * The planner: every post waiting to go out, across all projects and
 * accounts, and what went out in the last month.
 *
 * What Buffer's queue is, inside ShortPulse. Posts are planned from a
 * project's publish panel; here they are read, moved and cancelled.
 */
export default function PlannerPage() {
  return (
    <RequireAuth>
      <Planner />
    </RequireAuth>
  );
}

const WAITING = new Set(["scheduled", "awaiting_review", "queued", "uploading"]);

function Planner() {
  const t = useTranslations("app.planner");
  const locale = useLocale();
  const [posts, setPosts] = useState<SocialPost[] | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setPosts(await getMyPosts());
    } catch {
      setUnavailable(true);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Something is on its way right now: follow it until it settles.
  const moving = (posts ?? []).some((p) => p.status === "queued" || p.status === "uploading");
  useEffect(() => {
    if (!moving) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [moving, load]);

  const upcoming = (posts ?? []).filter((p) => WAITING.has(p.status));
  const done = (posts ?? []).filter((p) => !WAITING.has(p.status)).reverse();

  // Upcoming posts grouped by day, so a week reads as a calendar.
  const days = new Map<string, SocialPost[]>();
  for (const post of upcoming) {
    const at = post.scheduled_at ? new Date(post.scheduled_at) : new Date();
    const key = new Intl.DateTimeFormat(locale, {
      weekday: "long",
      day: "numeric",
      month: "long",
    }).format(at);
    days.set(key, [...(days.get(key) ?? []), post]);
  }

  return (
    <AppShell section="connections">
      <span className="text-xs font-medium text-accent">{t("eyebrow")}</span>
      <h1 className="mt-1.5 text-[32px] font-bold leading-[1.05] sm:text-4xl">{t("title")}</h1>
      <p className="mt-2 max-w-xl text-sm leading-relaxed text-white/50">{t("intro")}</p>

      {notice && (
        <div className="mt-6 rounded-2xl bg-surface px-4 py-3 text-sm text-white/70 ring-1 ring-inset ring-white/[0.05]">
          {notice}
        </div>
      )}

      {unavailable ? (
        <Card className="mt-8 text-sm text-white/50">{t("unavailable")}</Card>
      ) : posts === null ? (
        <div className="mt-10 flex items-center gap-2 text-sm text-white/40">
          <Loader2 size={15} className="animate-spin" />
          {t("loading")}
        </div>
      ) : (
        <div className="mt-8 flex flex-col gap-8">
          <section className="flex flex-col gap-3">
            <h2 className="text-sm font-semibold text-white/70">{t("upcoming")}</h2>
            {upcoming.length === 0 ? (
              <Card className="flex flex-col items-start gap-3">
                <p className="text-sm leading-relaxed text-white/50">{t("empty")}</p>
                <Link href="/library">
                  <Button size="sm" variant="secondary">
                    <CalendarClock size={14} />
                    {t("pickVideo")}
                  </Button>
                </Link>
              </Card>
            ) : (
              [...days.entries()].map(([day, list]) => (
                <div key={day} className="flex flex-col gap-2">
                  <h3 className="text-xs font-medium uppercase tracking-wide text-white/35">{day}</h3>
                  {list.map((post) => (
                    <PlannedRow
                      key={post.id}
                      post={post}
                      onChanged={load}
                      onError={setNotice}
                    />
                  ))}
                </div>
              ))
            )}
          </section>

          {done.length > 0 && (
            <section className="flex flex-col gap-2">
              <h2 className="text-sm font-semibold text-white/70">{t("recent")}</h2>
              {done.map((post) => (
                <PlannedRow key={post.id} post={post} onChanged={load} onError={setNotice} />
              ))}
            </section>
          )}
        </div>
      )}
      <Tour tour="planner" />
    </AppShell>
  );
}

function PlannedRow({
  post,
  onChanged,
  onError,
}: {
  post: SocialPost;
  onChanged: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const t = useTranslations("app.planner");
  const locale = useLocale();
  const Icon = PLATFORM_ICONS[post.platform];
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(
    post.scheduled_at ? toLocalInput(new Date(post.scheduled_at)) : ""
  );
  const [busy, setBusy] = useState(false);

  const when = post.published_at ?? post.scheduled_at;

  async function save() {
    const iso = fromLocalInput(value);
    if (!isFutureEnough(iso)) {
      onError(t("pickFuture"));
      return;
    }
    setBusy(true);
    try {
      await reschedulePost(post.id, iso);
      setEditing(false);
      await onChanged();
    } catch (err) {
      onError(err instanceof Error ? err.message : t("errors.move"));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await cancelPost(post.id);
      await onChanged();
    } catch (err) {
      onError(err instanceof Error ? err.message : t("errors.cancel"));
      setBusy(false);
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-start gap-3">
        <Icon size={18} className="mt-0.5 shrink-0 text-white/40" />
        <div className="min-w-0 flex-1">
          <p className="line-clamp-2 text-sm font-medium">{post.title || t("untitled")}</p>
          <p className="mt-0.5 text-xs text-white/40">
            {PLATFORM_LABELS[post.platform]}
            {post.account_name ? ` · ${post.account_name}` : ""}
            {when ? ` · ${formatPlanTime(when, locale)}` : ""}
          </p>
          <Status post={post} />
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {post.project_id && (
            <Link
              href={`/project/${post.project_id}`}
              className="rounded-lg px-2 py-1 text-xs text-white/45 hover:bg-white/[0.05] hover:text-white"
            >
              {t("video")}
            </Link>
          )}
          {post.status === "scheduled" && (
            <button
              type="button"
              aria-label={t("move")}
              title={t("move")}
              onClick={() => setEditing((v) => !v)}
              className="rounded-lg p-1.5 text-white/45 hover:bg-white/[0.05] hover:text-white"
            >
              <Pencil size={14} />
            </button>
          )}
          {(post.status === "scheduled" ||
            post.status === "awaiting_review" ||
            post.status === "failed") && (
            <button
              type="button"
              aria-label={post.status === "failed" ? t("dismiss") : t("cancel")}
              title={post.status === "failed" ? t("dismiss") : t("cancel")}
              disabled={busy}
              onClick={remove}
              className="rounded-lg p-1.5 text-white/45 hover:bg-white/[0.05] hover:text-red-400 disabled:opacity-40"
            >
              {busy && !editing ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
            </button>
          )}
        </div>
      </div>
      {editing && (
        <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
          <input
            type="datetime-local"
            aria-label={t("move")}
            value={value}
            min={minPlanTime()}
            onChange={(e) => setValue(e.target.value)}
            className="min-w-0 flex-1 rounded-2xl bg-black px-3 py-2 text-sm text-white ring-1 ring-inset ring-white/[0.06] [color-scheme:dark] focus:outline-none focus:ring-accent"
          />
          <Button size="sm" variant="secondary" disabled={busy} onClick={save}>
            {busy ? <Loader2 size={13} className="animate-spin" /> : <CalendarClock size={13} />}
            {t("save")}
          </Button>
        </div>
      )}
    </Card>
  );
}

function Status({ post }: { post: SocialPost }) {
  const t = useTranslations("app.planner");
  const base = "mt-1.5 flex items-center gap-1.5 text-xs";

  switch (post.status) {
    case "scheduled":
      return (
        <p className={clsx(base, "text-white/55")}>
          <CalendarClock size={12} className="text-accent" />
          {t("status.scheduled")}
        </p>
      );
    case "awaiting_review":
      return (
        <p className={clsx(base, "text-amber-300/80")}>
          <AlertCircle size={12} />
          {t("status.review")}
        </p>
      );
    case "queued":
    case "uploading":
      return (
        <p className={clsx(base, "text-white/45")}>
          <Loader2 size={12} className="animate-spin" />
          {t("status.sending")}
        </p>
      );
    case "failed":
      return (
        <p className={clsx(base, "text-red-400")} title={post.error ?? undefined}>
          <AlertCircle size={12} className="shrink-0" />
          <span className="line-clamp-2">{post.error ?? t("status.failed")}</span>
        </p>
      );
    default:
      return (
        <p className={clsx(base, "text-white/50")}>
          <CheckCircle2 size={12} className="text-emerald-400" />
          {t("status.published")}
          {post.url && (
            <a
              href={post.url}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1 underline underline-offset-2 hover:text-white"
            >
              {t("open")}
              <ExternalLink size={11} />
            </a>
          )}
        </p>
      );
  }
}
