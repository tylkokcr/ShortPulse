// Renders the ad: `npm run render -- en vertical` (or "all" for either).
// A limiter pass follows, because music plus effects peak at 0 dB.
import { execFileSync } from "node:child_process";
import { rmSync } from "node:fs";
const [lang = "en", shape = "vertical"] = process.argv.slice(2);
const langs = lang === "all" ? ["en", "tr", "pl"] : [lang];
const shapes = shape === "all" ? ["vertical", "horizontal"] : [shape];
for (const l of langs)
  for (const s of shapes) {
    const raw = `out/raw-${l}-${s}.mp4`;
    execFileSync("npx", ["remotion", "render", "src/index.ts", `ad-${l}-${s}`, raw, "--crf", "18"], { stdio: "inherit" });
    execFileSync("ffmpeg", ["-v", "error", "-y", "-i", raw, "-c:v", "copy", "-af", "volume=1.45,alimiter=limit=0.85:level=false",
      "-c:a", "aac", "-b:a", "192k", `out/shortpulse-ad-${l}-${s}.mp4`], { stdio: "inherit" });
    rmSync(raw);
  }
