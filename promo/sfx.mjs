// Generates the ad's sound effects with ElevenLabs into public/sfx/.
// Needs ELEVENLABS_API_KEY in .env.local (gitignored). Skips files that exist.
import { existsSync, readFileSync, writeFileSync } from "node:fs";

const env = existsSync(".env.local") ? readFileSync(".env.local", "utf8") : "";
const key = (env.match(/^ELEVENLABS_API_KEY=(.+)$/m)?.[1] ?? process.env.ELEVENLABS_API_KEY ?? "").trim();
if (!key) {
  console.error("No ELEVENLABS_API_KEY in .env.local");
  process.exit(1);
}

const SFX = {
  whoosh: [1, "Fast airy whoosh transition, clean, modern UI"],
  typing: [3, "Soft laptop keyboard typing, quiet, steady rhythm"],
  click: [0.5, "Crisp single mouse click, subtle UI button press"],
  pop: [0.5, "Soft UI pop, card appearing, gentle and friendly"],
  tick: [0.5, "Tiny bright checkmark tick, success UI sound"],
  rise: [2, "Short cinematic riser building tension, ends abruptly"],
  impact: [1.5, "Deep soft cinematic hit with sparkle tail, reveal moment"],
  chime: [1.5, "Warm bright logo chime, short, premium brand sting"],
};

for (const [name, [duration_seconds, text]] of Object.entries(SFX)) {
  const out = `public/sfx/${name}.mp3`;
  if (existsSync(out)) continue;
  const res = await fetch("https://api.elevenlabs.io/v1/sound-generation", {
    method: "POST",
    headers: { "xi-api-key": key, "Content-Type": "application/json" },
    body: JSON.stringify({ text, duration_seconds, prompt_influence: 0.5 }),
  });
  if (!res.ok) {
    console.error(name, res.status, (await res.text()).slice(0, 200));
    process.exit(1);
  }
  writeFileSync(out, Buffer.from(await res.arrayBuffer()));
  console.log("ok", name);
}
