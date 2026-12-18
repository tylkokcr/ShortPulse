// Composes the ad's music with ElevenLabs Music, cut to the ad's scenes:
// quiet under the voice, a riser into the reveal at 16.5 s, a full drop,
// and an ending on the logo. Writes public/ad-music.mp3.
import { existsSync, readFileSync, writeFileSync } from "node:fs";

const env = readFileSync(".env.local", "utf8");
const key = env.match(/^ELEVENLABS_API_KEY=(.+)$/m)[1].trim();
const out = process.argv[2] ?? "public/ad-music.mp3";
if (existsSync(out)) process.exit(0);

const plan = {
  positive_global_styles: ["modern tech product commercial", "clean electronic pop", "confident", "uplifting", "120 bpm", "instrumental"],
  negative_global_styles: ["vocals", "lyrics", "lo-fi", "orchestral", "dark", "aggressive"],
  sections: [
    { section_name: "Intro", positive_local_styles: ["soft pulsing synth", "light plucks", "sparse"], negative_local_styles: ["drums"], duration_ms: 3000, lines: [] },
    { section_name: "Groove", positive_local_styles: ["steady minimal beat", "muted kick", "airy pads", "leaves room for a voice-over"], negative_local_styles: ["busy melody", "loud"], duration_ms: 10500, lines: [] },
    { section_name: "Build", positive_local_styles: ["rising snare roll", "filter sweep up", "tension"], negative_local_styles: [], duration_ms: 3000, lines: [] },
    { section_name: "Drop", positive_local_styles: ["full energetic beat", "bright synth hook", "punchy bass", "euphoric"], negative_local_styles: [], duration_ms: 10500, lines: [] },
    { section_name: "Outro", positive_local_styles: ["final hit", "short bright resolve", "ends cleanly"], negative_local_styles: ["fade loop"], duration_ms: 3000, lines: [] },
  ],
};

const res = await fetch("https://api.elevenlabs.io/v1/music?output_format=mp3_44100_192", {
  method: "POST",
  headers: { "xi-api-key": key, "Content-Type": "application/json" },
  body: JSON.stringify({ composition_plan: plan, model_id: "music_v1" }),
});
if (!res.ok) {
  console.error(res.status, (await res.text()).slice(0, 400));
  process.exit(1);
}
writeFileSync(out, Buffer.from(await res.arrayBuffer()));
console.log("ok", out);
