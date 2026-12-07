"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";
import clsx from "clsx";
import { useTranslations } from "next-intl";
import { randomIdea } from "@/lib/api";

/**
 * ✨ beside a topic box: one press, one new idea written into the box, for
 * someone who arrives without one. It replaced four fixed example topics
 * that everyone saw and that read as "pick one of ours". Each press is a
 * different idea (backend api/routes/ideas.py), and the box stays editable.
 */
export function IdeaButton({
  format,
  language,
  flavour,
  onIdea,
  className,
}: {
  format: "free" | "what_if" | "story";
  language: string;
  flavour?: string | null;
  onIdea: (topic: string) => void;
  className?: string;
}) {
  const t = useTranslations("studio.script.idea");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function press() {
    setBusy(true);
    setFailed(false);
    try {
      onIdea((await randomIdea(format, language, flavour)).topic);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={press}
      disabled={busy}
      aria-label={t("label")}
      title={failed ? t("failed") : t("label")}
      className={clsx(
        // 40px: a thumb's target on a phone, where most people arrive.
        "flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-accent transition-colors",
        "hover:bg-accent/10 disabled:opacity-60",
        failed && "text-red-400",
        className
      )}
    >
      <Sparkles size={18} className={clsx(busy && "animate-spin [animation-duration:1.2s]")} />
    </button>
  );
}
