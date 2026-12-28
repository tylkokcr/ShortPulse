"use client";

import { useEffect, useRef, useState } from "react";
import { CalendarClock, Coins, Compass, FolderOpen, Github, LogOut, Share2 } from "lucide-react";
import clsx from "clsx";
import { useTranslations } from "next-intl";
import { restartTour } from "@/components/tour/Tour";
import { Link } from "@/i18n/navigation";
import { AccentSwitcher } from "@/components/ui/AccentSwitcher";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { useAuth } from "@/components/auth/AuthProvider";
import { usePublishes } from "@/lib/usePublishes";

const REPO_URL = "https://github.com/tylkokcr/ShortPulse";

/** A string out of Supabase's untyped user metadata, or nothing. */
function metaString(meta: Record<string, unknown> | undefined, key: string): string | null {
  const value = meta?.[key];
  return typeof value === "string" && value.trim() ? value : null;
}

/** Who is signed in, as a picture or the first letter of their address. */
export function Avatar({ size = 32 }: { size?: number }) {
  const { session } = useAuth();
  const [failed, setFailed] = useState(false);
  const meta = session?.user.user_metadata;
  const picture = metaString(meta, "avatar_url") ?? metaString(meta, "picture");
  const initial = (metaString(meta, "full_name") ?? session?.user.email ?? "?").trim().charAt(0).toUpperCase();
  if (picture && !failed) {
    return (
      // A small avatar from Google's CDN: the optimiser would add a round
      // trip to resize what is already tiny.
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={picture}
        alt=""
        width={size}
        height={size}
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
        className="shrink-0 rounded-full object-cover"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <span
      aria-hidden
      className="flex shrink-0 items-center justify-center rounded-full bg-accent text-sm font-bold text-black"
      style={{ width: size, height: size }}
    >
      {initial}
    </span>
  );
}

/**
 * Everything that is not one of the three places you work in: credits,
 * files, connections, language, the accent colour, the source, signing out.
 * Behind the avatar on a desktop, behind "Account" on a phone — the
 * preferences used to sit on screen all the time, which is part of what
 * made every page look busy.
 */
export function AccountMenuBody({ onNavigate }: { onNavigate?: () => void }) {
  const t = useTranslations("nav");
  const { session, signOut } = useAuth();
  const publishes = usePublishes();
  const meta = session?.user.user_metadata;
  const name = metaString(meta, "full_name") ?? metaString(meta, "name");
  const row =
    "flex items-center gap-3 rounded-xl px-3 py-3 text-sm text-white/80 transition-colors hover:bg-surface-hover hover:text-white";

  return (
    <div className="flex flex-col gap-1">
      {session && (
        <div className="flex items-center gap-3 px-3 pb-3 pt-1">
          <Avatar size={40} />
          <div className="min-w-0">
            {name && <div className="truncate text-sm font-semibold">{name}</div>}
            <div className="truncate text-xs text-white/45">{session.user.email}</div>
          </div>
        </div>
      )}
      <Link href="/credits" className={row} onClick={onNavigate}>
        <Coins size={17} className="text-white/50" />
        {t("credits")}
      </Link>
      <Link href="/files" className={row} onClick={onNavigate}>
        <FolderOpen size={17} className="text-white/50" />
        {t("files")}
      </Link>
      {publishes && (
        <Link href="/connections" className={row} onClick={onNavigate}>
          <Share2 size={17} className="text-white/50" />
          {t("connections")}
        </Link>
      )}
      {publishes && (
        <Link href="/planner" className={row} onClick={onNavigate}>
          <CalendarClock size={17} className="text-white/50" />
          {t("planner")}
        </Link>
      )}
      <Link
        href="/"
        className={row}
        onClick={(e) => {
          // This page's own tour, when it has one; the studio's otherwise.
          if (restartTour()) e.preventDefault();
          onNavigate?.();
        }}
      >
        <Compass size={17} className="text-white/50" />
        {t("tour")}
      </Link>
      <div className="mt-2 flex items-center justify-between rounded-xl bg-surface-raised px-3 py-3">
        <span className="text-sm text-white/60">{t("language")}</span>
        <LanguageSwitcher compact />
      </div>
      <div className="flex items-center justify-between rounded-xl bg-surface-raised px-3 py-3">
        <span className="text-sm text-white/60">{t("accent")}</span>
        <AccentSwitcher className="gap-2" />
      </div>
      <div className="mt-2 flex items-center justify-between px-3">
        <a
          href={REPO_URL}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-1.5 py-2 text-xs text-white/40 hover:text-white/70"
        >
          <Github size={13} />
          {t("source")}
        </a>
        {session && (
          <button
            type="button"
            onClick={() => {
              onNavigate?.();
              signOut();
            }}
            className="flex items-center gap-1.5 py-2 text-xs text-white/50 hover:text-white"
          >
            <LogOut size={13} />
            {t("signOut")}
          </button>
        )}
      </div>
    </div>
  );
}

/** The avatar button and the menu it opens, for the desktop top bar. */
export function AccountMenu() {
  const t = useTranslations("nav");
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={t("account")}
        className="flex rounded-full ring-2 ring-transparent transition hover:ring-white/15"
      >
        <Avatar />
      </button>
      <div
        className={clsx(
          "absolute right-0 top-12 z-50 w-80 origin-top-right rounded-2xl bg-surface p-2 shadow-2xl ring-1 ring-white/[0.06]",
          "transition duration-150",
          open ? "scale-100 opacity-100" : "pointer-events-none scale-95 opacity-0"
        )}
      >
        <AccountMenuBody onNavigate={() => setOpen(false)} />
      </div>
    </div>
  );
}
