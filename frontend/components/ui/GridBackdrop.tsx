"use client";

import clsx from "clsx";

import { PointerLight } from "@/components/ui/PointerLight";

/**
 * The drafting surface every screen sits on.
 *
 * Three copies of the same 64px rule: the flat one, a brighter one revealed
 * only under the cursor, and a third that a slow band crosses. Each is
 * masked separately, which is why they are siblings rather than one
 * element — two mask-images on one element means the second silently
 * replaces the first.
 *
 * Fixed and full-viewport, not a band at the top of the page. It used to be
 * 640px tall and stopped somewhere around the middle of the first screen,
 * which read as half a background rather than as a surface: the thing you
 * notice is the edge, not the pattern. Fading it out downward over the
 * whole viewport means there is no edge to notice — it thins until it is
 * gone, and the page below is plain.
 *
 * It stays put while the page scrolls, deliberately. A backdrop that
 * scrolls with the content reads as wallpaper being dragged past.
 *
 * Two intensities, because it now sits under two different kinds of
 * screen. `full` is the landing and the auth pages: places you look at
 * once, where the surface is part of the pitch. `ambient` is the app —
 * the same surface, quieter, behind a screen somebody is working on for
 * half an hour.
 */
export function GridBackdrop({
  intensity = "full",
}: {
  intensity?: "full" | "ambient";
}) {
  // The redesign of December 2026 dropped the drafting-paper grid: under
  // every screen it was the strongest "technical tool" signal left. Kept
  // as a no-op so its callers need not change.
  void intensity;
  return null;
}
