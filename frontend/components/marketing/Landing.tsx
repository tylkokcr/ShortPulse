"use client";

import { ArrowRight, Github } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { useSignupCredits } from "@/lib/signupCredits";
import { LANGUAGE_OPTIONS } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Reveal } from "@/components/ui/Reveal";
import { WaveFloor } from "./WaveFloor";
import { BackToTop } from "./BackToTop";
import { WordReveal } from "@/components/ui/WordReveal";
import { CountUp } from "@/components/ui/CountUp";
import { PhoneFrame } from "./PhoneFrame";
import { NewShowcase } from "@/components/marketing/NewShowcase";
import { Pricing } from "./Pricing";
import { ArtStyles } from "./ArtStyles";
import { HowItWorks } from "./HowItWorks";
import { ClipShowcase } from "@/components/marketing/ClipShowcase";
import { FeatureTour } from "./FeatureTour";
import { Faq } from "./Faq";
import { WhatIfShowcase } from "./WhatIfShowcase";
import { ProductDemo } from "./ProductDemo";
import { GUIDES } from "@/lib/guides";

const REPO_URL = "https://github.com/tylkokcr/ShortPulse";

// Fragment ids are addresses, not copy — they stay English in every
// language so a link shared from the Turkish page still opens the
// right section of the German one.
const ANCHORS = {
  // The real videos at the top of the page.
  examples: "#reel",
  howItWorks: "#how-it-works",
  pricing: "#pricing",
  faq: "#faq",
} as const;

// Numbers a visitor reads as being about *this* service, so nothing here
// may depend on how the deployment happens to be configured. "3 visual
// engines" was true of the repository and false of the site the moment
// ai_video was refused here — and this component is static, with no way
// to know. Art styles are in the code and the same everywhere.
// Only the icon and the order live here now. The number in each stat is
// still code — the language count is LANGUAGE_OPTIONS itself and a translator must not
// be able to change it, which is exactly what putting it in a catalogue
// would allow.
const STAT_VALUES = (signupCredits: number) => [
  String(LANGUAGE_OPTIONS.length), "7", String(signupCredits), "3",
];
// The studio's four languages each have their own story and What if?
// sample; anyone else is shown the English ones.
const SAMPLE_LOCALES = new Set(["tr", "en", "pl", "de"]);

// The three steps of "How it works": write, approve, share.
const STAT_KEYS = ["languages", "artStyles", "freeCredits", "steps"] as const;

export function Landing() {
  const signupCredits = useSignupCredits();
  const t = useTranslations("landing");
  const tv = useTranslations("landing.v2");
  const locale = useLocale();
  const lang = SAMPLE_LOCALES.has(locale) ? locale : "en";

  const statValues = STAT_VALUES(signupCredits);
  const reel = [
    // Made 2026-12-17 with the live service, one per language and each on
    // its own country's custom: a New Year lottery ticket, a swapped
    // Christmas present, the empty place at Wigilia, a Weihnachtsmarkt.
    { src: `/series/xmas-${lang}`, label: tv("reel.xmas") },
    { src: `/series/story-${lang}`, label: tv("reel.story") },
    { src: `/showcase/whatif-${lang}`, label: tv("reel.whatIf") },
    // The outbreak sample is a Turkish render (its captions and badges are
    // burned in), so other languages get a clip with no words in it.
    lang === "tr"
      ? { src: "/series/outbreak", label: tv("reel.series") }
      : { src: "/art-styles/toon3d", label: tv("reel.toon3d") },
    { src: "/art-styles/anime", label: tv("reel.anime") },
    { src: "/art-styles/clay", label: tv("reel.clay") },
    { src: "/art-styles/comic", label: tv("reel.comic") },
  ];

  return (
    // overflow-x-clip: the wave floor is 100vw wide, which counts the
    // scrollbar; clip trims it without making this a scroll container.
    <div className="relative min-h-screen overflow-x-clip">
      <SiteHeader
        right={
          <>
            {(["examples", "howItWorks", "pricing", "faq"] as const).map((key) => (
              <a
                key={key}
                href={ANCHORS[key]}
                className="hidden text-sm text-white/50 transition-colors hover:text-white lg:block"
              >
                {t(`nav.${key}`)}
              </a>
            ))}
            <Link href="/login">
              <Button variant="secondary" size="sm">
                {t("signIn")}
              </Button>
            </Link>
          </>
        }
      />

      {/* Hero: the promise, and a real story playing on a phone. */}
      <section className="mx-auto grid max-w-6xl gap-12 px-6 pb-16 pt-10 sm:pt-16 lg:grid-cols-[1.15fr_0.85fr] lg:items-center lg:pt-20">
        <div className="flex flex-col gap-6">
          <WordReveal className="font-display text-[42px] font-bold leading-[1.02] tracking-[-0.03em] sm:text-6xl">
            {tv.rich("headline", { mark: (chunks) => <span className="mark">{chunks}</span> })}
          </WordReveal>
          <p className="max-w-md text-lg leading-relaxed text-white/60">{tv("sub")}</p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link href="/login">
              <Button variant="gradient" size="lg">
                {t("startCreating")}
                <ArrowRight size={17} />
              </Button>
            </Link>
            <a href="#reel">
              <Button variant="ghost" size="lg">
                {tv("watch")}
              </Button>
            </a>
          </div>
          <p className="text-sm text-white/40">{tv("free", { credits: signupCredits })}</p>
          <dl className="grid grid-cols-2 gap-4 pt-4 sm:grid-cols-4">
            {STAT_KEYS.map((key, i) => (
              <div key={key} className="flex flex-col gap-1">
                <dt className="sr-only">{t(`stats.${key}`)}</dt>
                <dd className="font-display text-2xl font-bold tabular-nums text-white">
                  <CountUp value={statValues[i]} />
                </dd>
                <span className="text-xs text-white/40">{t(`stats.${key}`)}</span>
              </div>
            ))}
          </dl>
        </div>
        <div className="flex justify-center">
          <PhoneFrame
            src={`/series/story-${lang}.mp4`}
            poster={`/series/story-${lang}.jpg`}
            caption={tv("phoneCaption")}
          />
        </div>
      </section>

      {/* The real thing: what came out of it, unedited. */}
      <section id="reel" className="scroll-mt-20 py-14">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="font-display text-3xl font-bold tracking-[-0.02em] sm:text-4xl">
            {tv.rich("reelTitle", { mark: (chunks) => <span className="mark">{chunks}</span> })}
          </h2>
          <p className="mt-3 max-w-xl text-white/50">{tv("reelSub")}</p>
        </div>
        {/* Scrolls sideways under a thumb; the edge of the next video
            says there is more. Starts at the page's own left edge. */}
        <div
          className="mt-8 flex snap-x snap-mandatory gap-4 overflow-x-auto pb-4 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          style={{
            paddingInline: "max(1.5rem, calc((100vw - 72rem) / 2 + 1.5rem))",
            scrollPaddingInline: "max(1.5rem, calc((100vw - 72rem) / 2 + 1.5rem))",
          }}
        >
          {reel.map((clip, i) => (
            <Reveal key={clip.src} delay={i * 60} className="shrink-0 snap-start">
              <figure className="w-[190px] sm:w-[220px]">
                <video
                  src={`${clip.src}.mp4`}
                  poster={`${clip.src}.jpg`}
                  muted
                  loop
                  autoPlay
                  playsInline
                  preload="metadata"
                  className="aspect-[9/16] w-full rounded-3xl bg-surface object-cover"
                />
                <figcaption className="mt-2.5 px-1 text-sm font-medium text-white/70">{clip.label}</figcaption>
              </figure>
            </Reveal>
          ))}
        </div>
      </section>

      {/* The newest format, playing, straight under the hero. */}
      <Reveal>
        <WhatIfShowcase />
      </Reveal>

      {/* The whole flow, playing — before anything else is claimed. */}
      <Reveal>
        <ProductDemo />
      </Reveal>

      {/* What is new, playing — the first thing below the fold, because it
          is what someone who has seen tools like this has not seen yet. */}
      <Reveal className="scroll-mt-20" id="new">
        <NewShowcase />
      </Reveal>

      {/* Everything it does, before any one part of it in detail. */}
      <Reveal>
        <FeatureTour />
      </Reveal>

      <Reveal>
        <ClipShowcase />
      </Reveal>

      <Reveal>
        <HowItWorks />
      </Reveal>

      <Reveal>
        <ArtStyles />
      </Reveal>

      {/* Pricing */}
      <Reveal className="scroll-mt-20">
        <Pricing />
      </Reveal>

      <Reveal>
        <Faq signupCredits={signupCredits} />
      </Reveal>

      {/* Final CTA */}
      <Reveal>
        <section className="relative mx-auto max-w-3xl px-6 pb-32 pt-20 text-center">
          <WaveFloor />
          <h2 className="font-display text-3xl font-bold tracking-[-0.02em] sm:text-5xl">
            {tv.rich("ctaTitle", { mark: (chunks) => <span className="mark">{chunks}</span> })}
          </h2>
          <p className="mx-auto mt-4 max-w-md text-white/50">{tv("free", { credits: signupCredits })}</p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            <Link href="/login">
              <Button variant="gradient" size="lg">
                {t("startCreating")}
                <ArrowRight size={17} />
              </Button>
            </Link>
            <a href={REPO_URL} target="_blank" rel="noreferrer">
              <Button variant="ghost" size="lg">
                <Github size={18} />
                {t("cta.readCode")}
              </Button>
            </a>
          </div>
        </section>
      </Reveal>

      {/* Three items of very unequal width — a 24px mark, a sentence, a
          repo URL — and justify-between centres none of them. It centres
          the middle item in whatever slack the outer two leave, which
          coincides with the page centre only if those two are the same
          width. They aren't, so the tagline sat noticeably left of the
          Terms/Privacy row directly beneath it, which *is* centred: two
          lines that both look centred, disagreeing about where the centre
          is. Giving the outer two an equal flex basis fixes it at every
          width, because they then absorb the same share of the slack
          regardless of what they contain. */}
      <footer className="overflow-hidden border-t border-border/60 px-6 pt-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 sm:flex-row">
          <div className="flex items-center justify-start gap-5 text-xs text-white/40 sm:flex-1">
            <Link href="/terms" className="transition-colors hover:text-white/70">
              {t("footer.terms")}
            </Link>
            <Link href="/privacy" className="transition-colors hover:text-white/70">
              {t("footer.privacy")}
            </Link>
          </div>

          <span className="text-center text-xs text-white/30">
            {t("footer.tagline")}
          </span>

          <div className="flex justify-end sm:flex-1">
            <a
              href={REPO_URL}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 text-xs text-white/40 hover:text-white/70"
            >
              <Github size={14} />
              github.com/tylkokcr/ShortPulse
            </a>
          </div>
        </div>

        {/* The search guides, in English, linked from every language so a
            crawler that reads the landing finds them. */}
        <nav aria-label="Guides" className="mx-auto mt-6 flex max-w-6xl flex-wrap justify-center gap-x-5 gap-y-1.5 text-xs text-white/35">
          {GUIDES.map((g) => (
            <Link key={g.slug} href={`/${g.slug}`} locale="en" className="transition-colors hover:text-white/70">
              {g.title.split(" — ")[0]}
            </Link>
          ))}
        </nav>

        {/* The name, set large enough to be the page's last image, and
            fading into the ground at its foot so it reads as the floor of
            the page, not as a heading. The header already names the site
            for a screen reader. */}
        <p
          aria-hidden
          className="footer-wordmark mt-8 select-none pb-2 text-center font-extrabold leading-[0.9] tracking-[-0.04em] text-[clamp(3.5rem,17vw,14.5rem)]"
        >
          ShortPulse
        </p>
      </footer>
      <BackToTop />
    </div>
  );
}
