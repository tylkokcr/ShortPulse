import { VisitCounter } from "@/components/layout/VisitCounter";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Bricolage_Grotesque, Geist, JetBrains_Mono } from "next/font/google";
import "../globals.css";
import { ReferralCapture } from "@/components/referral/ReferralCapture";
import { AuthProvider } from "@/components/auth/AuthProvider";
import { ACCENT_BOOT_SCRIPT } from "@/components/ui/accentBoot";
import { SESSION_BOOT_SCRIPT } from "@/components/auth/sessionBoot";
import { TRANSLATE_GUARD_SCRIPT } from "@/components/ui/translateGuard";
import { routing } from "@/i18n/routing";
import { siteUrl } from "@/lib/siteUrl";

// Geist for everything you read, Bricolage Grotesque for the few things you
// are meant to notice (a page's headline, a marked word). The redesign of
// December 2026: Archivo with monospace caps everywhere read as a developer
// tool, and the brief was a creator's app that doesn't look generated.
// latin-ext for `ğ ş ı İ` and `ą ć ę ł ń ś ź ż` — without it the browser
// swaps a system font in for those glyphs alone, mid-word.
const geist = Geist({
  subsets: ["latin", "latin-ext"],
  variable: "--font-sans",
  display: "swap",
  weight: ["400", "500", "600", "700"],
});

const bricolage = Bricolage_Grotesque({
  subsets: ["latin", "latin-ext"],
  variable: "--font-display",
  display: "swap",
  weight: ["500", "700", "800"],
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin", "latin-ext"],
  variable: "--font-mono",
  display: "swap",
  weight: ["400", "500"],
});

const site = siteUrl();

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });

  // One canonical per language, plus the hreflang set — the blanket
  // `canonical: "/"` this replaced pointed every page at the English root,
  // which would have told Google the three translations were duplicates of
  // it and asked it to drop them.
  const path = locale === routing.defaultLocale ? "" : `/${locale}`;
  const languages = Object.fromEntries(
    routing.locales.map((l) => [l, l === routing.defaultLocale ? "/" : `/${l}`])
  );

  return {
    ...(site
      ? {
          metadataBase: new URL(site),
          alternates: {
            canonical: path || "/",
            languages: { ...languages, "x-default": "/" },
          },
        }
      : {}),
    title: t("title"),
    description: t("description"),
  };
}

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();

  // Opts the locale's pages back into static rendering, which they lose
  // by default once anything reads the request.
  setRequestLocale(locale);

  // Both scripts must come from modules without "use client" on them.
  // A client module does not export values to the server, it exports
  // references, and interpolating one into a template literal yields the
  // source of a stub that throws — which is what shipped for a while: a
  // head script that was a syntax error, so neither the accent nor the
  // session marker ever applied, with nothing in the build or the console
  // to say so. Cheap to check, and it fails the build rather than the page.
  for (const [name, script] of [
    ["ACCENT_BOOT_SCRIPT", ACCENT_BOOT_SCRIPT],
    ["SESSION_BOOT_SCRIPT", SESSION_BOOT_SCRIPT],
    ["TRANSLATE_GUARD_SCRIPT", TRANSLATE_GUARD_SCRIPT],
  ] as const) {
    if (typeof script !== "string") {
      throw new Error(`${name} did not reach the server as a string — is its module a client module?`);
    }
  }

  return (
    // suppressHydrationWarning covers exactly one attribute: the boot
    // script below writes data-accent onto this element before React
    // hydrates, so the server markup and the live DOM legitimately differ.
    // It suppresses the warning for this element's attributes only — not
    // for its children — which is why the script has to be the sole thing
    // that touches <html>. `lang` is set here on the server rather than by
    // a second script, which keeps that rule intact.
    <html
      lang={locale}
      suppressHydrationWarning
      className={`${geist.variable} ${bricolage.variable} ${jetbrainsMono.variable}`}
    >
      <head>
        {/* Applies the stored accent before the first paint. Inline and
            synchronous on purpose: anything deferred shows one frame of
            the default colour on every navigation. */}
        <script dangerouslySetInnerHTML={{ __html: `${TRANSLATE_GUARD_SCRIPT}\n${ACCENT_BOOT_SCRIPT}\n${SESSION_BOOT_SCRIPT}` }} />
      </head>
      <body className="font-sans">
        <NextIntlClientProvider>
          <AuthProvider>
            <ReferralCapture />
            <VisitCounter />
            {children}
          </AuthProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
