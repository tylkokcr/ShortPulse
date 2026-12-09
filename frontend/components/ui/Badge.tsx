import { type HTMLAttributes } from "react";
import clsx from "clsx";

type Tone = "neutral" | "accent" | "live";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: Tone;
}

const TONE_CLASSES: Record<Tone, string> = {
  neutral: "bg-white/[0.07] text-white/65",
  accent: "bg-accent/15 text-accent",
  live: "bg-live/15 text-live",
};

export function Badge({ className, tone = "neutral", ...props }: BadgeProps) {
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
        TONE_CLASSES[tone],
        className
      )}
      {...props}
    />
  );
}
