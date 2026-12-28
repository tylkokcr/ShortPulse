"use client";

import { useState } from "react";
import clsx from "clsx";
import { Check, Folder as FolderIcon, FolderOpen, Pencil, Plus, Trash2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import type { Folder } from "@/lib/api";
import { DRAG_TYPE, FOLDER_COLORS, folderColor } from "@/lib/folders";

/**
 * The row of folders over a grid: "All", each folder with its colour and
 * how much is in it, and "New folder". A folder is also where a card is
 * dropped on a desktop. The open folder can be renamed, recoloured or
 * deleted; deleting one never deletes what is in it.
 */
export function FolderBar({
  folders,
  selected,
  onSelect,
  onCreate,
  onUpdate,
  onDelete,
  onDrop,
  allLabel,
  countOf,
}: {
  /** What a folder's number counts on this page; the server's count of
   *  videos when not given. */
  countOf?: (folder: Folder) => number;
  /** What "everything" is called on this page (all videos, all series). */
  allLabel?: string;
  folders: Folder[];
  selected: string | null;
  onSelect: (id: string | null) => void;
  onCreate: (name: string, color: string) => Promise<Folder>;
  onUpdate: (id: string, patch: { name?: string; color?: string }) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  onDrop: (ids: string[], folderId: string | null) => void;
}) {
  const t = useTranslations("folders");
  // "new", or the id of the folder being edited.
  const [editing, setEditing] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const current = folders.find((f) => f.id === selected) ?? null;

  function dropProps(id: string | null) {
    const key = id ?? "all";
    return {
      onDragOver: (e: React.DragEvent) => {
        if (!e.dataTransfer.types.includes(DRAG_TYPE)) return;
        e.preventDefault();
        setOver(key);
      },
      onDragLeave: () => setOver((o) => (o === key ? null : o)),
      onDrop: (e: React.DragEvent) => {
        setOver(null);
        const raw = e.dataTransfer.getData(DRAG_TYPE);
        if (!raw) return;
        e.preventDefault();
        onDrop(JSON.parse(raw) as string[], id);
      },
    };
  }

  const chip = (active: boolean, key: string) =>
    clsx(
      "flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-medium transition-colors",
      active ? "bg-white text-black" : "bg-white/[0.05] text-white/60 hover:text-white",
      over === key && "ring-2 ring-accent"
    );

  return (
    <div className="mt-6" data-tour="folders">
      <div className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]">
        <button type="button" onClick={() => onSelect(null)} className={chip(selected === null, "all")} {...dropProps(null)}>
          <FolderOpen size={13} />
          {allLabel ?? t("all")}
        </button>
        {folders.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => onSelect(f.id)}
            className={chip(selected === f.id, f.id)}
            {...dropProps(f.id)}
          >
            <FolderIcon size={13} fill={folderColor(f.color)} color={folderColor(f.color)} />
            <span className="max-w-[160px] truncate">{f.name}</span>
            <span className={clsx("tabular-nums", selected === f.id ? "text-black/45" : "text-white/35")}>
              {countOf ? countOf(f) : f.count}
            </span>
          </button>
        ))}
        <button
          type="button"
          onClick={() => setEditing(editing === "new" ? null : "new")}
          className="flex shrink-0 items-center gap-1 rounded-full px-3 py-2 text-xs font-medium text-white/50 ring-1 ring-inset ring-white/10 transition-colors hover:text-white"
        >
          <Plus size={13} />
          {t("new")}
        </button>
        {current && (
          <button
            type="button"
            onClick={() => setEditing(editing === current.id ? null : current.id)}
            aria-label={t("edit")}
            className="flex shrink-0 items-center rounded-full px-2.5 py-2 text-white/45 hover:text-white"
          >
            <Pencil size={13} />
          </button>
        )}
      </div>

      {editing && (
        <FolderEditor
          key={editing}
          folder={editing === "new" ? null : (folders.find((f) => f.id === editing) ?? null)}
          onCancel={() => setEditing(null)}
          onSave={async (name, color) => {
            if (editing === "new") {
              const made = await onCreate(name, color);
              onSelect(made.id);
            } else {
              await onUpdate(editing, { name, color });
            }
            setEditing(null);
          }}
          onDelete={
            editing === "new"
              ? undefined
              : async () => {
                  await onDelete(editing);
                  onSelect(null);
                  setEditing(null);
                }
          }
        />
      )}
    </div>
  );
}

function FolderEditor({
  folder,
  onSave,
  onCancel,
  onDelete,
}: {
  folder: Folder | null;
  onSave: (name: string, color: string) => Promise<void>;
  onCancel: () => void;
  onDelete?: () => Promise<void>;
}) {
  const t = useTranslations("folders");
  const [name, setName] = useState(folder?.name ?? "");
  const [color, setColor] = useState(folder?.color ?? "teal");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch {
      setError(t("failed"));
      setBusy(false);
    }
  }

  return (
    <form
      className="animate-fade-up mt-3 flex max-w-md flex-col gap-3 rounded-3xl bg-surface p-4 ring-1 ring-inset ring-white/[0.06]"
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim()) void run(() => onSave(name.trim(), color));
      }}
    >
      <input
        autoFocus
        value={name}
        maxLength={40}
        onChange={(e) => setName(e.target.value)}
        placeholder={t("namePlaceholder")}
        aria-label={t("namePlaceholder")}
        className="rounded-2xl bg-white/[0.05] px-3.5 py-2.5 text-sm outline-none ring-1 ring-inset ring-white/[0.06] focus:ring-accent/60"
      />
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={t("color")}>
        {Object.entries(FOLDER_COLORS).map(([key, hex]) => (
          <button
            key={key}
            type="button"
            role="radio"
            aria-checked={color === key}
            aria-label={key}
            onClick={() => setColor(key)}
            className={clsx(
              "flex h-7 w-7 items-center justify-center rounded-full transition-transform",
              color === key ? "scale-110 ring-2 ring-white/80 ring-offset-2 ring-offset-surface" : "hover:scale-105"
            )}
            style={{ backgroundColor: hex }}
          >
            {color === key && <Check size={14} className="text-black/70" />}
          </button>
        ))}
      </div>
      {error && <p className="text-xs text-red-400">{error}</p>}
      {confirming && <p className="text-xs text-white/55">{t("deleteHint")}</p>}
      <div className="flex items-center gap-2">
        {onDelete && (
          <button
            type="button"
            disabled={busy}
            onClick={() => (confirming ? void run(onDelete) : setConfirming(true))}
            className={clsx(
              "flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs transition-colors",
              confirming ? "bg-red-500/20 text-red-300" : "text-white/45 hover:text-red-300"
            )}
          >
            <Trash2 size={13} />
            {confirming ? t("confirmDelete") : t("delete")}
          </button>
        )}
        <button
          type="button"
          onClick={onCancel}
          className="ml-auto flex items-center gap-1 rounded-full px-3 py-1.5 text-xs text-white/55 hover:text-white"
        >
          <X size={13} />
          {t("cancel")}
        </button>
        <button
          type="submit"
          disabled={busy || !name.trim()}
          className="rounded-full bg-accent px-4 py-1.5 text-sm font-semibold text-black transition-colors hover:bg-accent-hover disabled:opacity-50"
        >
          {folder ? t("save") : t("create")}
        </button>
      </div>
    </form>
  );
}
