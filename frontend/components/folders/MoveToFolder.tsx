"use client";

import { useEffect, useRef, useState } from "react";
import clsx from "clsx";
import { Check, Folder as FolderIcon, FolderInput, FolderMinus } from "lucide-react";
import { useTranslations } from "next-intl";
import type { Folder } from "@/lib/api";
import { folderColor } from "@/lib/folders";

/** The folder button on a card: a short list of the folders, and "no
 *  folder". The way to file something on a phone, where nothing drags. */
export function MoveToFolder({
  folders,
  current,
  onMove,
  className,
  down = false,
}: {
  /** Open below the button (a card's top corner) instead of above it. */
  down?: boolean;
  folders: Folder[];
  current: string | null | undefined;
  onMove: (folderId: string | null) => void;
  className?: string;
}) {
  const t = useTranslations("folders");
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const here = folders.find((f) => f.id === current);

  return (
    <div className={className}>
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpen((o) => !o);
        }}
        aria-label={t("moveTo")}
        aria-expanded={open}
        title={here ? here.name : t("moveTo")}
        className="rounded-md p-2.5 text-white/40 transition-colors hover:text-white"
      >
        {here ? (
          <FolderIcon size={13} fill={folderColor(here.color)} color={folderColor(here.color)} />
        ) : (
          <FolderInput size={13} />
        )}
      </button>
      {open && (
        <div
          className={clsx(
            "absolute right-0 z-30 flex max-h-64 flex-col overflow-y-auto rounded-2xl bg-surface-raised p-1.5 shadow-2xl ring-1 ring-inset ring-white/[0.08]",
            down ? "top-full mt-1" : "bottom-full mb-1"
          )}
          // Narrow enough to fit from a phone's left-hand card to the screen edge.
          style={{ width: 176 }}
          role="menu"
        >
          <p className="px-2.5 pb-1 pt-1.5 text-[10px] font-semibold uppercase tracking-wide text-white/35">
            {t("moveTo")}
          </p>
          {folders.length === 0 && <p className="px-2.5 py-2 text-xs text-white/45">{t("noneYet")}</p>}
          {folders.map((f) => (
            <button
              key={f.id}
              type="button"
              role="menuitem"
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                setOpen(false);
                if (f.id !== current) onMove(f.id);
              }}
              className="flex items-center gap-2 rounded-xl px-2.5 py-2 text-left text-xs text-white/80 hover:bg-white/[0.06]"
            >
              <FolderIcon size={13} fill={folderColor(f.color)} color={folderColor(f.color)} />
              <span className="min-w-0 flex-1 truncate">{f.name}</span>
              {f.id === current && <Check size={13} className="text-accent" />}
            </button>
          ))}
          {current && (
            <button
              type="button"
              role="menuitem"
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                setOpen(false);
                onMove(null);
              }}
              className="mt-1 flex items-center gap-2 rounded-xl px-2.5 py-2 text-left text-xs text-white/55 hover:bg-white/[0.06]"
            >
              <FolderMinus size={13} />
              {t("takeOut")}
            </button>
          )}
        </div>
      )}
    </div>
    </div>
  );
}
