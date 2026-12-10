"use client";

import { useState } from "react";
import { ArrowRight, Coins, Eye } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { Button } from "@/components/ui/Button";
import { createProject, InsufficientCreditsError } from "@/lib/api";
import { useShortPulseStore } from "@/lib/store";
import { priceKey } from "@/lib/pricing";
import type { Project } from "@/lib/types";

/**
 * Under a free preview (backend services/credits.PREVIEW_*): what it was,
 * and the whole video from the same approved plan, at its price.
 */
export function FullFromPreview({ project }: { project: Project }) {
  const t = useTranslations("studio.freePreview");
  const router = useRouter();
  const credits = useShortPulseStore((s) => s.credits);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const c = project.config;
  const price = credits?.enabled
    ? credits.pricing[priceKey(c.script_format ?? "free", c.visual_mode, c.video_length, true)]
    : undefined;

  async function makeFull() {
    setBusy(true);
    setError(null);
    try {
      const created = await createProject({
        topic: c.topic,
        script_format: c.script_format,
        language: c.language,
        visual_mode: c.visual_mode,
        art_style: c.art_style,
        aspect_ratio: c.aspect_ratio,
        video_length: c.video_length,
        voice: c.voice,
        music: c.music,
        subtitles: c.subtitles,
        info_graphics: c.info_graphics,
        series_genre: c.series_genre,
        structured_story: true,
        story_plan: c.story_plan ?? null,
      });
      router.push(`/project/${created.config.id}`);
    } catch (err) {
      setError(
        err instanceof InsufficientCreditsError
          ? t("insufficient", { required: err.required, balance: err.balance })
          : err instanceof Error
            ? err.message
            : t("failed")
      );
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-2xl bg-accent/10 p-4">
      <div className="flex items-center gap-2 text-sm font-semibold text-accent">
        <Eye size={15} />
        {t("title")}
      </div>
      <p className="text-xs leading-relaxed text-white/60">{t("body")}</p>
      <Button variant="gradient" onClick={makeFull} disabled={busy} className="w-fit">
        {busy ? t("starting") : t("makeFull")}
        {!busy && price !== undefined && (
          <span className="flex items-center gap-1 rounded-full bg-black/15 px-2 py-0.5 text-xs">
            <Coins size={12} />
            {price}
          </span>
        )}
        {!busy && <ArrowRight size={15} />}
      </Button>
      {error && <p className="text-xs text-red-300">{error}</p>}
    </div>
  );
}
