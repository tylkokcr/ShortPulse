import { useTranslations } from "next-intl";

// Copy lives in the catalogue. Three steps, as the studio now works since
// December 2026: say what you want, approve the plan, post the video.
const STEPS = ["topic", "look", "watch"] as const;

export function HowItWorks() {
  const t = useTranslations("howItWorks");

  return (
    <section id="how-it-works" className="mx-auto max-w-6xl scroll-mt-20 px-6 py-16">
      <span className="text-sm font-medium text-accent">{t("eyebrow")}</span>
      <h2 className="mt-2 font-display text-3xl font-bold tracking-[-0.02em] sm:text-4xl">{t("title")}</h2>

      <ol className="mt-8 grid grid-cols-1 gap-3 md:grid-cols-3">
        {STEPS.map((step, i) => (
          <li key={step} className="flex flex-col gap-3 rounded-3xl bg-surface p-6">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-accent font-display text-lg font-bold text-black">
              {i + 1}
            </span>
            <h3 className="mt-1 text-lg font-semibold">{t(`${step}.title`)}</h3>
            <p className="text-sm leading-relaxed text-white/55">{t(`${step}.detail`)}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
