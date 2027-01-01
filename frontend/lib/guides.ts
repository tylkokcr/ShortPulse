/**
 * Pages for people searching for what ShortPulse does (January 2027).
 *
 * Google was already the one channel bringing visitors — 69 of ~140 in a
 * fortnight — yet the site had one indexable page, and that page renders
 * in the browser. Each guide answers one search in plain, server-rendered
 * English, shows real videos made with the service, and ends at sign-up.
 *
 * English only, like /privacy: 84% of visitors read the English site, and
 * a thin machine translation of a page written for search does more harm
 * than good. Every claim here is checked against the code it describes:
 * the credits against backend services/credits.py, the platforms against
 * services/social. Change one and change the other.
 */

export type GuideVideo = { src: string; caption: string };

export type Guide = {
  slug: string;
  /** <title>, about 60 characters. */
  title: string;
  /** Meta description, about 155 characters. */
  description: string;
  h1: string;
  intro: string;
  videos: GuideVideo[];
  steps: { title: string; body: string }[];
  points: { title: string; body: string }[];
  faq: { q: string; a: string }[];
};

// Facts the pages share, said the same way everywhere.
const FREE = "50 free credits when you sign up, no card needed";
const PRICE =
  "A short story video with AI-drawn scenes costs 14 credits. Credits are bought once, never expire, and nothing renews every month.";

const STORY_VIDEOS: GuideVideo[] = [
  { src: "/series/xmas-en", caption: "A Christmas story, planned and voiced from one sentence" },
  { src: "/series/story-en", caption: "A first-person story with its own cast" },
  { src: "/art-styles/anime", caption: "The same kind of story, drawn as anime" },
];

export const GUIDES: Guide[] = [
  {
    slug: "ai-story-video-generator",
    title: "AI Story Video Generator — one sentence to a short video",
    description:
      "Write one sentence and get a narrated short story video: characters, voices, drawn scenes and captions, ready for TikTok, Reels and Shorts. 50 free credits.",
    h1: "An AI story video generator that starts from one sentence",
    intro:
      "Type the story you want — a twist, a thriller, a family drama — and ShortPulse plans it: who is in it, where it happens, what each scene shows and who says which line. You read the plan, change what you like, and only then is anything made. A minute later you have a vertical video with narration, character voices and captions.",
    videos: STORY_VIDEOS,
    steps: [
      {
        title: "Write the idea",
        body: "One sentence is enough. Stuck? The idea button writes one for you.",
      },
      {
        title: "Approve the plan",
        body: "You see the characters, their voices, the art style, the length and the price before a single credit is spent.",
      },
      {
        title: "Download or post",
        body: "An MP4 with burned-in captions and no watermark. Post it to YouTube straight away or plan it for later.",
      },
    ],
    points: [
      {
        title: "The same faces in every scene",
        body: "Each character is drawn once and kept, so the woman in scene one is the woman in scene twenty.",
      },
      {
        title: "More than one voice",
        body: "A narrator plus a voice per character, acted with the line's mood rather than read flat.",
      },
      {
        title: "On-screen story devices",
        body: "Name cards, time jumps like “3 hours earlier”, phone messages and a choice at the end that asks viewers to comment.",
      },
      {
        title: "Ten languages",
        body: "Narration, voices and captions in English, Turkish, Polish, German, Spanish and more.",
      },
    ],
    faq: [
      {
        q: "How long are the videos?",
        a: "You choose short, medium or long when you plan; a short story runs about a minute, which suits TikTok, Reels and Shorts.",
      },
      {
        q: "Do I own what I make?",
        a: "Yes. There is no watermark and no licence back to us, and you may use the videos commercially.",
      },
      { q: "What does it cost?", a: `${FREE}. ${PRICE}` },
      {
        q: "Can I fix a scene I don't like?",
        a: "Yes. On the video's page each scene can be redrawn, and the captions, text and music can be edited.",
      },
    ],
  },
  {
    slug: "faceless-youtube-shorts-maker",
    title: "Faceless YouTube Shorts Maker — no camera, no voice",
    description:
      "Make faceless YouTube Shorts from a sentence: AI voiceover, drawn or stock scenes, captions, and scheduled uploads to your channel. Start with 50 free credits.",
    h1: "Faceless YouTube Shorts without filming or recording your voice",
    intro:
      "A faceless channel lives on volume and consistency. ShortPulse turns a topic into a finished vertical video — script, voiceover, scenes and captions — and can upload it to your YouTube channel at the hour you pick. You never appear on camera and never record a word.",
    videos: [
      { src: "/showcase/whatif-en", caption: "A “What if?” short, a format that invites comments" },
      { src: "/series/story-en", caption: "A narrated story with character voices" },
      { src: "/showcase/octo-en", caption: "A fact video with captions in the viewer's language" },
    ],
    steps: [
      { title: "Pick a topic", body: "A story, a fact, a question. The idea button suggests one when you are out." },
      {
        title: "Check the plan",
        body: "Voices, style, length and price are shown first; nothing is made until you approve it.",
      },
      {
        title: "Plan the upload",
        body: "Connect your channel once, then publish now or choose a day and time. ShortPulse uploads it then.",
      },
    ],
    points: [
      {
        title: "A voice that is not yours",
        body: "Natural narration and distinct character voices, with the emotion of each line.",
      },
      {
        title: "Captions that are part of the video",
        body: "Word-by-word captions burned in, readable with the sound off — how most Shorts are watched.",
      },
      {
        title: "A posting calendar",
        body: "Schedule a week of Shorts in one sitting and see them by day in the planner.",
      },
      {
        title: "Series that continue",
        body: "Story series keep the same characters from one episode to the next, a reason to follow the channel.",
      },
    ],
    faq: [
      {
        q: "Does it upload to YouTube for me?",
        a: "Yes. Connect your channel and publish immediately or at a time you choose. ShortPulse asks only for permission to upload, nothing else on your channel.",
      },
      {
        q: "Is AI content allowed on YouTube?",
        a: "Yes, with disclosure of realistic synthetic content. You stay responsible for what you post and for following YouTube's policies.",
      },
      { q: "How much does a Short cost?", a: `${FREE}. ${PRICE}` },
      {
        q: "Can I use my own script?",
        a: "Yes. Paste your script instead of a topic and the voiceover reads it as written.",
      },
    ],
  },
  {
    slug: "text-to-video-for-tiktok",
    title: "Text to Video for TikTok — vertical videos from a sentence",
    description:
      "Turn text into a vertical TikTok video with AI narration, scenes and word-by-word captions in under a few minutes. No editing, no watermark, 50 free credits.",
    h1: "Text to video for TikTok, Reels and Shorts",
    intro:
      "Write a line of text and get back a 9:16 video built for the feed: a hook in the first seconds, narration, scenes that match what is being said, and captions that pop word by word. Download it, or send it to your TikTok as a draft to add a sound and post.",
    videos: [
      { src: "/series/xmas-en", caption: "A story told in under a minute" },
      { src: "/showcase/whatif-en", caption: "A question that keeps people watching" },
      { src: "/art-styles/clay", caption: "The claymation art style" },
    ],
    steps: [
      { title: "Type your text", body: "A topic, a story idea or a full script." },
      {
        title: "Approve what will be made",
        body: "The plan shows the scenes, voices and price; change anything before it is made.",
      },
      {
        title: "Post it",
        body: "Download the MP4 or send it to TikTok, where it waits in your drafts.",
      },
    ],
    points: [
      { title: "Made for vertical", body: "9:16 at 1080×1920, text kept clear of the app's buttons." },
      {
        title: "Captions that hold attention",
        body: "Word-by-word highlighted captions, burned into the video.",
      },
      {
        title: "Eight art styles",
        body: "Anime, 3D cartoon, claymation, comic, flat cartoon, vector, pixel art and photoreal, or real stock footage.",
      },
      {
        title: "Your own videos too",
        body: "Upload a video to caption it, dub it into another language, or cut a long one into clips.",
      },
    ],
    faq: [
      {
        q: "Does it post to TikTok automatically?",
        a: "It sends the video to your TikTok inbox as a draft; you open TikTok to pick a sound and post. YouTube uploads can be fully automatic.",
      },
      { q: "Is there a watermark?", a: "No, not on any plan." },
      { q: "What does it cost?", a: `${FREE}. ${PRICE}` },
      {
        q: "Which languages can it speak?",
        a: "Ten, including English, Spanish, German, Polish and Turkish, for the narration and the captions.",
      },
    ],
  },
  {
    slug: "ai-animated-story-video",
    title: "AI Animated Story Video — anime, 3D, clay and comic styles",
    description:
      "Create animated short story videos with AI: consistent characters in anime, 3D cartoon, clay or comic style, with voices and captions. Try it with 50 free credits.",
    h1: "AI animated story videos in the style you like",
    intro:
      "Pick a look — anime, 3D cartoon, claymation, comic — and ShortPulse draws your story in it, keeping every character the same from the first scene to the last. Choose animated mode and the scenes move: real continuous motion, not a photo sliding across the screen.",
    videos: [
      { src: "/art-styles/toon3d", caption: "3D cartoon" },
      { src: "/art-styles/anime", caption: "Anime" },
      { src: "/art-styles/comic", caption: "Comic" },
    ],
    steps: [
      { title: "Describe the story", body: "Who it is about and what happens, in a sentence." },
      {
        title: "Choose the look",
        body: "Pick an art style, and drawn scenes or fully animated ones.",
      },
      {
        title: "Approve and watch",
        body: "See the cast and the price first. Animated mode takes a few minutes longer.",
      },
    ],
    points: [
      {
        title: "Characters that stay themselves",
        body: "Faces, hair and clothes are fixed once and reused in every scene.",
      },
      {
        title: "Drawn or animated",
        body: "Drawn scenes are quick and cheap; in animated scenes people move and the speaking character's lips follow the voice.",
      },
      {
        title: "A free animated preview",
        body: "Every account can render the first scenes of one planned story animated, free, before deciding.",
      },
      {
        title: "Voices for each character",
        body: "Children, adults and the narrator each get a voice that fits them.",
      },
    ],
    faq: [
      {
        q: "How much does an animated video cost?",
        a: "Animated mode costs more than drawn scenes because every second is generated as video; the plan shows the exact price before you approve. Drawn story videos start at 14 credits.",
      },
      {
        q: "Which styles are there?",
        a: "Anime, 3D cartoon, claymation, comic, flat cartoon, vector, pixel art and photoreal.",
      },
      { q: "Can I try it for free?", a: `${FREE}, plus one free animated preview of a planned story.` },
      {
        q: "Who owns the video?",
        a: "You do. No watermark, commercial use allowed.",
      },
    ],
  },
  {
    slug: "what-if-video-generator",
    title: "What If Video Generator — questions that get comments",
    description:
      "Make “What if?” videos with AI: ask a question and get a narrated short with maps, counters and scenes that follow the consequences. 50 free credits to start.",
    h1: "A “What if?” video generator",
    intro:
      "“What if the Moon disappeared?” “What if your country vanished overnight?” Questions like these keep people watching to the end and arguing in the comments. Ask one and ShortPulse writes the chain of consequences, draws each step and adds maps, counters and captions.",
    videos: [
      { src: "/showcase/whatif-en", caption: "A What if? video, made from one question" },
      { src: "/series/xmas-en", caption: "Stories work the same way" },
      { src: "/art-styles/flat", caption: "The flat illustration style" },
    ],
    steps: [
      { title: "Ask the question", body: "Anything: a place, a planet, a law of physics, history." },
      { title: "See the plan", body: "The consequences in order, the look and the price." },
      { title: "Post and ask viewers", body: "End on a question and let the comments suggest the next one." },
    ],
    points: [
      { title: "Maps and counters", body: "A country can fade off the map while a counter shows the years passing." },
      {
        title: "A series loop",
        body: "Make the country or idea commenters ask for, and the format feeds itself.",
      },
      { title: "In the viewer's language", body: "Ten languages for narration and captions." },
      { title: "Ready to post", body: "Vertical, captioned, no watermark." },
    ],
    faq: [
      { q: "What does it cost?", a: `${FREE}. ${PRICE}` },
      {
        q: "Are the facts checked?",
        a: "The script is written by an AI and framed as a thought experiment; check anything you present as fact before posting.",
      },
      {
        q: "Can I choose the style?",
        a: "Yes: eight drawn styles or real stock footage.",
      },
      { q: "Can it post for me?", a: "To YouTube, at once or on a schedule; to TikTok as a draft." },
    ],
  },
];

export const guideBySlug = (slug: string) => GUIDES.find((g) => g.slug === slug);
