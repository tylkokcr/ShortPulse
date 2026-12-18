// Copies the site's own example videos into public/ for the ad to use.
// They live in frontend/public and are not duplicated in git.
import { copyFileSync, mkdirSync } from "node:fs";
const F = "../frontend/public";
const files = [];
for (const l of ["en", "tr", "pl"])
  files.push(`series/xmas-${l}.mp4`, `series/story-${l}.mp4`, `showcase/whatif-${l}.mp4`,
    `showcase/octo-${l}.mp4`, `showcase/beat-energetic-${l}.mp4`);
mkdirSync("public", { recursive: true });
for (const f of files) copyFileSync(`${F}/${f}`, `public/${f.split("/").pop()}`);
console.log(`copied ${files.length} videos`);
