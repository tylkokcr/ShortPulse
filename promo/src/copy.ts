/**
 * Everything the ad says, per language. The plan card is the real plan
 * the studio drew for each language's Christmas video (live projects of
 * 2026-12-17, see frontend/public/series/xmas-*), shortened to fit, and
 * every claim is one the product makes good on: a plan you approve before
 * anything is spent, the same people in every shot, 50 free credits.
 */
export type Lang = "en" | "tr" | "pl";

export interface Character {
  name: string;
  about: string;
  traits: string[];
  face?: string;
}

export interface Copy {
  hook: [string, string];
  composerTitle: string;
  topic: string;
  makePlan: string;
  planning: string;
  planMeta: string;
  planTitle: string;
  planStory: string;
  characters: Character[];
  approve: string;
  credits: string;
  approveNote: string;
  making: string;
  steps: string[];
  resultTitle: [string, string];
  resultSub: string;
  more: string;
  formats: string[];
  ctaLine: string;
  ctaButton: string;
}

export const COPY: Record<Lang, Copy> = {
  en: {
    hook: ["One sentence.", "A whole video."],
    composerTitle: "What do you want to make?",
    topic:
      "Christmas Eve: a little girl swaps the name tags so her grumpy old neighbour finally gets a present.",
    makePlan: "Make a plan",
    planning: "Planning…",
    planMeta: "Plan · Short · Photoreal",
    planTitle: "The Present Across the Street",
    planStory:
      "Lily sees that Mr. Bell has no tree and no presents. She swaps two name tags and leaves one box on his porch…",
    characters: [
      { name: "Lily", about: "8 years old", traits: ["Kind-hearted", "Mischievous"], face: "face-lily.jpg" },
      { name: "Mr. Bell", about: "72 years old", traits: ["Grumpy", "Lonely"], face: "face-bell.jpg" },
      { name: "Daniel", about: "Lily's dad · 38", traits: ["Loving"] },
    ],
    approve: "Approve and make it",
    credits: "14",
    approveNote: "Nothing is made until you approve it.",
    making: "Making your video",
    steps: ["Script", "Voice & timing", "Pictures", "Captions & music"],
    resultTitle: ["Same faces", "in every shot."],
    resultSub: "Captions, voice and music, ready to post.",
    more: "And a lot more.",
    formats: ["What if?", "Stories", "Captions in any language", "Edits to the beat"],
    ctaLine: "Write one sentence. Get a video.",
    ctaButton: "Start free · 50 credits",
  },
  tr: {
    hook: ["Tek cümle.", "Koca bir video."],
    composerTitle: "Ne yapmak istiyorsun?",
    topic:
      "Yılbaşı gecesi: 30 yıldır aynı numaradan piyango bileti alan Hasan dede. Torunu bileti yanlışlıkla çöpe atıyor.",
    makePlan: "Planı hazırla",
    planning: "Plan hazırlanıyor…",
    planMeta: "Plan · Kısa · Fotogerçekçi",
    planTitle: "Çöpteki Şans",
    planStory:
      "Hasan dede biletini televizyonun yanına koyar. Efe masayı toplarken onu eski bir kâğıt sanıp çöpe atar. Çekiliş başlıyor…",
    characters: [
      { name: "Hasan Dede", about: "72 yaşında", traits: ["Titiz", "Umutlu"], face: "face-hasan.jpg" },
      { name: "Efe", about: "12 yaşında", traits: ["Meraklı", "Telaşlı"], face: "face-efe.jpg" },
    ],
    approve: "Onayla ve üret",
    credits: "14",
    approveNote: "Sen onaylamadan hiçbir şey üretilmez.",
    making: "Videon hazırlanıyor",
    steps: ["Senaryo", "Ses ve zamanlama", "Görseller", "Altyazı ve müzik"],
    resultTitle: ["Her karede", "aynı yüzler."],
    resultSub: "Altyazı, ses ve müzik hazır; paylaşmaya hazır.",
    more: "Ve çok daha fazlası.",
    formats: ["Ne olurdu?", "Hikâyeler", "Her dilde altyazı", "Ritme göre edit"],
    ctaLine: "Bir cümle yaz. Videonu al.",
    ctaButton: "Ücretsiz başla · 50 kredi",
  },
  pl: {
    hook: ["Jedno zdanie.", "Cały film."],
    composerTitle: "Co chcesz stworzyć?",
    topic:
      "Wigilia: babcia jak co roku zostawia puste miejsce przy stole. Nagle ktoś puka do drzwi.",
    makePlan: "Przygotuj plan",
    planning: "Planuję…",
    planMeta: "Plan · Krótki · Fotorealizm",
    planTitle: "Puste miejsce przy wigilijnym stole",
    planStory:
      "Babcia Helena jak co roku nakrywa jedno miejsce więcej. Kuba jest pewien, że nikt nie przyjdzie. Za oknem śnieżyca…",
    characters: [
      { name: "Helena", about: "72 lata", traits: ["Ciepła", "Niezłomna"], face: "face-helena.jpg" },
      { name: "Kuba", about: "16 lat", traits: ["Sceptyczny", "Dociekliwy"], face: "face-kuba.jpg" },
    ],
    approve: "Zatwierdź i stwórz",
    credits: "14",
    approveNote: "Nic nie powstaje, dopóki nie zatwierdzisz.",
    making: "Tworzę twój film",
    steps: ["Scenariusz", "Głos i timing", "Obrazy", "Napisy i muzyka"],
    resultTitle: ["Te same twarze", "w każdym ujęciu."],
    resultSub: "Napisy, głos i muzyka, gotowe do publikacji.",
    more: "I dużo więcej.",
    formats: ["Co by było, gdyby?", "Historie", "Napisy w każdym języku", "Montaż do rytmu"],
    ctaLine: "Napisz jedno zdanie. Dostań film.",
    ctaButton: "Zacznij za darmo · 50 kredytów",
  },
};
