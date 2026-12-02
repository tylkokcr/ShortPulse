import type { ScriptFormat, VideoLength, VisualMode } from "./types";

/**
 * The key a render's price is quoted under in /api/credits/packs — the
 * same table the backend charges from (services/credits.cost_for).
 * `planned`: a free or "what if?" topic planned as a story, which stock
 * footage never is.
 */
export function priceKey(
  format: ScriptFormat,
  mode: VisualMode,
  length: VideoLength,
  planned = false
): string {
  if (planned && mode !== "stock_media" && (format === "free" || format === "what_if")) {
    return `planned:${mode}:${length}`;
  }
  return `${format === "story" ? "story:" : ""}${mode}:${length}`;
}
