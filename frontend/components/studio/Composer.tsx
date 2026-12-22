"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowRight, BookOpen, Check, Coins } from "lucide-react";
import clsx from "clsx";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/Button";
import { IdeaButton } from "@/components/editor/IdeaButton";
import { useShortPulseStore } from "@/lib/store";
import type { VideoLength } from "@/lib/types";

const LENGTHS: VideoLength[] = ["short", "medium", "long"];

/**
 * "What do you want to make?" — one box, and under it only the three
 * choices that change what gets planned: the ✨ idea, the length, and
 * whether it is told as a story. Everything else has a default and lives
 * behind the settings chips below the box.
 *
 * The button says what will happen: a planned story asks for a plan
 * (nothing is spent until the plan is approved); anything else is made
 * straight away and shows its price beside the button.
 */
export function Composer({
  planned,
  busy,
  price,
  onSubmit,
  below,
}: {
  /** Whether pressing the button asks for a plan rather than rendering. */
  planned: boolean;
  busy: boolean;
  price?: number;
  onSubmit: () => void;
  /** The settings chips, under the box. */
  below?: React.ReactNode;
}) {
  const t = useTranslations("studio.compose");
  const tl = useTranslations("studio.length");
  const td = useTranslations("studio.duration");
  const { draft, setDraft } = useShortPulseStore();
  const [script, setScript] = useState(draft.rawScript.trim().length > 0);
  const box = useRef<HTMLTextAreaElement>(null);

  // Grows with what is typed, up to a point, so a long idea is readable
  // without a scrollbar inside the box.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 260)}px`;
  }, [draft.topic]);

  const ready = draft.topic.trim().length > 0 && !busy;

  return (
    <div>
      <div className="rounded-3xl bg-surface p-3 ring-1 ring-inset ring-white/[0.06] transition-shadow focus-within:ring-accent/40 sm:p-4">
        <textarea
          ref={box}
          value={draft.topic}
          onChange={(e) => setDraft({ topic: e.target.value })}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && ready) onSubmit();
          }}
          rows={3}
          maxLength={2000}
          placeholder={t("placeholder")}
          aria-label={t("placeholder")}
          className="block w-full resize-none bg-transparent px-2 pt-1 text-base leading-relaxed text-white outline-none placeholder:text-white/30 sm:text-[17px]"
        />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span data-tour="idea" className="inline-flex">
            <IdeaButton
              format="free"
              language={draft.language}
              onIdea={(topic) => setDraft({ topic })}
              className="rounded-full bg-white/[0.05]"
            />
          </span>
          {/* Length as three pills rather than a panel: it is the one
              setting that changes the plan itself. */}
          <div className="flex rounded-full bg-white/[0.05] p-1">
            {LENGTHS.map((length) => (
              <button
                key={length}
                type="button"
                onClick={() => setDraft({ videoLength: length })}
                aria-pressed={draft.videoLength === length}
                title={td(length)}
                className={clsx(
                  "rounded-full px-3 py-1.5 text-xs font-medium transition-colors",
                  draft.videoLength === length ? "bg-white text-black" : "text-white/55 hover:text-white"
                )}
              >
                {tl(length)}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setDraft({ structuredStory: !draft.structuredStory })}
            aria-pressed={draft.structuredStory}
            title={t("storyHint")}
            className={clsx(
              "flex items-center gap-1.5 rounded-full px-3 py-2 text-xs font-medium transition-colors",
              draft.structuredStory ? "bg-accent/15 text-accent" : "bg-white/[0.05] text-white/55 hover:text-white"
            )}
          >
            {draft.structuredStory ? <Check size={13} /> : <BookOpen size={13} />}
            {t("story")}
          </button>
          <Button
            variant="gradient"
            onClick={onSubmit}
            disabled={!ready}
            className="mt-1 w-full sm:ml-auto sm:mt-0 sm:w-auto"
          >
            {busy ? (
              planned ? t("planning") : t("starting")
            ) : (
              <>
                {planned ? t("plan") : t("make")}
                {!planned && price !== undefined && (
                  <span className="flex items-center gap-1 rounded-full bg-black/15 px-2 py-0.5 text-xs">
                    <Coins size={12} />
                    {price}
                  </span>
                )}
                <ArrowRight size={16} />
              </>
            )}
          </Button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 px-1">
        {below}
        <button
          type="button"
          onClick={() => {
            if (script) setDraft({ rawScript: "" });
            setScript((v) => !v);
          }}
          className="rounded-full px-3 py-1.5 text-xs text-white/45 transition-colors hover:text-white/80"
        >
          {script ? t("noScript") : t("ownScript")}
        </button>
      </div>
      {script && (
        <textarea
          value={draft.rawScript}
          onChange={(e) => setDraft({ rawScript: e.target.value })}
          rows={5}
          placeholder={t("scriptPlaceholder")}
          className="animate-fade-up mt-3 block w-full resize-y rounded-2xl bg-surface p-4 text-sm leading-relaxed text-white outline-none ring-1 ring-inset ring-white/[0.06] placeholder:text-white/30 focus:ring-accent/40"
        />
      )}
    </div>
  );
}
