"use client";

import { useState } from "react";
import { ArrowLeft, ArrowRight, ChevronDown, Coins, Eye, RotateCcw } from "lucide-react";
import clsx from "clsx";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/Button";
import type { StoryPlan } from "@/lib/types";

/** One colour per person, so the same person reads the same everywhere. */
const TINTS = ["bg-accent text-black", "bg-white text-black", "bg-surface-hover text-white"];

/**
 * The plan, for the owner to say yes to before anything is spent.
 *
 * What is going to be made, in their language: a title, the story in two
 * sentences (the turn and the ending behind a tap, for whoever would rather
 * be surprised), the people — whose names can be changed here — and what
 * it costs. "Make it" is the only button that spends credits.
 */
export function PlanCard({
  plan,
  onChange,
  onApprove,
  onReplan,
  onBack,
  price,
  lengthLabel,
  styleLabel,
  busy,
  replanning,
  onPreview,
}: {
  plan: StoryPlan;
  onChange: (plan: StoryPlan) => void;
  onApprove: () => void;
  onReplan: () => void;
  onBack: () => void;
  price?: number;
  lengthLabel: string;
  styleLabel: string;
  busy: boolean;
  replanning: boolean;
  /** The account's free preview of this plan, when it still has one. */
  onPreview?: () => void;
}) {
  const t = useTranslations("studio.plan");
  const [ending, setEnding] = useState(false);

  function rename(index: number, name: string) {
    const characters = plan.characters.map((c, i) => (i === index ? { ...c, name } : c));
    onChange({ ...plan, characters });
  }

  return (
    <div
      className={clsx(
        "animate-fade-up rounded-3xl bg-surface p-5 ring-1 ring-inset ring-white/[0.05] sm:p-8",
        replanning && "pointer-events-none opacity-50 transition-opacity"
      )}
    >
      <p className="text-xs font-medium text-white/45">
        {t("eyebrow")} · {lengthLabel} · {styleLabel}
      </p>
      <h2 className="mt-2 font-display text-2xl font-bold leading-tight tracking-[-0.02em] sm:text-3xl">
        {plan.title}
      </h2>
      <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-white/75">
        {plan.story.setup} {plan.story.conflict} {plan.story.rising}
      </p>
      <button
        type="button"
        onClick={() => setEnding((v) => !v)}
        className="mt-2 flex items-center gap-1 text-sm text-white/45 transition-colors hover:text-white/80"
      >
        {ending ? t("hideEnding") : t("showEnding")}
        <ChevronDown size={14} className={clsx("transition-transform", ending && "rotate-180")} />
      </button>
      {ending && (
        <p className="mt-2 max-w-2xl text-[15px] leading-relaxed text-white/60">
          {plan.story.turn} {plan.story.resolution}
        </p>
      )}

      <h3 className="mt-7 text-sm font-semibold text-white/80">{t("cast")}</h3>
      <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
        {plan.characters.map((c, i) => (
          <div key={c.id} className="flex items-start gap-3 rounded-2xl bg-surface-raised p-3.5">
            <span
              className={clsx(
                "flex h-10 w-10 shrink-0 items-center justify-center rounded-full font-display text-base font-bold",
                TINTS[i % TINTS.length]
              )}
            >
              {(c.name.trim() || "?").charAt(0).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              {/* The name is the one thing worth editing here: the story
                  is written with it, and a wrong one is the first thing
                  anyone notices. */}
              <input
                value={c.name}
                onChange={(e) => rename(i, e.target.value)}
                maxLength={30}
                aria-label={t("rename")}
                className="w-full rounded-md bg-transparent text-[15px] font-semibold outline-none ring-accent/50 focus:ring-2"
              />
              <p className="text-xs text-white/50">
                {c.role} · {t("age", { age: c.age })}
              </p>
              {c.traits.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {c.traits.slice(0, 3).map((trait) => (
                    <span key={trait} className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[11px] text-white/65">
                      {trait}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      <p className="mt-4 text-xs text-white/45">
        {t("narrator", { voice: t(`narrators.${plan.narrator}`) })}
      </p>

      <div className="mt-7 flex flex-col-reverse gap-3 sm:flex-row sm:items-center">
        <div className="flex gap-2">
          <Button variant="ghost" size="md" onClick={onBack} disabled={busy}>
            <ArrowLeft size={15} />
            {t("back")}
          </Button>
          <Button variant="secondary" size="md" onClick={onReplan} disabled={busy || replanning}>
            <RotateCcw size={15} className={clsx(replanning && "animate-spin")} />
            {t("replan")}
          </Button>
        </div>
        <Button
          variant="gradient"
          size="lg"
          onClick={onApprove}
          disabled={busy || plan.characters.some((c) => !c.name.trim())}
          className="w-full sm:ml-auto sm:w-auto"
        >
          {busy ? (
            t("starting")
          ) : (
            <>
              {t("approve")}
              {price !== undefined && (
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
      {onPreview && (
        <button
          type="button"
          onClick={onPreview}
          disabled={busy}
          className="mt-4 flex w-full items-center justify-center gap-2 rounded-2xl bg-white/[0.04] px-4 py-3 text-sm text-white/75 transition-colors hover:bg-white/[0.08] hover:text-white disabled:opacity-50 sm:w-auto sm:justify-start"
        >
          <Eye size={15} className="text-accent" />
          <span className="font-medium">{t("preview")}</span>
          <span className="text-xs text-white/45">{t("previewHint")}</span>
        </button>
      )}
    </div>
  );
}
