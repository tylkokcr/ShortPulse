import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { setRequestLocale } from "next-intl/server";
import { ArrowRight } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { Button } from "@/components/ui/Button";
import { routing } from "@/i18n/routing";
import { GUIDES, guideBySlug } from "@/lib/guides";

/**
 * One page per search people make for what ShortPulse does (lib/guides.ts).
 *
 * Server-rendered on purpose: the landing page is a client component, so
 * a crawler that does not run scripts reads almost nothing there. Here
 * every word is in the HTML. Written in English; /tr/<slug> and the rest
 * exist only because the locale middleware sends a Turkish browser there
 * (it 404'd in the first test), and each points its canonical at the
 * bare English path so Google indexes that one.
 */

export const dynamicParams = false;

export function generateStaticParams() {
  return routing.locales.flatMap((locale) => GUIDES.map((g) => ({ locale, guide: g.slug })));
}

type Params = Promise<{ locale: string; guide: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { guide: slug } = await params;
  const guide = guideBySlug(slug);
  if (!guide) return {};
  return {
    title: guide.title,
    description: guide.description,
    // No hreflang set: the layout's one would claim /tr/<slug> exists.
    alternates: { canonical: `/${guide.slug}`, languages: {} },
    openGraph: { title: guide.title, description: guide.description, type: "article" },
  };
}

export default async function GuidePage({ params }: { params: Params }) {
  const { locale, guide: slug } = await params;
  const guide = guideBySlug(slug);
  if (!guide) notFound();
  setRequestLocale(locale);

  const faqSchema = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: guide.faq.map(({ q, a }) => ({
      "@type": "Question",
      name: q,
      acceptedAnswer: { "@type": "Answer", text: a },
    })),
  };
  const others = GUIDES.filter((g) => g.slug !== guide.slug);

  const cta = (
    <Link href="/login">
      <Button variant="gradient" size="lg">
        Start free
        <ArrowRight size={17} />
      </Button>
    </Link>
  );

  return (
    <div className="min-h-screen overflow-x-clip">
      <SiteHeader
        right={
          <Link href="/login">
            <Button variant="secondary" size="sm">
              Sign in
            </Button>
          </Link>
        }
      />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqSchema) }}
      />

      <main lang="en" className="mx-auto max-w-6xl px-6 pb-24">
        <section className="flex max-w-3xl flex-col gap-5 pt-10 sm:pt-16">
          <h1 className="font-display text-[38px] font-bold leading-[1.04] tracking-[-0.03em] sm:text-5xl">
            {guide.h1}
          </h1>
          <p className="text-lg leading-relaxed text-white/60">{guide.intro}</p>
          <div className="flex flex-wrap items-center gap-4 pt-1">
            {cta}
            <span className="text-sm text-white/40">50 free credits, no card</span>
          </div>
        </section>

        <section aria-labelledby="made-with" className="pt-14">
          <h2 id="made-with" className="text-xl font-semibold">
            Made with ShortPulse, unedited
          </h2>
          <div className="mt-5 grid max-w-3xl grid-cols-2 gap-4 sm:grid-cols-3">
            {guide.videos.map((v) => (
              <figure key={v.src}>
                <video
                  src={`${v.src}.mp4`}
                  poster={`${v.src}.jpg`}
                  muted
                  loop
                  autoPlay
                  playsInline
                  preload="metadata"
                  className="aspect-[9/16] w-full rounded-3xl bg-surface object-cover"
                />
                <figcaption className="mt-2 px-1 text-sm text-white/60">{v.caption}</figcaption>
              </figure>
            ))}
          </div>
        </section>

        <section aria-labelledby="how" className="pt-16">
          <h2 id="how" className="text-xl font-semibold">
            How it works
          </h2>
          <ol className="mt-5 grid gap-4 sm:grid-cols-3">
            {guide.steps.map((s, i) => (
              <li key={s.title} className="rounded-2xl border border-border/60 bg-surface p-5">
                <span className="label">Step {i + 1}</span>
                <h3 className="mt-2 font-semibold">{s.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-white/60">{s.body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="why" className="pt-16">
          <h2 id="why" className="text-xl font-semibold">
            What you get
          </h2>
          <div className="mt-5 grid gap-x-8 gap-y-6 sm:grid-cols-2">
            {guide.points.map((p) => (
              <div key={p.title}>
                <h3 className="font-semibold">{p.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-white/60">{p.body}</p>
              </div>
            ))}
          </div>
        </section>

        <section aria-labelledby="faq" className="max-w-3xl pt-16">
          <h2 id="faq" className="text-xl font-semibold">
            Questions
          </h2>
          <dl className="mt-5 flex flex-col divide-y divide-border/60">
            {guide.faq.map(({ q, a }) => (
              <div key={q} className="py-4">
                <dt className="font-medium">{q}</dt>
                <dd className="mt-1.5 text-sm leading-relaxed text-white/60">{a}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="flex flex-col items-start gap-4 pt-14">
          <h2 className="font-display text-3xl font-bold tracking-[-0.02em]">Try it on your own idea</h2>
          {cta}
        </section>

        <nav aria-label="More guides" className="border-t border-border/60 pt-8 mt-16">
          <p className="label">More</p>
          <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-sm">
            {others.map((g) => (
              <li key={g.slug}>
                <Link href={`/${g.slug}`} className="text-white/60 hover:text-white">
                  {g.title.split(" — ")[0]}
                </Link>
              </li>
            ))}
            <li>
              <Link href="/" className="text-white/60 hover:text-white">
                ShortPulse home
              </Link>
            </li>
          </ul>
        </nav>
      </main>
    </div>
  );
}
