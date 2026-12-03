"""Info graphics for fact-driven videos ("what if?"): a running list of what
the viewer just learned, a counter, and stamps on the big moments.

Drawn as ASS events in the caption file rather than as a separate ffmpeg
pass — libass already burns the captions, so the graphics cost nothing in
render time and survive an edit's re-burn (services/editing.py rebuilds
them from the stored script). The data comes from the script itself: the
model that writes a line also names its list label, icon and stamp, so the
graphics always describe what is being said.

Sound effects for the same moments are mixed into each scene's voice track
(`mix_scene_sfx`) — before the clips are cut, so they too survive an edit.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from app.schemas.project import GraphicCounter, Scene, SceneGraphic

# Icons the script may name, drawn from the monochrome Noto Emoji font
# (assets/fonts, OFL) in the caption highlight colour. A fixed list, so the
# model picks a word rather than a glyph and nothing unrenderable arrives.
ICONS: dict[str, str] = {
    "apple": "🍎", "fruit": "🍇", "vegetable": "🥕", "chicken": "🍗", "meat": "🍖",
    "fish": "🐟", "bread": "🍞", "wheat": "🌾", "cheese": "🧀", "chocolate": "🍫",
    "sweets": "🍬", "coffee": "☕", "tea": "🍵", "drink": "🥤", "wine": "🍷",
    "plane": "✈", "train": "🚆", "ship": "🚢", "car": "🚗", "truck": "🚚",
    "road": "🛣", "port": "⚓", "factory": "🏭", "mine": "⛏", "oil": "🛢",
    "energy": "⚡", "money": "💰", "phone": "📱", "computer": "💻", "game": "🎮",
    "film": "🎬", "music": "🎵", "book": "📖", "furniture": "🛋", "house": "🏠",
    "city": "🏙", "tree": "🌳", "forest": "🌲", "flower": "🌷", "animal": "🐾",
    "bird": "🐦", "insect": "🐝", "water": "💧", "sea": "🌊", "mountain": "⛰",
    "sun": "☀", "moon": "🌙", "star": "⭐", "fire": "🔥", "snow": "❄",
    "gem": "💎", "sport": "⚽", "science": "🔬", "medicine": "💊", "clothes": "👕",
    "gift": "🎁", "clock": "⏰", "people": "👥", "language": "💬", "art": "🎨",
    "nut": "🌰", "bridge": "🌉", "pipeline": "🛢", "rocket": "🚀", "ice": "🧊",
}

ICON_FONT = "Noto Emoji"

# The list stops growing here: past eight rows it reaches the captions.
MAX_ROWS = 8


@dataclass
class Plan:
    """What a render draws besides captions."""

    counter: GraphicCounter | None = None
    title: str | None = None
    tag: str | None = None
    # The punch, flash and whoosh on every cut. Not on a story: at 45 shots
    # an episode it was a flash every three seconds under a quiet drama.
    effects: bool = True
    # The counter moves the whole way through, as a story's clock or tally
    # does, rather than in one burst after the first scene.
    gradual: bool = False
    # Headlines shown as a passing badge (their shot, at least BADGE_MS)
    # rather than held to the next one: "MINUTES EARLIER" stayed up to the
    # end of a planned story that had long since come back to now.
    badge_labels: bool = False


BADGE_MS = 3500


def enabled(config) -> bool:
    """Whether a project draws info graphics: as asked, or by its format —
    "what if?" writes the data for them, a free topic does not."""
    if config.info_graphics is not None:
        return bool(config.info_graphics)
    # A planned story's labels ("3 WEEKS EARLIER") are graphics too.
    return bool(getattr(config, "structured_story", False)) or str(config.script_format) in (
        "what_if", "outbreak", "story",
    )


def plan_for(project) -> Plan | None:
    """The graphics a finished project draws, from its stored script; None
    when it draws none."""
    return plan_from(project.config, project.script)


def plan_from(config, script) -> Plan | None:
    if not script or not enabled(config):
        return None
    series = str(getattr(config, "script_format", "")) in ("outbreak", "story")
    if not (script.counter or series or any(s.graphic for s in script.scenes)):
        return None
    language = str(getattr(config, "language", "en"))
    structured = bool(getattr(config, "structured_story", False))
    fmt = str(getattr(config, "script_format", ""))
    tag: str | None
    if fmt in ("outbreak", "story"):
        tag = _SERIES_TAG.get(language, _SERIES_TAG["en"]).format(n=script.episode)
    elif fmt == "what_if":
        tag = _TAG.get(language, _TAG["en"])
    else:
        # A free topic planned as a story may be a true one: no label.
        tag = None
    return Plan(
        counter=script.counter,
        title=script.tally_title,
        tag=tag,
        # No flash and whoosh on every cut of a story: a shot every three
        # seconds made it a strobe under a quiet scene.
        effects=fmt != "story" and not structured,
        gradual=structured,
        badge_labels=structured,
    )


# The same label on a series, with the episode.
_SERIES_TAG = {
    "tr": "KURGU · BÖLÜM {n}", "en": "FICTION · EPISODE {n}", "pl": "FIKCJA · ODCINEK {n}",
    "de": "FIKTION · FOLGE {n}", "es": "FICCIÓN · EPISODIO {n}", "fr": "FICTION · ÉPISODE {n}",
    "pt": "FICÇÃO · EPISÓDIO {n}", "it": "FINZIONE · EPISODIO {n}", "ru": "ВЫМЫСЕЛ · СЕРИЯ {n}",
}

# The honesty label in the corner of every "what if?" video.
_TAG = {
    "tr": "KURGUSAL SENARYO", "en": "HYPOTHETICAL", "pl": "SCENARIUSZ FIKCYJNY",
    "de": "FIKTIVES SZENARIO", "es": "ESCENARIO FICTICIO", "fr": "SCÉNARIO FICTIF",
    "pt": "CENÁRIO FICTÍCIO", "it": "SCENARIO IPOTETICO", "ru": "ВЫМЫШЛЕННЫЙ СЦЕНАРИЙ",
}


def ass_extras(
    scenes: list[Scene], plan: Plan, style, language: str, play_res: tuple[int, int]
) -> tuple[list[str], list[str]]:
    """(style lines, event lines) for the caption file."""
    from app.engines.subtitle_engine import font_for

    font = font_for(style.font_family, language)
    return (
        styles(font, style.highlight_color),
        events(scenes, plan, style.highlight_color, language, font, play_res),
    )


def _ts(ms: int) -> str:
    ms = max(0, ms)
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, rem = divmod(rem, 1000)
    return f"{h}:{m:02d}:{s:02d}.{rem // 10:02d}"


def _clean(text: str) -> str:
    return text.replace("{", "").replace("}", "").replace("\\", "").replace("\n", " ").strip()


def _number(value: int, language: str) -> str:
    """Thousands grouped the way the viewer writes them."""
    grouped = f"{value:,}"
    if language in ("tr", "de", "it", "es", "pt", "id"):
        return grouped.replace(",", ".")
    if language in ("pl", "fr", "ru"):
        return grouped.replace(",", " ")
    return grouped


def _upper(text: str, language: str) -> str:
    if language == "tr":
        text = text.replace("i", "İ").replace("ı", "I")
    return text.upper()


def styles(text_font: str, highlight: str) -> list[str]:
    """ASS style lines the graphic events use, added to the caption header.

    Stamp is a box (BorderStyle 3) in the caption highlight colour with dark
    text — the same colour the active word lights up in, so the two read as
    one design."""
    # List and counter sit on translucent dark boxes (BorderStyle 3, the
    # outline colour at 0x60 alpha): bright footage behind them otherwise
    # swallows white text, which is how the reference videos do it too.
    return [
        f"Style: GfxList,{text_font},52,&H00FFFFFF,&H000000FF,&H60000000,&H00000000,"
        "-1,0,0,0,100,100,0,0,3,12,0,7,60,60,0,1",
        f"Style: GfxCounter,{text_font},38,&H00FFFFFF,&H000000FF,&H60000000,&H00000000,"
        "-1,0,0,0,100,100,1,0,3,12,0,7,60,60,0,1",
        f"Style: GfxStamp,{text_font},84,&H00101010,&H000000FF,{highlight},&H00000000,"
        "-1,0,0,0,100,100,1,0,3,18,0,5,60,60,0,1",
        # Chapter headlines: drawn twice, a blurred glow in the highlight
        # under a crisp copy — the lit look of the reference videos.
        f"Style: GfxChapter,{text_font},104,{highlight},&H000000FF,&H00000000,&H00000000,"
        "-1,0,0,0,100,100,1,0,1,3,0,8,60,60,0,1",
        f"Style: GfxTag,{text_font},26,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        "-1,0,0,0,100,100,4,0,1,2,0,8,60,60,0,1",
        # A planned story's cards: shapes drawn with \\p1, text placed on
        # them (top-left anchored, no box or outline of their own).
        f"Style: GfxShape,{text_font},20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        "0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        f"Style: GfxCard,{text_font},40,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        "-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
    ]


def events(
    scenes: list[Scene],
    plan: Plan,
    highlight: str,
    language: str,
    text_font: str,
    play_res: tuple[int, int] = (1080, 1920),
) -> list[str]:
    """Dialogue lines for the counter, the list and the stamps, timed
    against the concatenated timeline (`scene_start_ms`)."""
    from app.engines.subtitle_engine import scene_start_ms

    if not scenes:
        return []
    sx, sy = play_res[0] / 1080, play_res[1] / 1920
    total = scene_start_ms(scenes, len(scenes))
    out: list[str] = []
    left = round(60 * sx)
    centre = round(540 * sx)
    chapters = any(s.graphic and s.graphic.chapter for s in scenes)
    # Headlines take the top centre, so the list starts below them.
    y = round((390 if chapters else 170) * sy)

    if plan.tag:
        out.append(
            f"Dialogue: 2,{_ts(0)},{_ts(total)},GfxTag,,0,0,0,,"
            f"{{\\pos({centre},{round(112 * sy)})\\alpha&H40&}}{_clean(plan.tag)[:32]}"
        )
    for index, scene in enumerate(scenes):
        g = scene.graphic
        if not (g and g.chapter):
            continue
        start = scene_start_ms(scenes, index)
        # Until the next headline or the end of this scene, whichever is later
        # in a beat of several scenes; at least the scene itself.
        nxt = next(
            (k for k in range(index + 1, len(scenes)) if (scenes[k].graphic or SceneGraphic()).chapter),
            len(scenes),
        )
        end = scene_start_ms(scenes, nxt)
        if plan.badge_labels:
            end = min(end, max(scene_start_ms(scenes, index + 1), start + BADGE_MS))
        text = _upper(_clean(g.chapter)[:32], language)
        pos = f"\\pos({centre},{round(160 * sy)})"
        grow = "\\fscx118\\fscy118\\t(0,260,\\fscx100\\fscy100)\\fad(140,200)"
        out.append(
            f"Dialogue: 4,{_ts(start)},{_ts(end)},GfxChapter,,0,0,0,,"
            f"{{{pos}{grow}\\bord10\\3c{highlight}\\blur14\\alpha&H70&}}{text}"
        )
        out.append(
            f"Dialogue: 5,{_ts(start)},{_ts(end)},GfxChapter,,0,0,0,,{{{pos}{grow}}}{text}"
        )

    if plan.counter and plan.counter.label:
        c = plan.counter
        first = scene_start_ms(scenes, 1) if len(scenes) > 1 else 0
        # Where a map shows the country going out, the count runs with it —
        # later behind an identity card, which goes out once it is read
        # (maps.frames), or the card's population sits beside a zero.
        vanish = next(
            (i for i, s in enumerate(scenes) if s.map and s.map.action == "vanish"), None
        )
        spread = next(
            (i for i, s in enumerate(scenes) if s.map and s.map.action == "spread"), None
        )
        if vanish is not None:
            first = scene_start_ms(scenes, vanish) + (2300 if scenes[vanish].card else 500)
        elif spread is not None:
            # An outbreak's count climbs as the red first spreads.
            first = scene_start_ms(scenes, spread) + 300
        label = _clean(c.label)[:28]
        out.append(
            f"Dialogue: 2,{_ts(0)},{_ts(total)},GfxCounter,,0,0,0,,"
            f"{{\\pos({left},{y})\\fad(200,0)}}{label}"
        )
        # Holds the start until the first consequence lands, counts to the
        # end over a second and a half, then holds the end in the highlight.
        steps, run_ms = 24, 1500
        if c.end > c.start and spread is not None:
            # An outbreak climbs the whole episode, through every map that
            # shows it reaching somewhere new, not in one jump at the start.
            last = max(i for i, s in enumerate(scenes) if s.map and s.map.action == "spread")
            run_ms = max(scene_start_ms(scenes, last + 1) - first, 1500)
            steps = max(24, min(run_ms // 250, 160))
        elif plan.gradual and vanish is None:
            run_ms = max(total - first - 600, 1500)
            steps = max(24, min(run_ms // 250, 160))
        num_y = y + round(58 * sy)
        segments = [(0, first, c.start, False)]
        for k in range(1, steps):
            value = round(c.start + (c.end - c.start) * k / steps)
            segments.append((first + run_ms * (k - 1) // steps, first + run_ms * k // steps, value, False))
        segments.append((first + run_ms * (steps - 1) // steps, total, c.end, True))
        for start, end, value, final in segments:
            if end <= start:
                continue
            colour = highlight if final else "&H00FFFFFF"
            out.append(
                f"Dialogue: 2,{_ts(start)},{_ts(end)},GfxCounter,,0,0,0,,"
                f"{{\\pos({left},{num_y})\\fs{round(84 * sy)}\\c{colour}}}{_number(value, language)}"
            )
        y = num_y + round(130 * sy)

    if plan.title:
        out.append(
            f"Dialogue: 2,{_ts(scene_start_ms(scenes, 1) if len(scenes) > 1 else 0)},{_ts(total)},"
            f"GfxList,,0,0,0,,{{\\pos({left},{y})\\fs{round(38 * sy)}\\c{highlight}\\fad(250,0)}}"
            f"{_upper(_clean(plan.title)[:32], language)}"
        )
        y += round(70 * sy)

    row = round(84 * sy)
    rows = 0
    for index, scene in enumerate(scenes):
        g = scene.graphic
        start = scene_start_ms(scenes, index)
        if g and g.tally and rows < MAX_ROWS:
            icon = ICONS.get((g.icon or "").strip().lower(), "•")
            ry = y + rows * row
            text = _clean(g.tally)[:30]
            out.append(
                f"Dialogue: 2,{_ts(start + 80)},{_ts(total)},GfxList,,0,0,0,,"
                f"{{\\move({left - round(40 * sx)},{ry},{left},{ry},0,200)\\fad(180,0)}}"
                f"{{\\fn{ICON_FONT}\\c{highlight}}}{icon}{{\\fn{text_font}\\c&H00FFFFFF&}} {text}"
            )
            rows += 1
        if g and g.stamp:
            stamp = _upper(_clean(g.stamp)[:18], language)
            out.append(
                f"Dialogue: 3,{_ts(start + 250)},{_ts(start + 1500)},GfxStamp,,0,0,0,,"
                f"{{\\pos({round(540 * sx)},{round(1010 * sy)})\\frz-6"
                f"\\fscx170\\fscy170\\t(0,160,\\fscx100\\fscy100)\\fad(60,220)}}{stamp}"
            )
    out += story_cards(scenes, highlight, language, play_res)
    return out


# ---------------------------------------------------------------------------
# A planned story's cards (engines/story_plan): who someone is, a phone held
# up to the viewer, the choice at the end. The reference stories carry half
# their plot in these, and drawn as text by an image model they come out as
# gibberish — so they are drawn here, as shapes and type.
# ---------------------------------------------------------------------------

_CARD_BG = "&H1A1A1A&"
_COMMENT = {
    "tr": "YORUMLARA YAZ", "en": "TELL US IN THE COMMENTS", "pl": "NAPISZ W KOMENTARZU",
    "de": "SCHREIB ES IN DIE KOMMENTARE",
}


def _rrect(w: int, h: int, r: int) -> str:
    """A rounded rectangle as an ASS drawing, top-left at the origin."""
    r = max(0, min(r, w // 2, h // 2))
    return (
        f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
        f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0"
    )


def _wrap(text: str, width: int, lines: int = 2) -> list[str]:
    """Words into at most `lines` lines of about `width` characters; the
    last one cut with an ellipsis when the text runs over."""
    out: list[str] = []
    for word in _clean(text).split():
        if out and len(out[-1]) + 1 + len(word) <= width:
            out[-1] += " " + word
        else:
            out.append(word[:width])
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: width - 1].rstrip() + "…"
    return out or [""]


def _place(x: int, y: int, extra: str) -> str:
    """Top-left anchored at (x, y), unless `extra` moves or anchors it
    itself: a tag line with two positions is undefined in ASS."""
    anchor = "" if "\\an" in extra else "\\an7"
    where = "" if ("\\pos" in extra or "\\move" in extra) else f"\\pos({x},{y})"
    return anchor + where


def _shape(start: int, end: int, x: int, y: int, drawing: str, colour: str, extra: str = "") -> str:
    return (
        f"Dialogue: 6,{_ts(start)},{_ts(end)},GfxShape,,0,0,0,,"
        f"{{{_place(x, y, extra)}\\1c{colour}\\bord0\\shad0{extra}\\p1}}{drawing}{{\\p0}}"
    )


def _text(start: int, end: int, x: int, y: int, size: int, colour: str, text: str, extra: str = "") -> str:
    return (
        f"Dialogue: 7,{_ts(start)},{_ts(end)},GfxCard,,0,0,0,,"
        f"{{{_place(x, y, extra)}\\fs{size}\\1c{colour}{extra}}}{text}"
    )


# Where a name card's top edge sits, on the 1080x1920 grid: over the body,
# above the captions wherever they are (bottom third: from ~1450; middle:
# ~880-1040; top third: above 450). Top left, under the headline, it sat on
# the head of the person it named — their face showed dark through it in
# the first live render.
NAME_CARD_Y = 1150


def story_cards(
    scenes: list[Scene], highlight: str, language: str, play_res: tuple[int, int]
) -> list[str]:
    from app.engines.subtitle_engine import scene_start_ms

    sx, sy = play_res[0] / 1080, play_res[1] / 1920
    total = scene_start_ms(scenes, len(scenes))
    out: list[str] = []

    def px(v: float) -> int:
        return round(v * sx)

    def py(v: float) -> int:
        return round(v * sy)

    for index, scene in enumerate(scenes):
        g = scene.graphic
        if not g:
            continue
        start = scene_start_ms(scenes, index)
        end = scene_start_ms(scenes, index + 1)

        if g.name_card:
            # Lower left, sliding in; held a little past a short shot so it
            # can be read.
            card = g.name_card
            top = py(NAME_CARD_Y)
            facts = [_clean(f)[:26] for f in card.facts if _clean(f)][:3]
            a, b = start + 120, min(max(end, start + 2800), total)
            w, h = px(470), py(86 + 50 * len(facts))
            fade = "\\fad(160,200)"
            slide = f"\\move({px(20)},{top},{px(60)},{top},0,220)"
            out.append(_shape(a, b, 0, 0, _rrect(w, h, py(22)), _CARD_BG, f"{slide}\\alpha&H30&{fade}"))
            out.append(_shape(a, b, 0, 0, _rrect(px(10), h - py(36), px(5)), highlight,
                              f"\\move({px(42)},{top + py(18)},{px(82)},{top + py(18)},0,220){fade}"))
            ty = top + py(16)
            out.append(_text(a, b, 0, 0, py(52), highlight, _clean(card.name)[:24],
                             f"\\move({px(68)},{ty},{px(108)},{ty},0,220){fade}"))
            for k, fact in enumerate(facts):
                fy = ty + py(70 + 50 * k)
                out.append(_text(a + 120 * (k + 1), b, 0, 0, py(36), "&HFFFFFF&", f"• {fact}",
                                 f"\\move({px(68)},{fy},{px(108)},{fy},0,220){fade}"))

        if g.phone and g.phone.messages:
            # A phone in the middle of the frame; each message arrives in
            # turn, the way a chat does.
            phone = g.phone
            wrapped = [_wrap(m, 24) for m in phone.messages[:3]]
            # As tall as its messages, not a fixed slab with half of it empty.
            content = sum(py(26 + 46 * len(lines)) + py(24) for lines in wrapped)
            pw, ph = px(620), max(py(420), py(190) + content + py(60))
            x0, y0 = px(230), py(430)
            a, b = start + 80, max(end, start + 2500)
            fade = "\\fad(180,180)"
            out.append(_shape(a, b, x0, y0, _rrect(pw, ph, px(56)), "&H0A0A0A&", fade))
            out.append(_shape(a, b, x0 + px(18), y0 + py(18), _rrect(pw - px(36), ph - py(36), px(42)),
                              "&H2B2B2B&", fade))
            avatar = _rrect(px(64), px(64), px(32))
            out.append(_shape(a, b, x0 + px(50), y0 + py(52), avatar, highlight, fade))
            out.append(_text(a, b, x0 + px(132), y0 + py(58), py(40), "&HFFFFFF&",
                             _clean(phone.sender)[:22], fade))
            by = y0 + py(150)
            step = max(500, min(900, (end - start - 400) // max(len(phone.messages), 1)))
            for k, lines in enumerate(wrapped):
                bh = py(26 + 46 * len(lines))
                t = a + 250 + step * k
                pop = "\\fad(120,180)\\fscx90\\fscy90\\t(0,140,\\fscx100\\fscy100)"
                out.append(_shape(t, b, x0 + px(50), by, _rrect(px(520), bh, px(26)), "&HFFFFFF&", pop))
                out.append(_text(t, b, x0 + px(76), by + py(12), py(38), "&H141414&",
                                 "\\N".join(lines), pop))
                by += bh + py(24)

        if g.choice:
            # The question, and two answers side by side; held to the end.
            choice = g.choice
            a, b = start + 150, total
            # The frame dims behind it: an end card, as the reference
            # stories close, and the picture underneath stops competing.
            full = f"m 0 0 l {px(1080)} 0 {px(1080)} {py(1920)} 0 {py(1920)}"
            out.append(_shape(a, b, 0, 0, full, "&H000000&", "\\alpha&H70&\\fad(300,0)"))
            q = _wrap(_upper(choice.question, language), 18, lines=3)
            qy = py(470)
            out.append(_text(a, b, 0, 0, py(76), highlight, "\\N".join(q),
                             f"\\an8\\pos({px(540)},{qy})\\bord6\\3c&H000000&\\fad(200,0)"
                             "\\fscx120\\fscy120\\t(0,240,\\fscx100\\fscy100)"))
            oy = qy + py(110 + 90 * len(q))
            for k, (letter, option) in enumerate(zip("AB", choice.options, strict=False)):
                ox = px(80 + 480 * k)
                t = a + 350 + 250 * k
                pop = "\\fad(150,0)\\fscx85\\fscy85\\t(0,180,\\fscx100\\fscy100)"
                out.append(_shape(t, b, ox, oy, _rrect(px(440), py(250), px(30)), _CARD_BG,
                                  f"\\alpha&H20&{pop}"))
                out.append(_shape(t, b, ox + px(180), oy + py(22), _rrect(px(80), px(80), px(40)),
                                  highlight, pop))
                out.append(_text(t, b, 0, 0, py(54), "&H141414&", letter,
                                 f"\\an8\\pos({ox + px(220)},{oy + py(30)}){pop}"))
                text = "\\N".join(_wrap(_upper(option, language), 14))
                out.append(_text(t, b, 0, 0, py(40), "&HFFFFFF&", text,
                                 f"\\an8\\pos({ox + px(220)},{oy + py(132)}){pop}"))
            hint = _COMMENT.get(language.split("-")[0], _COMMENT["en"])
            out.append(_text(a + 900, b, 0, 0, py(34), "&HFFFFFF&", f"{hint} {{\\fn{ICON_FONT}}}👇",
                             f"\\an8\\pos({px(540)},{oy + py(290)})\\fad(300,0)"))
    return out


# ---------------------------------------------------------------------------
# Sound effects
# ---------------------------------------------------------------------------

# Synthesised, not sampled: no licence to track, and two short sounds are
# all this needs. A soft tick when a row joins the list; a filtered-noise
# whoosh under a stamp.
_POP = "sine=frequency=1320:duration=0.09,afade=t=out:st=0.01:d=0.08,volume=0.28"
_WHOOSH = (
    "anoisesrc=duration=0.5:color=pink:amplitude=0.9,highpass=f=500,lowpass=f=4000,"
    "afade=t=in:st=0:d=0.28,afade=t=out:st=0.3:d=0.2,volume=0.30"
)


async def _render_sound(spec: str, path: Path, ffmpeg: str) -> Path:
    if not path.exists():
        proc = await asyncio.create_subprocess_exec(
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", spec,
            "-ar", "48000", "-ac", "1", str(path),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        _, err = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(err.decode(errors="ignore"))
    return path


def has_sfx(g: SceneGraphic) -> bool:
    """Whether a scene's graphics come with a sound of their own. A planned
    story's cards do even where the cut-by-cut effects are off."""
    return bool(g.tally or g.stamp or g.name_card or g.phone or g.choice)


async def mix_scene_sfx(scene: Scene, work_dir: Path, ffmpeg: str = "ffmpeg") -> Path | None:
    """The scene's voice with its effects laid over the start: a tick for a
    new list row, a whoosh for a stamp. None when the scene has neither, or
    the mix fails — the plain voice is always a fine fallback."""
    g = scene.graphic
    voice = scene.audio.audio_path
    if not g or not voice or not has_sfx(g):
        return None
    try:
        layers: list[tuple[Path, int]] = []
        if g.tally:
            layers.append((await _render_sound(_POP, work_dir / "sfx_pop.wav", ffmpeg), 40))
        if g.stamp:
            layers.append((await _render_sound(_WHOOSH, work_dir / "sfx_whoosh.wav", ffmpeg), 120))
        if g.name_card or g.choice:
            layers.append((await _render_sound(_WHOOSH, work_dir / "sfx_whoosh.wav", ffmpeg), 120))
        if g.phone:
            # A tick as each message lands (story_cards spaces them).
            pop = await _render_sound(_POP, work_dir / "sfx_pop.wav", ffmpeg)
            ms = max(0, (scene.audio.duration_ms or 3000) - 400)
            step = max(500, min(900, ms // max(len(g.phone.messages), 1)))
            layers += [(pop, 330 + step * k) for k in range(len(g.phone.messages[:3]))]
        out = work_dir / f"scene_{scene.index:02d}_sfx.wav"
        inputs = ["-i", str(voice)]
        chain = ""
        for k, (path, delay) in enumerate(layers, start=1):
            inputs += ["-i", str(path)]
            chain += f"[{k}:a]adelay={delay}|{delay}[s{k}];"
        mix = "".join(f"[s{k}]" for k in range(1, len(layers) + 1))
        chain += f"[0:a]{mix}amix=inputs={len(layers) + 1}:duration=first:normalize=0[a]"
        proc = await asyncio.create_subprocess_exec(
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *inputs,
            "-filter_complex", chain, "-map", "[a]", "-ar", "48000", "-ac", "1", str(out),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        _, err = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(err.decode(errors="ignore"))
        return out
    except Exception:  # noqa: BLE001 - effects are garnish
        import logging

        logging.getLogger(__name__).warning("Scene %s sound effects failed", scene.index, exc_info=True)
        return None
