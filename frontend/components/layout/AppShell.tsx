"use client";

import clsx from "clsx";
import { BottomTabs, TopBar } from "@/components/layout/AppNav";

/**
 * The frame every signed-in screen sits in.
 *
 * Redesigned in December 2026: a top bar with the three places you work in
 * (create, formats, your videos) and an account menu, instead of a rail of
 * seven links with preferences pinned under it; on a phone the same places
 * as tabs under the thumb. No drafting grid behind it and no section label
 * above it — the page's own heading says where you are.
 *
 * The document scrolls, on every screen size: one scroll, the browser's,
 * which is what a phone expects and what lets the top bar stay sticky.
 */
export function AppShell({
  section,
  children,
  /** Widened past the default only where the content is a grid that
   *  genuinely needs it — the library's cards. Everything else takes the
   *  one width, which is the point. */
  wide = false,
  actions,
  aside,
  asideOpen = false,
  footer,
}: {
  /** A key under `nav`, not a label. The rail names these four screens
   *  from the catalogue; passing a literal here printed "Library" next to
   *  a rail reading "Kütüphane". */
  section: "studio" | "series" | "library" | "files" | "connections" | "credits" | "project";
  children: React.ReactNode;
  wide?: boolean;
  actions?: React.ReactNode;
  /** A panel beside the content rather than over it, because the
   *  studio's settings sit next to a live preview of the caption style
   *  and the aspect ratio — the two things most of those settings
   *  change, so a drawer that covered it would hide the answer to the
   *  question it was opened to ask.
   *
   *  It positions itself; what the shell does is get out of its way. */
  aside?: React.ReactNode;
  /** Whether that panel is showing, so the content can make room for it.
   *
   *  A margin rather than sizing the panel as a flex sibling. The flex
   *  version read better in the source and would not lay out: the item
   *  computed to zero width beside a `flex-1` column that had taken the
   *  whole row, and stayed at zero through an inline `width: 400px
   *  !important`. A margin is not a negotiation. */
  asideOpen?: boolean;
  /** A bar pinned under the content. Fixed to the window below `lg` as it
   *  always was, and in flow at `lg` — where the pane no longer spans the
   *  window, so a fixed bar ran under the rail on one side and under the
   *  settings panel on the other, putting the button that spends credits
   *  behind a panel. */
  footer?: React.ReactNode;
}) {
  void section;
  return (
    <div className="min-h-dvh pb-20 lg:pb-0">
      <TopBar />
      <div
        className={clsx(
          "aside:transition-[margin] aside:duration-300",
          // Only where the arithmetic works. Below `aside` the panel is a
          // sheet over the page instead.
          asideOpen && "aside:mr-[400px]"
        )}
      >
        {actions && (
          <div className="mx-auto flex w-full max-w-6xl justify-end px-5 pt-2 lg:px-8">
            <div className={clsx("flex w-full justify-end", !wide && "max-w-5xl")}>{actions}</div>
          </div>
        )}
        <main>
          {/* One outer width for every page, so the logo and the page's left
              edge stay put when moving between tabs; they jumped by 64px
              between the narrow and the wide pages. A narrow page keeps
              its narrower column, aligned to the same left edge. */}
          <div className="mx-auto w-full max-w-6xl px-5 pb-28 pt-6 lg:px-8 lg:pt-10">
            <div className={clsx(!wide && "max-w-5xl")}>{children}</div>
          </div>
        </main>

        {footer && (
          // Above the tabs on a phone; pinned to the window's foot on a
          // desktop, where the document scrolls under it.
          <div className="fixed inset-x-0 bottom-16 z-30 bg-background/90 backdrop-blur-md lg:sticky lg:bottom-0">
            {footer}
          </div>
        )}
      </div>

      {aside}
      <BottomTabs />
    </div>
  );
}
