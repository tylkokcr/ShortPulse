"use client";

import { useCallback, useEffect, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import clsx from "clsx";
import { usePathname, useRouter } from "@/i18n/navigation";
import { LOCALE_LABELS, routing, type Locale } from "@/i18n/routing";
import { AccentSwitcher } from "@/components/ui/AccentSwitcher";
import { useShortPulseStore } from "@/lib/store";
import { PixelGuide, type GuidePose } from "./PixelGuide";

/**
 * The first-visit tour (December 2026).
 *
 * Ten of the first eleven accounts left without writing a single sentence,
 * so a guide walks in from the right, asks which language she should speak,
 * lets the visitor pick a colour, points at each part of the studio, shows
 * the credits that came with the account, mentions the invite reward, and
 * runs off. Next moves on, Skip ends it, and it is shown once per browser;
 * the account menu can bring it back (`/?tour=1`).
 *
 * The credits are the ones every account already gets at signup. The tour
 * shows them; it does not add any, so nobody who skipped it is short.
 *
 * The other pages have short tours of their own (`tour` prop), shown the
 * first time each is opened: a finished video's page, Formats, the
 * connections, the planner, the library. Skipping any tour, the studio's
 * included, turns all of the page tours off; the account menu's "show the
 * tour" brings back the one for the page it is opened on.
 */

const DONE_KEY = "sp-tour";
/** Dispatched on window to start the tour over. */
export const TOUR_EVENT = "sp-tour:start";
const STEP_KEY = "sp-tour-step";
/** Set by Skip: no more page tours in this browser. */
const OFF_KEY = "sp-tour-off";

// From backend services/referrals.py: credits per friend whose first video
// finishes, and how many friends pay.
const INVITE_REWARD = 10;
const INVITE_CAP = 5;

type Step = {
  id: string;
  /** `data-tour` of what to highlight; the first one that is on screen. */
  target?: string;
  pose: GuidePose;
  /** Left out when its target is not on the page (a panel that only some
   *  videos have). */
  optional?: boolean;
};

export type TourId = "studio" | "project" | "series" | "connections" | "planner" | "library";

const STUDIO: Step[] = [
  { id: "hello", pose: "wave" },
  { id: "theme", pose: "talk" },
  { id: "write", target: "composer", pose: "point" },
  { id: "idea", target: "idea", pose: "point" },
  { id: "upload", target: "tab-upload", pose: "point" },
  { id: "beat", target: "tab-beat", pose: "point" },
  { id: "formats", target: "nav-series", pose: "point" },
  { id: "videos", target: "nav-videos", pose: "point" },
  { id: "credits", target: "credits", pose: "point" },
  { id: "invite", target: "account", pose: "talk" },
  { id: "bye", pose: "wave" },
];

const TOURS: Record<TourId, Step[]> = {
  studio: STUDIO,
  // Shown when a video finishes: everything that can be done with it.
  project: [
    { id: "ready", target: "video", pose: "wave" },
    { id: "download", target: "download", pose: "point" },
    { id: "edit", target: "tab-edit", pose: "point" },
    { id: "scenes", target: "tab-scenes", pose: "point", optional: true },
    { id: "publish", target: "publish", pose: "point", optional: true },
    { id: "bye", pose: "wave" },
  ],
  series: [
    { id: "formats", target: "formats", pose: "point" },
    { id: "mine", target: "my-series", pose: "point" },
  ],
  connections: [
    { id: "connect", target: "accounts", pose: "point" },
    { id: "planner", target: "planner-link", pose: "point" },
  ],
  planner: [{ id: "hello", pose: "talk" }],
  library: [{ id: "hello", pose: "talk" }],
};

const doneKey = (tour: TourId) => (tour === "studio" ? DONE_KEY : `${DONE_KEY}:${tour}`);

/** The tour on screen now, so the account menu restarts that one. */
let mountedTour: TourId | null = null;

function remember(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Private mode: the tour just shows again next time.
  }
}

function recall(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

/** Forget that the tour was seen and start it (used by the account menu).
 *  True when this page has a tour and it started; false means there is
 *  none here, and the studio's will play when the studio opens. */
export function restartTour(): boolean {
  remember(OFF_KEY, null);
  remember(STEP_KEY, null);
  remember(doneKey(mountedTour ?? "studio"), null);
  if (!mountedTour) return false;
  window.dispatchEvent(new Event(TOUR_EVENT));
  return true;
}

/** The first element with this `data-tour` that is actually on screen. */
function findTarget(name: string | undefined): HTMLElement | null {
  if (!name) return null;
  for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return el;
  }
  return null;
}

function useReducedMotion() {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(query.matches);
    const change = () => setReduced(query.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  return reduced;
}

function useIsPhone() {
  const [phone, setPhone] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 1023px)");
    setPhone(query.matches);
    const change = () => setPhone(query.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  return phone;
}

type Phase = "off" | "enter" | "steady" | "leave";

export function Tour({ tour = "studio", omit = [] }: { tour?: TourId; omit?: string[] }) {
  const t = useTranslations("guide");
  const locale = useLocale() as Locale;
  const pathname = usePathname();
  const router = useRouter();
  const credits = useShortPulseStore((s) => s.credits);
  const reduced = useReducedMotion();
  const phone = useIsPhone();

  const [phase, setPhase] = useState<Phase>("off");
  const [index, setIndex] = useState(0);
  const [shown, setShown] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [viewport, setViewport] = useState(800);
  // The pointer is resting on "Skip": she sits down and tears up, and
  // gets back up when it moves away.
  const [sad, setSad] = useState(false);
  // The steps this page can show: fixed for the studio; for a page tour,
  // decided when it starts, by what is on the page then.
  const [steps, setSteps] = useState<Step[]>(TOURS[tour]);
  const omitted = omit.join(",");

  const STEPS = steps;
  const step = STEPS[Math.min(index, STEPS.length - 1)];
  const text = t(tour === "studio" ? `steps.${step.id}` : `tours.${tour}.${step.id}`, {
    count: credits?.balance ?? 50,
    reward: INVITE_REWARD,
    cap: INVITE_CAP,
  });
  const typing = shown < text.length;

  // Start: on a first visit, after a language change mid-tour, or when the
  // account menu asked for it again.
  const choose = useCallback(() => {
    const skip = new Set(omitted ? omitted.split(",") : []);
    const chosen = TOURS[tour].filter(
      (s) => !skip.has(s.id) && (!s.optional || findTarget(s.target) !== null)
    );
    if (chosen.length > 0) setSteps(chosen);
    return chosen;
  }, [tour, omitted]);

  useEffect(() => {
    mountedTour = tour;
    return () => {
      if (mountedTour === tour) mountedTour = null;
    };
  }, [tour]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const asked = tour === "studio" && params.get("tour") === "1";
    if (asked) {
      params.delete("tour");
      const query = params.toString();
      window.history.replaceState(null, "", window.location.pathname + (query ? `?${query}` : ""));
      remember(DONE_KEY, null);
      remember(STEP_KEY, null);
      remember(OFF_KEY, null);
    }
    if (recall(doneKey(tour)) === "done") return;
    // Skipped somewhere: the page tours stay away. The studio's own tour
    // was marked done by the same skip, so it does not come back either.
    if (tour !== "studio" && recall(OFF_KEY) === "1") return;
    const saved = tour === "studio" ? Number(recall(STEP_KEY) ?? "0") : 0;
    const start = Number.isInteger(saved) && saved > 0 && saved < STUDIO.length ? saved : 0;
    // Let the page settle first, so the first highlight lands on
    // something that has finished moving.
    const timer = setTimeout(() => {
      if (choose().length === 0) return;
      setIndex(start);
      setPhase(start > 0 ? "steady" : "enter");
    }, 900);
    return () => clearTimeout(timer);
  }, [tour, choose]);

  // The account menu's "show the tour again", when the studio is already
  // on screen and this component will not mount afresh.
  useEffect(() => {
    const start = () => {
      remember(doneKey(tour), null);
      remember(STEP_KEY, null);
      if (choose().length === 0) return;
      setIndex(0);
      setPhase("enter");
    };
    window.addEventListener(TOUR_EVENT, start);
    return () => window.removeEventListener(TOUR_EVENT, start);
  }, [tour, choose]);

  // Walking in from the right, then the first line.
  useEffect(() => {
    if (phase !== "enter") return;
    const timer = setTimeout(() => setPhase("steady"), reduced ? 0 : 1100);
    return () => clearTimeout(timer);
  }, [phase, reduced]);

  // The words appear as she says them.
  useEffect(() => {
    if (phase !== "steady") return;
    if (reduced) {
      setShown(text.length);
      return;
    }
    setShown(0);
    const timer = setInterval(() => {
      setShown((n) => {
        if (n >= text.length) {
          clearInterval(timer);
          return n;
        }
        return n + 2;
      });
    }, 28);
    return () => clearInterval(timer);
  }, [phase, index, text, reduced]);

  // Keep the highlight on its target while the page scrolls or resizes.
  useEffect(() => {
    if (phase === "off") return;
    const el = findTarget(step.target);
    if (el) {
      // On a phone the bubble fills the lower half, so the target goes to
      // the top, clear of the sticky bar; on a desktop, the middle.
      el.style.scrollMarginTop = "88px";
      el.scrollIntoView({ block: phone ? "start" : "center", behavior: reduced ? "auto" : "smooth" });
    }
    const measure = () => {
      setRect(findTarget(step.target)?.getBoundingClientRect() ?? null);
      setViewport(window.innerHeight);
    };
    measure();
    const timer = setInterval(measure, 250);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      clearInterval(timer);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [phase, step.target, reduced, phone]);

  const finish = useCallback(
    (skipped = false) => {
      remember(doneKey(tour), "done");
      remember(STEP_KEY, null);
      if (skipped) remember(OFF_KEY, "1");
      setPhase("leave");
      setTimeout(() => setPhase("off"), reduced ? 0 : 1300);
    },
    [reduced, tour]
  );

  const next = useCallback(() => {
    if (typing) {
      setShown(text.length);
      return;
    }
    if (index >= STEPS.length - 1) {
      finish();
      return;
    }
    if (tour === "studio") remember(STEP_KEY, String(index + 1));
    setIndex(index + 1);
  }, [typing, text.length, index, finish, tour, STEPS.length]);

  const back = useCallback(() => {
    if (index === 0) return;
    if (tour === "studio") remember(STEP_KEY, String(index - 1));
    setIndex(index - 1);
  }, [index, tour]);

  // Keyboard: → / Enter for next, ← for back, Esc to skip.
  useEffect(() => {
    if (phase !== "steady") return;
    const key = (e: KeyboardEvent) => {
      const typingInField =
        e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
      if (typingInField) return;
      if (e.key === "Escape") finish(true);
      else if (e.key === "ArrowRight" || e.key === "Enter") next();
      else if (e.key === "ArrowLeft") back();
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [phase, next, back, finish]);

  function chooseLanguage(next: Locale) {
    // The page reloads its messages in the new language; the tour picks up
    // at the theme step when it mounts again.
    remember(STEP_KEY, "1");
    if (next === locale) {
      setIndex(1);
      return;
    }
    router.replace(pathname, { locale: next });
  }

  if (phase === "off") return null;

  const scale = phone ? 3 : 5;
  const pose: GuidePose =
    phase === "enter" || phase === "leave" ? "run" : sad ? "sad" : step.pose;
  const pad = 8;
  // On a phone the bubble sits above the guide and covers the lower half.
  // When what it points at is down there too, the bubble moves to the top.
  const bubbleOnTop = phone && rect !== null && rect.bottom > viewport - 420;

  return (
    <div className="pointer-events-none fixed inset-0 z-[60]" role="dialog" aria-modal="false" aria-label={t("label")}>
      {/* The dimmed page, with a hole where the step is pointing. */}
      {phase === "steady" &&
        (rect ? (
          <div
            className="absolute rounded-2xl transition-all duration-300 ease-out"
            style={{
              left: rect.left - pad,
              top: rect.top - pad,
              width: rect.width + pad * 2,
              height: rect.height + pad * 2,
              // The accent ring and the dimmed page in one shadow: a
              // Tailwind ring is a box-shadow too, and this one replaced it.
              boxShadow: "0 0 0 2px rgb(var(--accent)), 0 0 0 9999px rgb(0 0 0 / 0.55)",
            }}
          />
        ) : (
          <div className="absolute inset-0 bg-black/55 transition-opacity duration-300" />
        ))}

      {/* The guide, bottom right, above the phone's tab bar. */}
      <div
        className={clsx(
          "absolute right-3 lg:right-8",
          phone ? "bottom-[76px]" : "bottom-6",
          !reduced && "transition-transform ease-in-out",
          phase === "leave" ? "duration-[1200ms]" : "duration-[1000ms]"
        )}
        style={{
          transform: phase === "leave" ? "translateX(140vw)" : "translateX(0)",
          animation: phase === "enter" && !reduced ? "guide-enter 1000ms ease-out both" : undefined,
        }}
      >
        <PixelGuide pose={pose} speaking={typing && !sad} scale={scale} />
      </div>

      {/* What she says. */}
      {phase === "steady" && (
        <div
          className={clsx(
            "pointer-events-auto absolute animate-fade-up rounded-3xl bg-surface p-4 shadow-2xl ring-1 ring-inset ring-white/[0.08]",
            phone ? "inset-x-3" : "right-[208px] w-[360px]"
          )}
          style={
            !phone
              ? { bottom: 40 }
              : bubbleOnTop
                ? { top: 72 }
                : { bottom: 76 + 33 * scale + 8 }
          }
          aria-live="polite"
        >
          <p className="text-[11px] font-semibold uppercase tracking-wide text-accent">{t("name")}</p>
          <p className="mt-1 min-h-[3.5em] text-[15px] leading-relaxed text-white/90">
            {text.slice(0, shown)}
            {typing && <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-white/60 align-middle" />}
          </p>

          {tour === "studio" && step.id === "hello" && !typing && (
            <div className="mt-3 grid grid-cols-2 gap-2">
              {routing.locales.map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => chooseLanguage(option)}
                  className={clsx(
                    "rounded-2xl px-3 py-2 text-sm font-medium transition-colors",
                    option === locale
                      ? "bg-accent text-black"
                      : "bg-white/[0.06] text-white/75 hover:bg-white/[0.1] hover:text-white"
                  )}
                >
                  {LOCALE_LABELS[option]}
                </button>
              ))}
            </div>
          )}

          {tour === "studio" && step.id === "theme" && !typing && (
            <div className="mt-3 flex items-center gap-3 rounded-2xl bg-white/[0.04] px-3 py-2.5">
              <span className="text-xs text-white/50">{t("themeLabel")}</span>
              <AccentSwitcher className="gap-2" />
            </div>
          )}

          <div className="mt-4 flex items-center gap-2">
            {index < STEPS.length - 1 && (
              <button
                type="button"
                onClick={() => {
                  setSad(false);
                  finish(true);
                }}
                onMouseEnter={() => setSad(true)}
                onMouseLeave={() => setSad(false)}
                onFocus={() => setSad(true)}
                onBlur={() => setSad(false)}
                className="rounded-full px-2 py-1 text-xs text-white/40 hover:text-white/70"
              >
                {t("skip")}
              </button>
            )}
            <span className="ml-auto text-[11px] tabular-nums text-white/30">
              {STEPS.length > 1 && `${index + 1}/${STEPS.length}`}
            </span>
            {index > 0 && index < STEPS.length - 1 && (
              <button
                type="button"
                onClick={back}
                className="rounded-full px-3 py-1.5 text-xs font-medium text-white/55 hover:text-white"
              >
                {t("back")}
              </button>
            )}
            <button
              type="button"
              onClick={() => next()}
              className="rounded-full bg-accent px-4 py-1.5 text-sm font-semibold text-black transition-colors hover:bg-accent-hover"
            >
              {index < STEPS.length - 1 ? t("next") : step.id === "bye" ? t("finish") : t("gotIt")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
