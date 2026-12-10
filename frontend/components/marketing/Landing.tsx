"use client";

import {
  FileText,
  Mic,
  Captions,
  Image as ImageIcon,
  Film,
  Music,
  Globe,
  Server,
  Lock,
  Check,
  X,
  Github,
  Sparkles,
  Scissors,
  Languages,
  Send,
  Clapperboard,
  TrendingUp,
  Link2,
  ArrowRight,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { LogoMark } from "@/components/ui/Logo";
import { useSignupCredits } from "@/lib/signupCredits";
import { LANGUAGE_OPTIONS } from "@/lib/types";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Reveal } from "@/components/ui/Reveal";
import { WaveFloor } from "./WaveFloor";
import { WordReveal } from "@/components/ui/WordReveal";
import { CountUp } from "@/components/ui/CountUp";
import { PhoneFrame } from "./PhoneFrame";
import { NewShowcase } from "@/components/marketing/NewShowcase";
import { Examples } from "./Examples";
import { Pricing } from "./Pricing";
import { BuiltOn } from "./BuiltOn";
import { CaptionStyles } from "./CaptionStyles";
import { ArtStyles } from "./ArtStyles";
import { HowItWorks } from "./HowItWorks";
import { ClipShowcase } from "@/components/marketing/ClipShowcase";
import { FeatureTour } from "./FeatureTour";
import { EditorShowcase } from "./EditorShowcase";
import { Faq } from "./Faq";
import { ProductDemo } from "./ProductDemo";
import { WhatIfShowcase } from "./WhatIfShowcase";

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
  String(LANGUAGE_OPTIONS.length), "7", String(signupCredits), "MIT",
];
// The studio's four languages each have their own story and What if?
// sample; anyone else is shown the English ones.
const SAMPLE_LOCALES = new Set(["tr", "en", "pl", "de"]);

const STAT_KEYS = ["languages", "artStyles", "freeCredits", "licensed"] as const;

const PIPELINE_ICONS = [FileText, Mic, Captions, ImageIcon, Film];
const PIPELINE_KEYS = ["script", "voiceover", "captions", "visuals", "assemble"] as const;

// The three newest first: a visitor skimming this grid should learn that
// it cuts clips, dubs and posts before learning that the music ducks.
const FEATURE_ICONS = [
  Clapperboard, Scissors, Languages, Send, TrendingUp, Link2,
  Lock, Captions, Globe, Music, ImageIcon, Sparkles,
];
const FEATURE_KEYS = [
  "beat", "clips", "dub", "autopost", "trends", "links",
  "local", "captions", "languages", "music", "stills", "outro",
] as const;

const COMPARISON_KEYS = [
  "price", "idle", "source", "where", "custom", "credits",
] as const;

const LIMITATION_KEYS = ["stills", "aiVideo", "llm", "stock"] as const;

export function Landing() {
  const signupCredits = useSignupCredits();
  const t = useTranslations("landing");
  const tv = useTranslations("landing.v2");
  const locale = useLocale();
  const lang = SAMPLE_LOCALES.has(locale) ? locale : "en";

  const statValues = STAT_VALUES(signupCredits);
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

      {/* Examples — real renders, placed before any further claims */}
      <Reveal id="examples" className="scroll-mt-20">
        <Examples />
      </Reveal>

      {/* Everything it does, before any one part of it in detail. */}
      <Reveal>
        <FeatureTour />
      </Reveal>

      <Reveal>
        <ClipShowcase />
      </Reveal>

      <BuiltOn />

      <Reveal>
        <HowItWorks />
      </Reveal>

      <Reveal>
        <ArtStyles />
      </Reveal>

      <Reveal>
        <CaptionStyles />
      </Reveal>

      <Reveal>
        <EditorShowcase />
      </Reveal>

      {/* Pipeline */}
      <Reveal>
        <section className="mx-auto max-w-6xl px-6 py-16">
          <SectionHeading eyebrow={t("pipeline.eyebrow")} title={t("pipeline.title")} />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {PIPELINE_KEYS.map((key, i) => {
              const Icon = PIPELINE_ICONS[i];
              return (
              <Reveal key={key} delay={i * 70} className="h-full">
                <Card className="flex h-full flex-col gap-3 rounded-3xl">
                  <div className="flex items-center justify-between">
                    <Icon size={20} className="text-accent" />
                    <span className="text-xs tabular-nums text-white/30">0{i + 1}</span>
                  </div>
                  <h3 className="text-sm font-semibold">{t(`pipeline.${key}.title`)}</h3>
                  <p className="text-xs leading-relaxed text-white/50">{t(`pipeline.${key}.detail`)}</p>
                </Card>
              </Reveal>
              );
            })}
          </div>
        </section>
      </Reveal>

      {/* Features */}
      <Reveal>
        <section className="mx-auto max-w-6xl px-6 py-16">
          <SectionHeading eyebrow={t("features.eyebrow")} title={t("features.title")} />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURE_KEYS.map((key, i) => {
              const Icon = FEATURE_ICONS[i];
              return (
              <Reveal key={key} delay={(i % 3) * 70} className="h-full">
                <Card className="flex h-full flex-col gap-3 rounded-3xl">
                  <Icon size={20} className="text-accent" />
                  <h3 className="text-sm font-semibold">{t(`features.${key}.title`)}</h3>
                  <p className="text-xs leading-relaxed text-white/50">{t(`features.${key}.detail`)}</p>
                </Card>
              </Reveal>
              );
            })}
          </div>
        </section>
      </Reveal>

      {/* Comparison */}
      <Reveal>
        <section className="mx-auto max-w-6xl px-6 py-16">
          <SectionHeading eyebrow={t("comparison.eyebrow")} title={t("comparison.title")} />
          {/* On a phone the table's third column fell off the screen with
              nothing to say it was there; each row is a small card instead,
              ShortPulse above the typical tool. */}
          <Card className="flex flex-col rounded-3xl p-0 sm:hidden">
            {COMPARISON_KEYS.map((key) => (
              <div key={key} className="flex flex-col gap-1.5 border-b border-white/[0.05] px-4 py-3.5 last:border-0">
                <span className="text-xs font-medium text-white/40">
                  {t(`comparison.${key}.label`)}
                </span>
                <span className="flex items-start gap-1.5 text-sm font-medium text-white">
                  <Check size={14} className="mt-0.5 shrink-0 text-accent" />
                  <span>
                    <span className="sr-only">ShortPulse: </span>
                    {t(`comparison.${key}.us`)}
                  </span>
                </span>
                <span className="flex items-start gap-1.5 text-xs text-white/40">
                  <X size={13} className="mt-0.5 shrink-0 text-white/25" />
                  <span>
                    <span className="sr-only">{t("comparison.them")}: </span>
                    {t(`comparison.${key}.them`)}
                  </span>
                </span>
              </div>
            ))}
          </Card>
          <Card className="hidden overflow-x-auto rounded-3xl p-0 sm:block">
            <table className="w-full min-w-[560px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-white/[0.06] text-left text-xs text-white/40">
                  <th className="px-5 py-3 font-medium"></th>
                  <th className="px-5 py-3 font-medium text-white/70">
                    <span className="inline-flex items-center gap-1.5">
                      <LogoMark className="h-4 w-4" /> ShortPulse
                    </span>
                  </th>
                  <th className="px-5 py-3 font-medium">{t("comparison.them")}</th>
                </tr>
              </thead>
              <tbody>
                {COMPARISON_KEYS.map((key) => (
                  <tr key={key} className="border-b border-white/[0.05] last:border-0">
                    <td className="px-5 py-3.5 text-white/50">{t(`comparison.${key}.label`)}</td>
                    <td className="px-5 py-3.5 font-medium text-white">
                      <span className="inline-flex items-center gap-1.5">
                        <Check size={14} className="text-accent" />
                        {t(`comparison.${key}.us`)}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-white/40">
                      <span className="inline-flex items-center gap-1.5">
                        <X size={14} className="text-white/25" />
                        {t(`comparison.${key}.them`)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </section>
      </Reveal>

      {/* Pricing */}
      <Reveal className="scroll-mt-20">
        <Pricing />
      </Reveal>

      {/* Honesty / limitations */}
      <Reveal>
        <section className="mx-auto max-w-6xl px-6 py-16">
          <Card className="flex flex-col gap-5 rounded-3xl bg-surface-raised sm:flex-row sm:items-start sm:gap-8">
            <div className="flex shrink-0 items-center gap-2 sm:w-56">
              <Server size={18} className="text-white/40" />
              <h3 className="text-sm font-semibold text-white/80">{t("limits.title")}</h3>
            </div>
            <div className="flex flex-col gap-2.5">
              <p className="text-sm text-white/50">
                {t("limits.intro")}
              </p>
              <ul className="flex flex-col gap-1.5">
                {LIMITATION_KEYS.map((key) => (
                  <li key={key} className="flex gap-2 text-sm text-white/50">
                    <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-white/30" />
                    {t(`limits.${key}`)}
                  </li>
                ))}
              </ul>
            </div>
          </Card>
        </section>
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

function SectionHeading({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div className="mb-8 flex flex-col gap-2">
      <span className="text-sm font-medium text-accent">{eyebrow}</span>
      <h2 className="font-display text-3xl font-bold tracking-[-0.02em] sm:text-4xl">{title}</h2>
    </div>
  );
}

