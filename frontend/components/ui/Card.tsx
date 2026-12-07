import { type HTMLAttributes } from "react";
import clsx from "clsx";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  /** Lifts and brightens the border on hover — for cards that act like a
   *  single clickable/selectable unit rather than a passive container. */
  interactive?: boolean;
}

export function Card({ className, interactive, ...props }: CardProps) {
  return (
    <div
      className={clsx(
        // No border: a card is a step up in surface, the December 2026
        // redesign's whole depth model. A hairline of white at 4% keeps
        // its edge on a card that sits on another card.
        "rounded-2xl bg-surface p-5 ring-1 ring-inset ring-white/[0.04] transition-colors duration-150",
        interactive && "hover:bg-surface-hover",
        className
      )}
      {...props}
    />
  );
}
