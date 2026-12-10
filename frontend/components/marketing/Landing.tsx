"use client";

import {
  ArrowRight,
  Captions,
  Clapperboard,
  Github,
  Languages,
  Scissors,
  Send,
  TrendingUp,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { useSignupCredits } from "@/lib/signupCredits";
import { Button } from "@/components/ui/Button";
import { Reveal } from "@/components/ui/Reveal";
import { WordReveal } from "@/components/ui/WordReveal";
import { WaveFloor } from "./WaveFloor";
import { PhoneFrame } from "./PhoneFrame";
import { Pricing } from "./Pricing";
import { ArtStyles } from "./ArtStyles";
import { HowItWorks } from "./HowItWorks";
import { Faq } from "./Faq";

const REPO_URL = "https://github.com/tylkokcr/ShortPulse";

// Fragment ids are addresses, not copy — they stay English in every
// language so a link shared from the Turkish page still opens the
// right section of the German one.
const ANCHORS = {
  examples: "#examples",
  howItWorks: "#how-it-works",
  pricing: "#pricing",
  faq: "#faq",
} as const;

// The studio's four languages each have their own story and What if?
// sample; anyone else is shown the English ones.
const SAMPLE_LOCALES = new Set(["tr", "en", "pl", "de"]);

// What else it does, as six short cards. It was a twelve-card grid, a
// five-step pipeline, a comparison table and six showcases — the page
// that made the product look busy before anyone had tried it.
const EXTRAS = [
  { key: "clips", icon: Scissors },
  { key: "dub", icon: Languages },
  { key: "beat", icon: Clapperboard },
  { key: "captions", icon: Captions },
  { key: "autopost", icon: Send },
  { key: "trends", icon: TrendingUp },
] as const;

/**
 * The landing page, redesigned in December 2026: one promise, the real
 * videos, three steps, the looks, what else it does, the price. Seven
 * sections where there were eighteen.
 */
export function Landing() {
  const signupCredits = useSignupCredits();
  const t = useTranslations("landing");
  const tv = useTranslations("landing.v2");
  const locale = useLocale();
  const lang = SAMPLE_LOCALES.has(locale) ? locale : "en";

  const reel = [
    { src: `/series/story-${lang}`, label: tv("reel.story") },
    { src: `/showcase/whatif-${lang}`, label: tv("reel.whatIf") },
    { src: "/series/outbreak", label: tv("reel.series") },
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
            <a href={ANCHORS.examples}>
              <Button variant="ghost" size="lg">
                {tv("watch")}
              </Button>
            </a>
          </div>
          <p className="text-sm text-white/40">{tv("free", { credits: signupCredits })}</p>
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
      <section id="examples" className="scroll-mt-20 py-14">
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

      <Reveal>
        <HowItWorks />
      </Reveal>

      <Reveal>
        <ArtStyles />
      </Reveal>

      {/* Everything else it does, briefly. */}
      <Reveal>
        <section className="mx-auto max-w-6xl px-6 py-16">
          <h2 className="font-display text-3xl font-bold tracking-[-0.02em] sm:text-4xl">{tv("extrasTitle")}</h2>
          <div className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {EXTRAS.map(({ key, icon: Icon }) => (
              <div key={key} className="flex items-start gap-4 rounded-3xl bg-surface p-5">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-accent/15 text-accent">
                  <Icon size={18} />
                </span>
                <div>
                  <h3 className="font-semibold">{t(`features.${key}.title`)}</h3>
                  <p className="mt-1 line-clamp-3 text-sm leading-relaxed text-white/50">
                    {t(`features.${key}.detail`)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>
      </Reveal>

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
    </div>
  );
}
