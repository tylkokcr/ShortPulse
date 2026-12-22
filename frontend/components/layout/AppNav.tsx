"use client";

import { useEffect, useState } from "react";
import { Clapperboard, Library, UserRound, Wand2 } from "lucide-react";
import clsx from "clsx";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { Logo } from "@/components/ui/Logo";
import { useAuth } from "@/components/auth/AuthProvider";
import { getCredits } from "@/lib/api";
import { useShortPulseStore } from "@/lib/store";
import { AccountMenu, AccountMenuBody, Avatar } from "@/components/layout/AccountMenu";

/**
 * The three places you work in. Everything else (credits, files,
 * connections, preferences) lives in the account menu: the redesign of
 * December 2026 took the app from a rail of seven links plus a block of
 * preferences on every screen to this.
 */
const PLACES = [
  { href: "/", key: "create", icon: Wand2, motion: "flick" },
  { href: "/series", key: "series", icon: Clapperboard, motion: "flick" },
  { href: "/library", key: "videos", icon: Library, motion: "lean" },
] as const;

function useHere() {
  const pathname = usePathname();
  // "/" is a prefix of everything; a project belongs to the videos.
  return (href: string) =>
    href === "/"
      ? pathname === "/"
      : pathname.startsWith(href) || (href === "/library" && pathname.startsWith("/project"));
}

/** The balance as a pill in the accent, which is also the way to top up. */
export function CreditsPill() {
  const t = useTranslations("nav");
  const { session, enabled } = useAuth();
  const { credits, setCredits } = useShortPulseStore();

  useEffect(() => {
    if (!enabled || !session) return;
    getCredits().then(setCredits).catch(() => {});
  }, [enabled, session, setCredits]);

  if (!enabled || !session || !credits?.enabled) return null;
  return (
    <Link
      href="/credits"
      data-tour="credits"
      title={t("creditsRemaining")}
      className="rounded-full bg-accent px-3 py-1.5 text-xs font-bold tabular-nums text-black transition-colors hover:bg-accent-hover"
    >
      {t("creditsCount", { count: credits.balance })}
    </Link>
  );
}

/** Top bar: logo, the three places as pills (desktop), balance, avatar. */
export function TopBar({ wide = false }: { wide?: boolean }) {
  const t = useTranslations("nav");
  const here = useHere();

  return (
    <header className="sticky top-0 z-40 bg-background/80 backdrop-blur-md">
      {/* The same width as the page under it, so the logo and the page's
          left edge line up: a wider bar left the content looking off
          centre. */}
      <div className={clsx("mx-auto flex h-16 items-center gap-6 px-5 lg:px-8", wide ? "max-w-6xl" : "max-w-5xl")}>
        <Link href="/" className="transition-opacity hover:opacity-80">
          <Logo />
        </Link>
        <nav className="hidden items-center gap-1 lg:flex">
          {PLACES.map((p) => (
            <Link
              key={p.href}
              href={p.href}
              data-tour={`nav-${p.key}`}
              aria-current={here(p.href) ? "page" : undefined}
              className={clsx(
                "rail-item flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors",
                here(p.href)
                  ? "bg-white text-black"
                  : "text-white/55 hover:bg-surface-hover hover:text-white"
              )}
            >
              <span className="rail-icon" data-motion={p.motion}>
                <p.icon size={15} />
              </span>
              {t(p.key)}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3">
          <CreditsPill />
          <div className="hidden lg:block" data-tour="account">
            <AccountMenu />
          </div>
        </div>
      </div>
    </header>
  );
}

/**
 * Below `lg`: the places and the account as tabs under the thumb, where
 * most visitors are — on a phone. "Account" opens the same menu as the
 * desktop avatar, as a sheet from the bottom.
 */
export function BottomTabs() {
  const t = useTranslations("nav");
  const here = useHere();
  const [sheet, setSheet] = useState(false);

  useEffect(() => {
    if (!sheet) return;
    const close = (e: KeyboardEvent) => e.key === "Escape" && setSheet(false);
    document.addEventListener("keydown", close);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", close);
      document.body.style.overflow = "";
    };
  }, [sheet]);

  const tab = "flex flex-1 flex-col items-center gap-1 pt-2.5 text-[11px] font-medium transition-colors";

  return (
    <>
      <nav
        className="fixed inset-x-0 bottom-0 z-40 flex bg-background/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden"
        style={{ boxShadow: "0 -1px 0 rgb(255 255 255 / 0.05)" }}
      >
        {PLACES.map((p) => (
          <Link
            key={p.href}
            href={p.href}
            data-tour={`nav-${p.key}`}
            aria-current={here(p.href) ? "page" : undefined}
            className={clsx(tab, "h-16", here(p.href) ? "text-white" : "text-white/40")}
          >
            <span className={clsx("flex h-7 w-12 items-center justify-center rounded-full transition-colors", here(p.href) && "bg-accent text-black")}>
              <p.icon size={18} />
            </span>
            {t(p.key)}
          </Link>
        ))}
        <button type="button" data-tour="account" onClick={() => setSheet(true)} className={clsx(tab, "h-16", sheet ? "text-white" : "text-white/40")}>
          <span className="flex h-7 w-12 items-center justify-center">
            <UserRound size={18} />
          </span>
          {t("account")}
        </button>
      </nav>

      {/* The account sheet. */}
      <div
        className={clsx("fixed inset-0 z-50 lg:hidden", sheet ? "" : "pointer-events-none")}
        aria-hidden={!sheet}
      >
        <div
          onClick={() => setSheet(false)}
          className={clsx("absolute inset-0 bg-black/60 transition-opacity duration-200", sheet ? "opacity-100" : "opacity-0")}
        />
        <div
          role="dialog"
          aria-label={t("account")}
          className={clsx(
            "absolute inset-x-0 bottom-0 rounded-t-3xl bg-surface p-3 pb-[calc(env(safe-area-inset-bottom)+12px)] transition-transform duration-300 ease-out",
            sheet ? "translate-y-0" : "translate-y-full"
          )}
        >
          <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-white/15" />
          <AccountMenuBody onNavigate={() => setSheet(false)} />
        </div>
      </div>
    </>
  );
}

export { Avatar };
