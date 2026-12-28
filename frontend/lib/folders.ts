"use client";

import { useCallback, useEffect, useState } from "react";
import {
  createFolder,
  deleteFolder,
  listFolders,
  moveToFolder,
  updateFolder,
  type Folder,
} from "@/lib/api";

/** The colours a folder can take, as the backend allows them
 *  (services/folders.COLORS). Kept as values, not classes: a stored key
 *  picks one of these and nothing else reaches a style. */
export const FOLDER_COLORS: Record<string, string> = {
  slate: "#94a3b8",
  red: "#f87171",
  orange: "#fb923c",
  amber: "#fbbf24",
  green: "#4ade80",
  teal: "#2dd4bf",
  blue: "#60a5fa",
  violet: "#a78bfa",
  pink: "#f472b6",
};

export const folderColor = (key: string) => FOLDER_COLORS[key] ?? FOLDER_COLORS.slate;

/** What a drag carries: the ids of the projects being filed. */
export const DRAG_TYPE = "application/x-shortpulse-projects";

/**
 * The account's folders and what can be done with them.
 *
 * `onMoved` lets the page update its own list straight away; the folder
 * counts are read back from the server after every change, since a move
 * changes two of them and a delete changes many videos.
 */
export function useFolders(onMoved?: (ids: string[], folderId: string | null) => void) {
  const [folders, setFolders] = useState<Folder[] | null>(null);

  const reload = useCallback(() => {
    listFolders()
      .then(setFolders)
      // No database (a self-hosted install) or offline: no folders, and
      // the page works as it did without them.
      .catch(() => setFolders([]));
  }, []);

  useEffect(reload, [reload]);

  const create = useCallback(
    async (name: string, color: string) => {
      const folder = await createFolder(name, color);
      setFolders((all) => [...(all ?? []), folder]);
      return folder;
    },
    []
  );

  const update = useCallback(async (id: string, patch: { name?: string; color?: string }) => {
    const folder = await updateFolder(id, patch);
    setFolders((all) => (all ?? []).map((f) => (f.id === id ? folder : f)));
  }, []);

  const remove = useCallback(
    async (id: string) => {
      await deleteFolder(id);
      setFolders((all) => (all ?? []).filter((f) => f.id !== id));
    },
    []
  );

  const move = useCallback(
    async (ids: string[], folderId: string | null) => {
      onMoved?.(ids, folderId);
      try {
        await moveToFolder(ids, folderId);
      } finally {
        reload();
      }
    },
    [onMoved, reload]
  );

  return { folders, create, update, remove, move, reload };
}
