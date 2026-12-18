// Generates the voice-over lines with ElevenLabs into public/vo/<lang>/.
// `node vo.mjs en [voiceId]` — skips lines that already exist.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const env = existsSync(".env.local") ? readFileSync(".env.local", "utf8") : "";
const key = (env.match(/^ELEVENLABS_API_KEY=(.+)$/m)?.[1] ?? "").trim();
// Native speakers for TR and PL (ElevenLabs voice library, added to the
// account 2026-12-18): Brian reading Turkish was mispronounced.
const VOICES = { en: "nPczCjzI2devNBz1zQrb", tr: "IuRRIAcbQK5AQk1XevPj", pl: "zzBTsLBFM6AOJtkr1e9b" };
const MODELS = { en: "eleven_multilingual_v2", tr: "eleven_v3", pl: "eleven_v3" };
const [lang = "en"] = process.argv.slice(2);
const voice = VOICES[lang];

export const LINES = {
  en: [
    "You have an idea? One sentence is enough.",
    "ShortPulse writes the plan: the story, the characters, the cost.",
    "And nothing is made until you say yes.",
    "Voice, pictures, captions, music.",
    "Same faces, in every shot.",
    "And a lot more.",
    "Write one sentence. Get a video. Start free at shortpulse.app",
  ],
  tr: [
    "Bir fikrin mi var? Tek cümle yeter.",
    "ShortPulse planı yazar: hikâyeyi, karakterleri, maliyeti.",
    "Ve sen onaylamadan hiçbir şey üretilmez.",
    "Ses, görseller, altyazı, müzik.",
    "Her karede aynı yüzler.",
    "Ve çok daha fazlası.",
    "Bir cümle yaz, videonu al. Hemen ücretsiz başla: shortpulse nokta app.",
  ],
  pl: [
    "Masz pomysł? Wystarczy jedno zdanie.",
    "ShortPulse pisze plan: historię, postacie, koszt.",
    "I nic nie powstaje, dopóki tego nie zatwierdzisz.",
    "Głos, obrazy, napisy, muzyka.",
    "Te same twarze w każdym ujęciu.",
    "I dużo więcej.",
    "Jedno zdanie, jeden film. Zacznij za darmo: shortpulse kropka app.",
  ],
};

mkdirSync(`public/vo/${lang}`, { recursive: true });
for (const [i, text] of LINES[lang].entries()) {
  const out = `public/vo/${lang}/${i}.mp3`;
  if (existsSync(out)) continue;
  const res = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${voice}?output_format=mp3_44100_128`, {
    method: "POST",
    headers: { "xi-api-key": key, "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      model_id: MODELS[lang],
      language_code: lang,
      voice_settings:
        MODELS[lang] === "eleven_v3"
          ? { stability: 0.5, similarity_boost: 0.8 }
          : { stability: 0.5, similarity_boost: 0.8, style: 0.3, use_speaker_boost: true },
    }),
  });
  if (!res.ok) {
    console.error(i, res.status, (await res.text()).slice(0, 300));
    process.exit(1);
  }
  writeFileSync(out, Buffer.from(await res.arrayBuffer()));
  console.log("ok", i);
}
