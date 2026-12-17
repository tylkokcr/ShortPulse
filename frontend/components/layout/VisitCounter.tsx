"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { useLocale } from "next-intl";
import { pageview } from "@/lib/analytics";

/** Counts each page a visitor opens (lib/analytics). Renders nothing. */
export function VisitCounter() {
  const path = usePathname();
  const locale = useLocale();
  useEffect(() => {
    if (path) pageview(path, locale);
  }, [path, locale]);
  return null;
}
