"use client";

import { useState } from "react";
import { Star } from "lucide-react";
import { useTranslations } from "next-intl";
import clsx from "clsx";
import { track } from "@/lib/analytics";
import type { SceneFeedback } from "@/lib/types";

/**
 * Under a finished video: how was it, 1-5, and a word if they have one.
 *
 * Replaces the two small thumbs under the player, which nobody noticed.
 * Sits inside the player's card, straight under the video and above the
 * download, so it is on screen the moment the video is; once answered it
 * says thanks and keeps the answer, so it can be changed.
 */
export function RatingCard({
  current,
  onSubmit,
}: {
  current?: SceneFeedback;
  onSubmit: (stars: number, note: string | null) => Promise<void>;
}) {
  const t = useTranslations("app.rating");
  const [stars, setStars] = useState<number>(current?.stars ?? 0);
  const [hover, setHover] = useState(0);
  const [note, setNote] = useState(current?.note ?? "");
  const [saving, setSaving] = useState(false);
  const [sent, setSent] = useState(Boolean(current?.stars));
  const [editing, setEditing] = useState(false);

  async function send() {
    if (!stars) return;
    setSaving(true);
    try {
      await onSubmit(stars, note.trim() || null);
      track("rating_sent");
      setSent(true);
      setEditing(false);
    } finally {
      setSaving(false);
    }
  }

  if (sent && !editing) {
    return (
      <div className="flex items-center gap-3 rounded-xl bg-white/[0.03] px-3 py-2.5">
        <div className="flex" aria-label={t("given", { stars })}>
          {[1, 2, 3, 4, 5].map((n) => (
            <Star key={n} size={15} className={n <= stars ? "fill-accent text-accent" : "text-white/20"} />
          ))}
        </div>
        <span className="text-xs text-white/55">{t("thanks")}</span>
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="ml-auto text-xs text-white/40 underline-offset-2 hover:text-white hover:underline"
        >
          {t("change")}
        </button>
      </div>
    );
  }

  const shown = hover || stars;
  return (
    <div className="flex flex-col gap-3 rounded-xl bg-accent/[0.06] p-3 ring-1 ring-inset ring-accent/25">
      <p className="text-sm font-semibold">{t("ask")}</p>
      <div className="flex gap-1" onMouseLeave={() => setHover(0)} role="radiogroup" aria-label={t("ask")}>
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={stars === n}
            aria-label={t("starLabel", { n })}
            onMouseEnter={() => setHover(n)}
            onClick={() => setStars(n)}
            className="rounded-md p-1 transition-transform hover:scale-110"
          >
            <Star
              size={26}
              className={clsx(
                "transition-colors",
                n <= shown ? "fill-accent text-accent" : "text-white/25"
              )}
            />
          </button>
        ))}
      </div>
      {stars > 0 && (
        <>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value.slice(0, 1000))}
            rows={3}
            placeholder={stars >= 4 ? t("placeholderGood") : t("placeholderBad")}
            className="w-full resize-none rounded-xl border border-border bg-background px-3 py-2 text-sm text-white outline-none placeholder:text-white/30 focus:border-border-strong"
          />
          <button
            type="button"
            onClick={send}
            disabled={saving}
            className="w-fit rounded-full bg-accent px-4 py-2 text-sm font-semibold text-black transition-colors hover:bg-accent-hover disabled:opacity-50"
          >
            {saving ? t("sending") : t("send")}
          </button>
        </>
      )}
    </div>
  );
}
