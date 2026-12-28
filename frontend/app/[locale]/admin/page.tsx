"use client";

import { useEffect, useState } from "react";
import { Play, Star, X } from "lucide-react";
import clsx from "clsx";
import { AppShell } from "@/components/layout/AppShell";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { Card } from "@/components/ui/Card";
import { getAdminMedia, getAdminStats, type AdminStats } from "@/lib/api";
import { excludeThisBrowser } from "@/lib/analytics";

/**
 * The site's numbers, for the people who run it (ADMIN_EMAILS on the
 * server). Not linked from anywhere and not translated: it is a page for
 * one person, in their language. Opening it also stops this browser being
 * counted as a visitor.
 */
export default function AdminPage() {
  return (
    <RequireAuth>
      <Numbers />
    </RequireAuth>
  );
}

const PERIODS = [7, 14, 30, 90];

function Numbers() {
  const [days, setDays] = useState(14);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => excludeThisBrowser(), []);
  useEffect(() => {
    let live = true;
    getAdminStats(days)
      .then((s) => live && (setStats(s), setError(false)))
      .catch(() => live && setError(true));
    return () => {
      live = false;
    };
  }, [days]);

  return (
    <AppShell section="credits" wide>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-3xl font-bold">Site istatistikleri</h1>
        <div className="flex rounded-full bg-white/[0.05] p-1">
          {PERIODS.map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setDays(d)}
              className={clsx(
                "rounded-full px-3 py-1.5 text-xs font-medium",
                d === days ? "bg-white text-black" : "text-white/55 hover:text-white"
              )}
            >
              {d} gün
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <p className="mt-6 text-sm text-white/50">
          Bu sayfa yalnızca yöneticilere açık (sunucuda ADMIN_EMAILS).
        </p>
      ) : !stats ? (
        <p className="mt-6 text-sm text-white/40">Yükleniyor…</p>
      ) : (
        <Body s={stats} />
      )}
    </AppShell>
  );
}

function event(s: AdminStats, name: string) {
  return s.events.find((e) => e.name === name)?.visitors ?? 0;
}

function Body({ s }: { s: AdminStats }) {
  const steps: [string, number, string?][] = [
    ["Ziyaretçi", s.visitors],
    ["Giriş sayfasını açan", s.login_visitors],
    ["Kayıt olan", s.funnel.signups, "yeni hesap"],
    ["Proje açan", s.funnel.made_a_project, "yeni hesaplardan"],
    ["Video alan", s.funnel.got_a_video, "yeni hesaplardan"],
    ["Plan isteyen", event(s, "plan_requested"), "ziyaretçi"],
    ["Ödemeye geçen", event(s, "checkout_start"), "ziyaretçi"],
    ["Satın alan", s.funnel.bought],
  ];
  const top = Math.max(1, ...s.daily.map((d) => d.visitors));
  const [watching, setWatching] = useState<{ id: string; topic: string } | null>(null);
  return (
    <div className="mt-6 flex flex-col gap-5">
      {watching && <Watch project={watching} onClose={() => setWatching(null)} />}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Tile label="Ziyaretçi" value={s.visitors} />
        <Tile label="Sayfa görüntüleme" value={s.views} />
        <Tile label="Kayıt" value={s.funnel.signups} />
        <Tile
          label="Ortalama puan"
          value={s.ratings.average ? `${s.ratings.average} ★` : "—"}
          hint={`${s.ratings.count} değerlendirme`}
        />
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold">Günlük ziyaretçi</h2>
        {s.daily.length === 0 ? (
          <p className="mt-3 text-xs text-white/40">Henüz kayıt yok — sayaç bu sürümle başladı.</p>
        ) : (
          <div className="mt-4 flex h-36 items-end gap-1">
            {s.daily.map((d) => (
              <div key={d.day} className="group relative flex h-full flex-1 flex-col items-center justify-end">
                <div
                  className="w-full rounded-t bg-accent/70 group-hover:bg-accent"
                  style={{ height: `${(d.visitors / top) * 100}%`, minHeight: 2 }}
                />
                <span className="pointer-events-none absolute -top-6 hidden whitespace-nowrap rounded bg-black px-1.5 py-0.5 text-[10px] group-hover:block">
                  {d.day.slice(5)} · {d.visitors} kişi · {d.views} görüntüleme
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card className="p-5">
        <h2 className="text-sm font-semibold">Huni</h2>
        <div className="mt-3 flex flex-col gap-2">
          {steps.map(([label, n, note]) => (
            <div key={label} className="flex items-center gap-3 text-sm">
              <span className="w-44 shrink-0 text-white/70">{label}</span>
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
                <div className="h-full rounded-full bg-accent" style={{ width: `${(n / Math.max(1, s.visitors)) * 100}%` }} />
              </div>
              <span className="w-10 text-right font-mono text-xs">{n}</span>
              <span className="hidden w-28 text-[11px] text-white/35 sm:block">{note ?? ""}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-5 md:grid-cols-2">
        <Table title="Nereden geldiler" rows={s.referrers.map((r) => [r.host, r.visitors])} />
        <Table title="En çok bakılan sayfalar" rows={s.pages.map((p) => [p.path, p.visitors])} />
        <Table title="Cihaz" rows={s.devices.map((d) => [d.device, d.visitors])} />
        <Table title="Dil" rows={s.locales.map((l) => [l.locale ?? "?", l.visitors])} />
        {s.sources.length > 0 && <Table title="Kampanya (utm_source)" rows={s.sources.map((r) => [r.source, r.visitors])} />}
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold">Yeni hesaplar</h2>
        <p className="mt-1 text-xs text-white/40">
          Bu dönemde kaydolan herkes: ne yaptı, nerede kaldı.
        </p>
        {(s.people ?? []).length === 0 ? (
          <p className="mt-3 text-xs text-white/40">Bu dönemde yeni hesap yok.</p>
        ) : (
          <ul className="mt-3 flex flex-col divide-y divide-border">
            {(s.people ?? []).map((p, i) => (
              <li key={i} className="flex flex-col gap-1 py-3 text-sm">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-medium text-white/85">{p.email}</span>
                  <span className="text-xs text-white/40">
                    {new Date(p.created_at).toLocaleDateString("tr-TR")} kayıt
                  </span>
                  <span className="ml-auto flex flex-wrap gap-1.5 text-[11px]">
                    <Pill on={p.projects > 0}>{p.projects} proje</Pill>
                    <Pill on={p.videos > 0}>{p.videos} video</Pill>
                    {p.failed > 0 && <Pill bad>{p.failed} hata</Pill>}
                    {p.preview && <Pill on>önizleme</Pill>}
                    {p.bought && <Pill on>satın aldı</Pill>}
                    <Pill>{p.credits} kredi · {p.spent} harcadı</Pill>
                  </span>
                </div>
                {p.last_at ? (
                  <p className="text-xs text-white/50">
                    Son: “{p.topic || "konusuz"}” —{" "}
                    <span className={p.last_status === "failed" ? "text-red-400" : "text-white/70"}>
                      {p.last_status}
                    </span>{" "}
                    ({new Date(p.last_at).toLocaleString("tr-TR")})
                    {p.last_error && <span className="block text-red-400/80">{p.last_error}</span>}
                  </p>
                ) : (
                  <p className="text-xs text-white/35">Hiç proje açmadı.</p>
                )}
                {(p.recent ?? []).length > 0 && (
                  <ul className="mt-1 flex flex-col gap-1">
                    {(p.recent ?? []).map((r) => (
                      <li key={r.id} className="flex items-center gap-2 text-xs">
                        <span className="min-w-0 flex-1 truncate text-white/60">
                          {r.topic || "konusuz"}
                        </span>
                        <span className={r.status === "failed" ? "text-red-400" : "text-white/35"}>
                          {r.status}
                        </span>
                        {r.status === "complete" && (
                          <button
                            type="button"
                            onClick={() => setWatching({ id: r.id, topic: r.topic })}
                            className="flex items-center gap-1 rounded-full bg-white/[0.06] px-2.5 py-1 text-white/75 hover:bg-white/[0.12] hover:text-white"
                          >
                            <Play size={11} />
                            İzle
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="p-5">
        <h2 className="text-sm font-semibold">Video yorumları</h2>
        {s.comments.length === 0 ? (
          <p className="mt-3 text-xs text-white/40">Henüz yorum yok.</p>
        ) : (
          <ul className="mt-3 flex flex-col divide-y divide-border">
            {s.comments.map((c, i) => (
              <li key={i} className="flex flex-col gap-1 py-3">
                <div className="flex items-center gap-2 text-xs text-white/45">
                  {c.stars ? (
                    <span className="flex">
                      {[1, 2, 3, 4, 5].map((n) => (
                        <Star key={n} size={12} className={n <= c.stars! ? "fill-accent text-accent" : "text-white/20"} />
                      ))}
                    </span>
                  ) : null}
                  <span>{[c.format, c.visual_mode].filter(Boolean).join(" · ")}</span>
                  <span className="ml-auto">{new Date(c.created_at).toLocaleDateString("tr-TR")}</span>
                </div>
                {c.note && <p className="text-sm text-white/85">{c.note}</p>}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function Pill({ children, on, bad }: { children: React.ReactNode; on?: boolean; bad?: boolean }) {
  return (
    <span
      className={clsx(
        "rounded-full px-2 py-0.5",
        bad ? "bg-red-500/15 text-red-300" : on ? "bg-accent/15 text-accent" : "bg-white/[0.06] text-white/50"
      )}
    >
      {children}
    </span>
  );
}

/** One user's finished video, in a window over the page. */
function Watch({ project, onClose }: { project: { id: string; topic: string }; onClose: () => void }) {
  const [media, setMedia] = useState<{ url: string; poster_url: string } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    getAdminMedia(project.id)
      .then((m) => live && setMedia(m))
      .catch(() => live && setFailed(true));
    const close = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", close);
    return () => {
      live = false;
      document.removeEventListener("keydown", close);
    };
  }, [project.id, onClose]);

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/80 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={project.topic || "Video"}
    >
      <div
        className="flex max-h-full w-full max-w-sm flex-col gap-3 rounded-3xl bg-surface p-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          <p className="line-clamp-2 flex-1 text-sm text-white/80">{project.topic || "konusuz"}</p>
          <button type="button" onClick={onClose} aria-label="Kapat" className="text-white/50 hover:text-white">
            <X size={18} />
          </button>
        </div>
        {failed ? (
          <p className="py-10 text-center text-sm text-white/50">Video açılamadı.</p>
        ) : !media ? (
          <p className="py-10 text-center text-sm text-white/40">Yükleniyor…</p>
        ) : (
          <video
            src={media.url}
            poster={media.poster_url}
            controls
            autoPlay
            playsInline
            className="max-h-[75vh] w-full rounded-2xl bg-black"
          />
        )}
      </div>
    </div>
  );
}

function Tile({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs text-white/45">{label}</p>
      <p className="mt-1 font-display text-2xl font-bold">{value}</p>
      {hint && <p className="text-[11px] text-white/35">{hint}</p>}
    </Card>
  );
}

function Table({ title, rows }: { title: string; rows: [string, number][] }) {
  return (
    <Card className="p-5">
      <h2 className="text-sm font-semibold">{title}</h2>
      {rows.length === 0 ? (
        <p className="mt-3 text-xs text-white/40">—</p>
      ) : (
        <ul className="mt-3 flex flex-col gap-1.5 text-sm">
          {rows.map(([k, v]) => (
            <li key={k} className="flex justify-between gap-3">
              <span className="truncate text-white/70">{k}</span>
              <span className="font-mono text-xs">{v}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
