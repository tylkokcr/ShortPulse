# ShortPulse ad

The 30-second ad, drawn in code with [Remotion](https://remotion.dev):
Turkish, English and Polish, each 9:16 and 16:9.

```sh
npm install
npm run render -- all all       # or: npm run render -- tr vertical
npm run studio                  # preview and scrub in the browser
```

Output goes to `out/shortpulse-ad-<lang>-<shape>.mp4`, after a limiter pass.

- **Words**: `src/copy.ts` (on screen) and `vo.mjs` (spoken).
- **Timing**: `src/Ad.tsx`. Scene frames in `S`, effects in `SFX`, voice
  lines in `VO` with their measured lengths.
- **Footage**: the site's own example videos, copied from
  `frontend/public` by `npm run sync`. Faces on the plan cards are cut from
  the Christmas videos.
- **Audio**: all ElevenLabs, already generated and committed. To make new
  audio, put `ELEVENLABS_API_KEY=` in `.env.local` (gitignored) and run
  `sfx.mjs`, `vo.mjs <lang>` or `music.mjs`. Each script skips files that
  already exist, so delete the one to redo. The key needs Text to Speech,
  Sound Effects and Music; Voices Write too, to add a library voice.
  After a new voice line, re-measure it and update `VO` in `Ad.tsx`.
