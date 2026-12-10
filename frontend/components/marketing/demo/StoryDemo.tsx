"use client";

/* eslint-disable @next/next/no-img-element */
import { memo, useRef, type CSSProperties } from "react";
import s from "./ShortPulseDemo.module.css";
import {
  Cursor,
  Icon,
  Phone,
  Shell,
  SHELL,
  StudioHead,
  back,
  clamp,
  inOut,
  out,
  prog,
  showHide,
  typed,
  useDemoClock,
  useStageScale,
  type Locale,
  type Path,
} from "./kit";

/**
 * Story mode — one sentence in, a plan out (title, the story, the people,
 * each with a voice of their own), approved, and then animated: the
 * narrator tells it and the characters say their own lines.
 *
 * The pictures are frames of our own animated test story (Seedance 2.0
 * from our character sheets and places, 2026-12-07), without captions —
 * the phone draws its own.
 */

export type StoryDemoAssets = {
  /** Five vertical frames of the story, in order. */
  frames: [string, string, string, string, string];
  /** The two people's faces, for the plan's cast. */
  faces: [string, string];
};

type Props = {
  assets: StoryDemoAssets;
  locale?: Locale;
  accent?: string;
  className?: string;
  time?: number;
  speed?: number;
  fadeEdges?: boolean;
};

const COPY = {
  tr: {
    title: ["Bir cümle yaz, ", "hikâyesi", " çıksın."] as [string, string, string],
    sub: "Karakterleri, sesleri ve sahneleri yapay zekâ planlar; sen onaylarsın.",
    prompt: "Titanik batarken bir kamarot küçük bir kıza söz veriyor",
    lengths: ["Kısa", "Orta", "Uzun"],
    story: "Hikâye",
    animated: "Animasyon",
    plan: "Planı hazırla",
    planning: "Planlanıyor…",
    eyebrow: "PLAN · ~50 sn · Düz çizgi film",
    planTitle: "Son Filika",
    planStory: "1912. Kamarot Yusuf son gece çayları taşırken koridora su sızıyor. Güvertede, annesini kaybetmiş küçük Leyla'yı buluyor.",
    cast: "Karakterler",
    people: [
      ["Yusuf", "kamarot · 24 yaşında", "cesur", "sakin"],
      ["Leyla", "yolcu · 7 yaşında", "korkmuş", "inatçı"],
    ],
    ownVoice: "kendi sesi",
    narrator: "Anlatıcı: erkek sesi",
    replan: "Yeniden planla",
    preview: "Önce ücretsiz izle",
    approve: "Onayla ve üret",
    price: "150",
    back: "Videolarım",
    tabs: ["Döküm", "Düzenle"],
    output: "ÇIKTI",
    statuses: ["karakterler çiziliyor", "seslendiriliyor", "canlandırılıyor", "altyazı & müzik", "hazır"],
    steps: ["Karakterler", "Sesler · 3 ses", "Animasyon · dudak senkronu", "Altyazı & müzik"],
    download: ".mp4 indir",
    share: "Paylaş",
    narr: "ANLATICI",
    lines: [
      ["narr", "O gece Yusuf son çayları taşıyordu."],
      ["narr", "Sonra koridora su sızmaya başladı."],
      ["narr", "Güvertede yalnız bir kız gördü."],
      ["Leyla", "Annemi bulamıyorum…"],
      ["Yusuf", "Seni bırakmayacağım. Söz."],
    ],
    caps: [
      ["O", "GECE", "SON", "ÇAYLAR"],
      ["SU", "SIZMAYA", "BAŞLADI"],
      ["YALNIZ", "BİR", "KIZ"],
      ["ANNEMİ", "BULAMIYORUM…"],
      ["SENİ", "BIRAKMAYACAĞIM"],
    ],
    hi: [1, 1, 0, 0, 1],
  },
  en: {
    title: ["Write one sentence, get the ", "story", "."] as [string, string, string],
    sub: "AI plans the characters, voices and scenes; you approve.",
    prompt: "As the Titanic sinks, a steward makes a little girl a promise",
    lengths: ["Short", "Medium", "Long"],
    story: "Story",
    animated: "Animated",
    plan: "Make the plan",
    planning: "Planning…",
    eyebrow: "PLAN · ~50 s · Flat cartoon",
    planTitle: "The Last Lifeboat",
    planStory: "1912. Steward Yusuf is carrying the last teas of the night when water seeps into the corridor. On deck he finds little Leyla, who has lost her mother.",
    cast: "Characters",
    people: [
      ["Yusuf", "steward · 24", "brave", "calm"],
      ["Leyla", "passenger · 7", "scared", "stubborn"],
    ],
    ownVoice: "own voice",
    narrator: "Narrator: a man's voice",
    replan: "Plan again",
    preview: "Watch it free first",
    approve: "Approve and make it",
    price: "150",
    back: "My videos",
    tabs: ["Transcript", "Edit"],
    output: "OUTPUT",
    statuses: ["drawing the cast", "voicing", "animating", "captions & music", "ready"],
    steps: ["Characters", "Voices · 3 voices", "Animation · lip-sync", "Captions & music"],
    download: "Download .mp4",
    share: "Share",
    narr: "NARRATOR",
    lines: [
      ["narr", "That night Yusuf carried the last teas."],
      ["narr", "Then water seeped into the corridor."],
      ["narr", "On deck, he saw a girl alone."],
      ["Leyla", "I can't find my mum…"],
      ["Yusuf", "I won't leave you. I promise."],
    ],
    caps: [
      ["THAT", "NIGHT", "THE", "LAST", "TEAS"],
      ["WATER", "SEEPED", "IN"],
      ["A", "GIRL", "ALONE"],
      ["I", "CAN'T", "FIND", "MUM…"],
      ["I", "PROMISE"],
    ],
    hi: [1, 0, 1, 2, 1],
  },
  pl: {
    title: ["Napisz jedno zdanie, dostań ", "historię", "."] as [string, string, string],
    sub: "AI planuje postacie, głosy i sceny; ty zatwierdzasz.",
    prompt: "Gdy Titanic tonie, steward składa małej dziewczynce obietnicę",
    lengths: ["Krótki", "Średni", "Długi"],
    story: "Historia",
    animated: "Animacja",
    plan: "Przygotuj plan",
    planning: "Planowanie…",
    eyebrow: "PLAN · ~50 s · Płaska kreskówka",
    planTitle: "Ostatnia szalupa",
    planStory: "1912. Steward Yusuf niesie ostatnie herbaty, gdy woda wlewa się na korytarz. Na pokładzie znajduje małą Leylę, która zgubiła mamę.",
    cast: "Postacie",
    people: [
      ["Yusuf", "steward · 24 lata", "odważny", "spokojny"],
      ["Leyla", "pasażerka · 7 lat", "przestraszona", "uparta"],
    ],
    ownVoice: "własny głos",
    narrator: "Narrator: męski głos",
    replan: "Zaplanuj ponownie",
    preview: "Najpierw obejrzyj za darmo",
    approve: "Zatwierdź i zrób",
    price: "150",
    back: "Moje filmy",
    tabs: ["Transkrypcja", "Edycja"],
    output: "WYNIK",
    statuses: ["rysowanie postaci", "nagrywanie głosów", "animowanie", "napisy i muzyka", "gotowe"],
    steps: ["Postacie", "Głosy · 3 głosy", "Animacja · synchronizacja ust", "Napisy i muzyka"],
    download: "Pobierz .mp4",
    share: "Udostępnij",
    narr: "NARRATOR",
    lines: [
      ["narr", "Tej nocy Yusuf niósł ostatnie herbaty."],
      ["narr", "Potem woda wlała się na korytarz."],
      ["narr", "Na pokładzie zobaczył samotną dziewczynkę."],
      ["Leyla", "Nie mogę znaleźć mamy…"],
      ["Yusuf", "Nie zostawię cię. Obiecuję."],
    ],
    caps: [
      ["TEJ", "NOCY", "OSTATNIE", "HERBATY"],
      ["WODA", "WLAŁA", "SIĘ"],
      ["SAMOTNA", "DZIEWCZYNKA"],
      ["NIE", "MOGĘ", "ZNALEŹĆ", "MAMY…"],
      ["OBIECUJĘ"],
    ],
    hi: [1, 0, 0, 3, 0],
  },
  de: {
    title: ["Schreib einen Satz, bekomm die ", "Geschichte", "."] as [string, string, string],
    sub: "Die KI plant Figuren, Stimmen und Szenen; du gibst frei.",
    prompt: "Als die Titanic sinkt, gibt ein Steward einem kleinen Mädchen ein Versprechen",
    lengths: ["Kurz", "Mittel", "Lang"],
    story: "Story",
    animated: "Animiert",
    plan: "Plan erstellen",
    planning: "Wird geplant…",
    eyebrow: "PLAN · ~50 s · Flacher Cartoon",
    planTitle: "Das letzte Rettungsboot",
    planStory: "1912. Steward Yusuf trägt die letzten Tees der Nacht, als Wasser in den Gang sickert. An Deck findet er die kleine Leyla, die ihre Mutter verloren hat.",
    cast: "Figuren",
    people: [
      ["Yusuf", "Steward · 24", "mutig", "ruhig"],
      ["Leyla", "Passagierin · 7", "verängstigt", "stur"],
    ],
    ownVoice: "eigene Stimme",
    narrator: "Erzähler: Männerstimme",
    replan: "Neu planen",
    preview: "Erst kostenlos ansehen",
    approve: "Freigeben und erstellen",
    price: "150",
    back: "Meine Videos",
    tabs: ["Transkript", "Bearbeiten"],
    output: "AUSGABE",
    statuses: ["Figuren werden gezeichnet", "Vertonung", "Animation", "Untertitel & Musik", "fertig"],
    steps: ["Figuren", "Stimmen · 3 Stimmen", "Animation · Lippensynchron", "Untertitel & Musik"],
    download: ".mp4 laden",
    share: "Teilen",
    narr: "ERZÄHLER",
    lines: [
      ["narr", "In dieser Nacht trug Yusuf die letzten Tees."],
      ["narr", "Dann sickerte Wasser in den Gang."],
      ["narr", "An Deck sah er ein Mädchen, allein."],
      ["Leyla", "Ich finde meine Mama nicht…"],
      ["Yusuf", "Ich lass dich nicht allein. Versprochen."],
    ],
    caps: [
      ["DIE", "LETZTEN", "TEES"],
      ["WASSER", "IM", "GANG"],
      ["EIN", "MÄDCHEN", "ALLEIN"],
      ["ICH", "FINDE", "MAMA", "NICHT…"],
      ["VERSPROCHEN"],
    ],
    hi: [1, 0, 1, 2, 0],
  },
};

type L = (typeof COPY)["tr"];

const P0 = 6400; // the project page
const PLAY = P0 + 5600;
const SEG = 1500;
export const STORY_DEMO_LENGTH = PLAY + 5 * SEG + 900;

const PATH: Path = [
  [0, 980, 120],
  [500, 980, 120],
  [2700, 1010, 300],
  [3000, 1010, 300],
  [4700, 1010, 300],
  [5600, 1010, 650],
  [5900, 1010, 650],
  [6600, 960, 560],
];
const CLICKS = [3000, 5900];

function StoryDemo({ assets, locale = "en", accent = "rgb(var(--accent))", className, time, speed = 1, fadeEdges = true }: Props) {
  const rootRef = useRef<HTMLDivElement>(null);
  const scale = useStageScale(rootRef);
  const t = useDemoClock(time, speed, rootRef, STORY_DEMO_LENGTH, PLAY + 3 * SEG + 300);
  const L = (COPY[locale] ?? COPY.en) as L;

  const loopFade = fadeEdges ? Math.min(prog(t, 0, 450), 1 - prog(t, STORY_DEMO_LENGTH - 600, STORY_DEMO_LENGTH)) : 1;
  const aO = 1 - prog(t, 6000, 6350);
  const bO = prog(t, 6250, 6600);
  const credits = Math.round(296 - 150 * inOut(prog(t, 5950, 6450)));

  return (
    <div
      ref={rootRef}
      className={`${s.root} ${className ?? ""}`}
      style={{ "--sp-accent": accent } as CSSProperties}
      role="img"
      aria-label="ShortPulse demo: write one sentence, approve the planned story and its characters, and get it animated with a narrator and the characters' own voices."
    >
      <div className={s.stage} style={{ transform: `scale(${scale})`, opacity: loopFade }}>
        <div className={s.grid} />
        <div className={s.wash} />
        {aO > 0 && <Compose t={t} o={aO} L={L} assets={assets} locale={locale} />}
        {bO > 0 && <Result t={t} o={bO} L={L} assets={assets} />}
        <Shell locale={locale} credits={credits} pillY={70} activeNav={0} header={t < P0 ? SHELL[locale].headers[0] : SHELL[locale].headers[1]} />
        <Cursor t={t} path={PATH} clicks={CLICKS} />
      </div>
    </div>
  );
}

export default memo(StoryDemo);

function Compose({ t, o, L, assets, locale }: { t: number; o: number; L: L; assets: StoryDemoAssets; locale: Locale }) {
  const enter = out(prog(t, 80, 520));
  const text = typed(L.prompt, t, 600, 2500);
  const caret = t < 2700 && Math.floor(t / 450) % 2 === 0;
  const planning = t >= 3000 && t < 3800;
  const planIn = out(prog(t, 3800, 4300));
  const press = (at: number) => (t >= at && t < at + 150 ? 0.94 : 1);

  return (
    <div className={s.scene} style={{ opacity: o, transform: `translateY(${(1 - enter) * 10}px)` }}>
      <StudioHead locale={locale} title={L.title} sub={L.sub} mode={3} />

      {/* the box */}
      <div className={s.card} style={{ left: 214, top: 178, width: 882, height: 140, borderRadius: 18, borderColor: t > 500 && t < 3000 ? "color-mix(in srgb, var(--sp-accent) 45%, transparent)" : undefined }} />
      <div className={s.abs} style={{ left: 234, top: 196, width: 840, fontSize: 16, lineHeight: 1.5, color: text ? "var(--sp-text)" : "var(--sp-faint)" }}>
        {text || "…"}
        {caret && <span style={{ display: "inline-block", width: 2, height: 18, marginLeft: 2, verticalAlign: -3, background: "var(--sp-accent)" }} />}
      </div>
      <div className={s.abs} style={{ left: 230, top: 272, display: "flex", gap: 6, alignItems: "center" }}>
        <span className={s.chip} style={{ height: 30, borderRadius: 15, color: "var(--sp-accent)" }}>
          <Icon name="sparkle" size={13} />
        </span>
        <span className={s.chip} style={{ height: 30, borderRadius: 15, gap: 2, padding: 3 }}>
          {L.lengths.map((l, i) => (
            <span key={l} style={{ padding: "4px 10px", borderRadius: 12, background: i === 0 ? "#fff" : "transparent", color: i === 0 ? "#000" : "var(--sp-muted)", fontSize: 11.5 }}>
              {l}
            </span>
          ))}
        </span>
        <span className={s.chip} style={{ height: 30, borderRadius: 15, color: "var(--sp-accent)", background: "color-mix(in srgb, var(--sp-accent) 15%, transparent)", borderColor: "transparent" }}>
          <Icon name="check" size={12} /> {L.story}
        </span>
        <span className={s.chip} style={{ height: 30, borderRadius: 15 }}>
          <Icon name="film" size={12} /> {L.animated}
        </span>
      </div>
      <div
        className={`${s.btn} ${s.btnAccent}`}
        style={{ left: 930, top: 270, width: 150, height: 34, borderRadius: 17, opacity: text.length > 10 ? 1 : 0.45, transform: `scale(${press(3000)})` }}
      >
        {planning ? (
          <>
            <span className={s.spinner} style={{ borderTopColor: "#000" }} /> {L.planning}
          </>
        ) : (
          <>
            {L.plan} <Icon name="arrow" size={13} />
          </>
        )}
      </div>

      {/* the plan */}
      {planIn > 0 && (
        <div style={{ opacity: planIn, transform: `translateY(${(1 - planIn) * 12}px)` }}>
          <div className={s.card} style={{ left: 214, top: 334, width: 882, height: 352, borderRadius: 18 }} />
          <div className={`${s.abs} ${s.mono}`} style={{ left: 238, top: 354, fontSize: 10.5, letterSpacing: "0.12em", color: "var(--sp-faint)" }}>
            {L.eyebrow}
          </div>
          <div className={s.abs} style={{ left: 238, top: 374, fontSize: 24, fontWeight: 700, letterSpacing: "-0.02em" }}>
            {L.planTitle}
          </div>
          <div className={s.abs} style={{ left: 238, top: 412, width: 820, fontSize: 13, lineHeight: 1.55, color: "var(--sp-muted)" }}>
            {L.planStory}
          </div>
          <div className={s.abs} style={{ left: 238, top: 466, fontSize: 12, fontWeight: 600, color: "var(--sp-text)" }}>
            {L.cast}
          </div>
          {L.people.map(([name, role, a, b], i) => {
            const k = out(prog(t, 4200 + i * 180, 4500 + i * 180));
            return (
              <div
                key={name}
                className={s.abs}
                style={{ left: 238 + i * 420, top: 488, width: 400, height: 84, borderRadius: 14, background: "rgba(255,255,255,.04)", opacity: k, transform: `scale(${0.96 + 0.04 * back(k)})` }}
              >
                <img src={assets.faces[i]} alt="" style={{ position: "absolute", left: 14, top: 14, width: 44, height: 44, borderRadius: 22, objectFit: "cover" }} />
                <div className={s.abs} style={{ left: 72, top: 14, fontSize: 14, fontWeight: 600 }}>
                  {name}
                </div>
                <div className={s.abs} style={{ left: 72, top: 34, fontSize: 11.5, color: "var(--sp-muted)" }}>
                  {role}
                </div>
                <div className={s.abs} style={{ left: 72, top: 54, display: "flex", gap: 5 }}>
                  {[a, b].map((tr) => (
                    <span key={tr} style={{ padding: "2px 8px", borderRadius: 10, background: "rgba(255,255,255,.06)", fontSize: 10.5, color: "var(--sp-muted)" }}>
                      {tr}
                    </span>
                  ))}
                </div>
                <div className={s.abs} style={{ right: 14, top: 14, display: "flex", gap: 4, alignItems: "center", fontSize: 10.5, color: "var(--sp-accent)" }}>
                  <Icon name="mic" size={11} /> {L.ownVoice}
                </div>
              </div>
            );
          })}
          <div className={s.abs} style={{ left: 238, top: 584, fontSize: 11.5, color: "var(--sp-faint)" }}>
            {L.narrator}
          </div>
          <div className={`${s.btn} ${s.btnGhost}`} style={{ left: 238, top: 626, width: 150, height: 36, borderRadius: 18, fontSize: 12.5, fontWeight: 500 }}>
            <Icon name="refresh" size={13} /> {L.replan}
          </div>
          <div className={`${s.btn} ${s.btnGhost}`} style={{ left: 398, top: 626, width: 190, height: 36, borderRadius: 18, fontSize: 12.5, fontWeight: 500 }}>
            <Icon name="eye" size={13} style={{ color: "var(--sp-accent)" }} /> {L.preview}
          </div>
          <div className={`${s.btn} ${s.btnAccent}`} style={{ left: 846, top: 622, width: 226, height: 44, borderRadius: 22, transform: `scale(${press(5900)})` }}>
            {L.approve}
            <span style={{ display: "inline-flex", gap: 4, alignItems: "center", padding: "2px 8px", borderRadius: 10, background: "rgba(0,0,0,.15)", fontSize: 11 }}>
              <Icon name="coins" size={11} /> {L.price}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function Result({ t, o, L, assets }: { t: number; o: number; L: L; assets: StoryDemoAssets }) {
  const b = t - P0;
  const enter = out(prog(b, 0, 400));
  const stepStart = [0, 1300, 2600, 4400];
  const stepDone = [1300, 2600, 4400, 5300];
  const statusIdx = b < 1300 ? 0 : b < 2600 ? 1 : b < 4400 ? 2 : b < 5300 ? 3 : 4;
  const ready = b >= 5300;
  const p = t - PLAY;
  const playing = p >= 0 && p < 5 * SEG;
  const seg = playing ? Math.floor(p / SEG) : p >= 5 * SEG ? 4 : 0;
  const local = playing ? (p % SEG) / SEG : 0;
  const frameIn = b >= 2600 ? out(prog(b, 2600, 3400)) : 0;
  const [who] = L.lines[seg];
  const words = b >= 4400 ? L.caps[seg] : undefined;
  const wordIn = (i: number) => {
    if (!playing && p < 0) return prog(b, 4500 + i * 110, 4660 + i * 110);
    if (!playing) return 1;
    const n = L.caps[seg].length;
    const wt = seg * SEG + 80 + i * (1000 / n);
    return prog(p, wt, wt + 160);
  };
  const waveO = showHide(b, 1300, 2800, 250);
  const face = (name: string) => (name === "Yusuf" ? assets.faces[0] : assets.faces[1]);

  return (
    <div className={s.scene} style={{ opacity: o, transform: `translateY(${(1 - enter) * 10}px)` }}>
      <div className={s.abs} style={{ left: 214, top: 58, display: "flex", gap: 8, alignItems: "center", color: "var(--sp-muted)", fontSize: 13 }}>
        <Icon name="back" size={14} /> {L.back}
      </div>
      <div className={s.abs} style={{ left: 214, top: 86, display: "flex", gap: 4, padding: 3, borderRadius: 10, border: "1px solid var(--sp-line)" }}>
        <span className={`${s.chip} ${s.chipOn}`} style={{ border: 0 }}>
          <Icon name="doc" size={13} /> {L.tabs[0]}
        </span>
        <span className={s.chip} style={{ border: 0, background: "transparent" }}>
          {L.tabs[1]}
        </span>
      </div>

      <div className={s.card} style={{ left: 214, top: 134, width: 546, height: 506 }} />
      {L.lines.map(([speaker, line], i) => {
        const top = 146 + i * 98;
        const a = 250 + i * 260;
        const appear = out(prog(b, a, a + 250));
        if (appear <= 0) return null;
        const on = playing && seg === i;
        const spoken = speaker !== "narr";
        const voiced = b >= 1300 + i * 220;
        return (
          <div key={i} className={`${s.row} ${on ? s.rowOn : ""}`} style={{ top, height: 90, opacity: appear }}>
            {on && <div className={s.rowBar} />}
            <div className={`${s.tc} ${s.mono} ${on ? "" : s.tcDim}`} style={{ left: 18, top: 14 }}>
              0:{String(i * 4).padStart(2, "0")}
            </div>
            <div className={s.abs} style={{ left: 76, top: 12, display: "flex", gap: 7, alignItems: "center" }}>
              {spoken ? (
                <>
                  <img src={face(speaker)} alt="" style={{ width: 18, height: 18, borderRadius: 9, objectFit: "cover" }} />
                  <span className={`${s.tag} ${s.tagAccent}`}>{speaker.toUpperCase()}</span>
                </>
              ) : (
                <span className={s.tag}>{L.narr}</span>
              )}
              {voiced && <Icon name="volume" size={12} style={{ color: "var(--sp-faint)", opacity: out(prog(b, 1300 + i * 220, 1500 + i * 220)) }} />}
            </div>
            <div className={s.abs} style={{ left: 76, top: 40, fontSize: 14.5, fontStyle: spoken ? "italic" : undefined, whiteSpace: "nowrap" }}>
              {spoken ? `“${typed(line, b, a, a + 400)}”` : typed(line, b, a, a + 400)}
            </div>
            {b >= 2600 + i * 250 && (
              <img
                src={assets.frames[i]}
                alt=""
                style={{ position: "absolute", left: 470, top: 10, width: 40, height: 70, borderRadius: 6, objectFit: "cover", opacity: out(prog(b, 2600 + i * 250, 2900 + i * 250)) }}
              />
            )}
          </div>
        );
      })}

      <div className={s.card} style={{ left: 780, top: 66, width: 316, height: 574 }} />
      <div className={`${s.abs} ${s.mono}`} style={{ left: 798, top: 82, fontSize: 11, letterSpacing: "0.22em", color: "var(--sp-faint)" }}>
        {L.output}
      </div>
      <div className={`${s.status} ${s.mono}`} style={{ right: 1120 - 1080, top: 81, color: ready ? "var(--sp-green)" : "var(--sp-muted)" }}>
        <span className={s.dot} style={{ background: ready ? "var(--sp-green)" : "var(--sp-accent)", opacity: ready ? 1 : 0.5 + 0.5 * Math.abs(Math.sin(b / 300)) }} />
        {L.statuses[statusIdx]}
      </div>
      <Phone
        x={839}
        y={106}
        w={198}
        h={352}
        src={frameIn > 0 ? assets.frames[seg] : undefined}
        reveal={frameIn}
        kb={playing ? 0.3 + local * 0.5 : 0.2}
        words={words}
        hi={L.hi[seg]}
        wordIn={wordIn}
        style={1}
        wave={waveO}
        phase={b}
        progress={p >= 0 ? clamp(p / (5 * SEG)) : undefined}
      />
      {playing && (
        <div className={s.voice} style={{ left: 847, top: 114 }}>
          {who === "narr" ? (
            <>
              <Icon name="mic" size={11} /> {L.narr.charAt(0) + L.narr.slice(1).toLowerCase()}
            </>
          ) : (
            <>
              <img src={face(who)} alt="" style={{ width: 14, height: 14, borderRadius: 7, objectFit: "cover" }} /> {who}
            </>
          )}
        </div>
      )}
      {(["image", "mic", "film", "type"] as const).map((ic, i) => {
        const done = b >= stepDone[i];
        const active = b >= stepStart[i] && !done;
        return (
          <div key={ic} className={`${s.step} ${done ? s.stepDone : ""}`} style={{ left: 798, top: 474 + i * 26, width: 280 }}>
            <Icon name={ic} size={14} />
            {L.steps[i]}
            <span className={s.stepRight}>
              {done ? (
                <span className={s.tick} style={{ transform: `scale(${back(prog(b, stepDone[i], stepDone[i] + 250))})` }}>
                  <Icon name="check" size={10} style={{ strokeWidth: 3 }} />
                </span>
              ) : active ? (
                <span className={s.spinner} />
              ) : (
                <span className={s.waiting} />
              )}
            </span>
          </div>
        );
      })}
      <div className={`${s.btn} ${s.btnGhost}`} style={{ left: 798, top: 586, width: 134, opacity: ready ? 1 : 0.4, fontWeight: 500, fontSize: 12.5 }}>
        <Icon name="download" size={13} /> {L.download}
      </div>
      <div className={`${s.btn} ${s.btnAccent}`} style={{ left: 944, top: 586, width: 134, opacity: ready ? 1 : 0.4 }}>
        <Icon name="send" size={13} /> {L.share}
      </div>
    </div>
  );
}
