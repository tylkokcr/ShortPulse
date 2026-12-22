"""The tour guide, drawn as pixels.

Writes components/tour/guideSprite.ts. Most rows are written as their left
half and mirrored, so the face stays symmetrical while it is being drawn;
the few asymmetric details are written out in full.

    python3 scripts/guide-sprite.py            # write the TS module
    python3 scripts/guide-sprite.py preview.png  # also a preview sheet (needs Pillow)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

W = 28


def m(half: str) -> str:
    """A full row from its left half."""
    assert len(half) == W // 2, (half, len(half))
    return half + half[::-1]


def full(row: str) -> str:
    assert len(row) == W, (row, len(row))
    return row


# ---------------------------------------------------------------- head ----
HEAD = [
    m("..........KKKK"),
    m(".......KKKHHHH"),
    m(".....KKHHHHHHH"),
    m("....KHHHHHHHHH"),
    full("...KHHhhHHHHHHHHHHHHHHHHK..."),
    full("..KHHhhHHHHHHHHHHHHHHHHHHKAA"),
    full("..KHHHHHHHHHHHHHHHHHHHHHHKAA"),
    m(".KHHHHHHHHHHHH"),
    m(".KHHHHHSHHHHHS"),
    m(".KHHHHSSHHHSSS"),
    m(".KHHHSSSSSSSSS"),
    m(".KHHSKKKKSSSSS"),
    full(".KHHSEWIESSSSSSSSSSEWIESHHK."),
    full(".KHHSEIIESSSSSSSSSSEIIESHHK."),
    m(".KHHSKIIKSSSSS"),
    m(".KHHSppSSSSSSS"),
    m("..KHHSSSSSSSSM"),
    m("..KHHKSSSSSSSS"),
    m("..KHHHKKSSSSSS"),
]
# Eyes shut: the iris rows become a line.
BLINK = {
    11: m(".KHHSSSSSSSSSS"),
    12: m(".KHHSSSSSSSSSS"),
    13: m(".KHHSKKKKSSSSS"),
    14: m(".KHHSSSSSSSSSS"),
}
# Mouth open, for talking.
TALK = {
    16: m("..KHHSSSSSSSKM"),
    17: m("..KHHKSSSSSSSM"),
}
# A wide smile.
SMILE = {
    16: m("..KHHSSSSSSKSS"),
    17: m("..KHHKSSSSSSKK"),
}

# Sad, eyes brimming: a tear on each cheek, then lower down.
TEARY = {
    12: full(".KHHSEWWESSSSSSSSSSEWWESHHK."),
    13: full(".KHHSEIWESSSSSSSSSSEWIESHHK."),
    14: m(".KHHSKTTKSSSSS"),
    15: m(".KHHSppTSSSSSS"),
    16: m("..KHHSSSSSSSKK"),
    17: m("..KHHKSSSSSKSS"),
}
TEARY2 = {
    **TEARY,
    15: m(".KHHSppSSSSSSS"),
    16: m("..KHHSSTSSSSKK"),
}

# ---------------------------------------------------------------- body ----
# Hoodie (C, c shade), accent drawstrings (A), hair falling behind (H).
TORSO = [
    m("..KHHHHKKSSSSS"),
    m("..KHHHKCCKKKKS"),
    m("..KHHKCCCCCCCA"),
    m("..KHHKCCCCCCCA"),
    m("..KHHKCCCCCCCC"),
    m("..KHHKcCCCCCCC"),
    m("...KKKcCCCCCCC"),
    m("......KcCCCCCC"),
    m("......KKKKKKKK"),
]

# Arms are drawn over the torso, in padded columns (PAD on each side):
# (row offset into TORSO, column, pixels). Negative rows reach up beside
# the head.
LEFT_DOWN = [(2, 5, "KCCK"), (3, 5, "KCCK"), (4, 5, "KCCK"), (5, 5, "KSSK"), (6, 6, "KK")]
RIGHT_DOWN = [(2, 23, "KCCK"), (3, 23, "KCCK"), (4, 23, "KCCK"), (5, 23, "KSSK"), (6, 23, "KK")]
ARMS = {
    "down": LEFT_DOWN + RIGHT_DOWN,
    # Viewer's right arm raised beside the head; two frames rock the hand.
    "wave1": LEFT_DOWN + [
        (2, 24, "KCCK"), (1, 25, "KCCK"), (0, 26, "KCCK"), (-1, 27, "KCCK"),
        (-2, 27, "KSSK"), (-3, 27, "KSSSK"), (-4, 27, "KSSSK"), (-5, 28, "KKK"),
    ],
    "wave2": LEFT_DOWN + [
        (2, 24, "KCCK"), (1, 25, "KCCK"), (0, 26, "KCCK"), (-1, 26, "KCCK"),
        (-2, 26, "KSSK"), (-3, 26, "KSSSK"), (-4, 26, "KSSSK"), (-5, 27, "KKK"),
    ],
    # Pointing out to the viewer's left, where the bubble and the target are.
    "point": [
        (2, 0, "KKKKKKKK"), (3, 0, "KSSCCCCC"), (4, 0, "KKKKKKKK"),
    ] + RIGHT_DOWN,
    # Running: arms bent, swinging opposite ways.
    "run1": [(2, 4, "KCCK"), (3, 3, "KCCK"), (4, 2, "KSSK"), (2, 23, "KCCK"), (3, 24, "KCCK"), (4, 25, "KSSK")],
    "run2": [(2, 5, "KCCK"), (3, 6, "KCCK"), (4, 7, "KSSK"), (2, 23, "KCCK"), (3, 22, "KCCK"), (4, 21, "KSSK")],
}
PAD = 2

# Sitting on the floor, legs out in front: the body drops by SIT_DROP rows.
SIT_DROP = 3
SIT_LEGS = [
    m("....KKPPPPPPPP"),
    m("...KBBKPPPPPPP"),
    m("...KKKKKKKKKKK"),
]

LEGS = {
    "stand": [
        m(".......KPPPPKP"),
        m(".......KPPPK.."),
        m(".......KPPPK.."),
        m("......KBBBBK.."),
        m("......KKKKKK.."),
    ],
    "run1": [
        full(".......KPPPPPPPPPPPPPK......"),
        full("......KPPPK...KPPPK........."),
        full(".....KPPPK.....KPPPK........"),
        full("....KBBBBK.....KBBBBK......."),
        full("....KKKKK.......KKKKK......."),
    ],
    "run2": [
        full(".......KPPPPPPPPPPPPPK......"),
        full("........KPPPK..KPPPK........"),
        full(".........KPPPKKPPPK........."),
        full("........KBBBBKKBBBBK........"),
        full("........KKKKK.KKKKK........."),
    ],
    "run3": [
        full("......KPPPPPPPPPPPPPK......."),
        full(".........KPPPK...KPPPK......"),
        full("........KPPPK.....KPPPK....."),
        full(".......KBBBBK.....KBBBBK...."),
        full(".......KKKKK.......KKKKK...."),
    ],
}

PALETTE = {
    "K": "#1b1426",  # outline
    "H": "#3a2f5c",  # hair
    "h": "#5b4b8a",  # hair shine
    "S": "#ffd9c2",  # skin
    "p": "#ff9aa2",  # blush
    "E": "#1b1426",  # eye
    "I": "#7c5cff",  # iris
    "W": "#ffffff",  # eye shine
    "T": "#8fd8ff",  # tears
    "M": "#c2405a",  # mouth
    "C": "#e8e4f3",  # hoodie
    "c": "#c3bdd6",  # hoodie shade
    "P": "#1e2233",  # trousers
    "B": "#f1f1f4",  # shoes
    "A": "accent",   # the site's accent colour, read at runtime
}


def compose(face: str = "open", arms: str = "down", legs: str = "stand") -> list[str]:
    head = list(HEAD)
    faces = {"blink": BLINK, "talk": TALK, "smile": SMILE, "teary": TEARY, "teary2": TEARY2}
    for patch in (faces.get(face) or {}).items():
        head[patch[0]] = patch[1]
    pad = "." * PAD
    if legs == "sit":
        blank = "." * W
        body = [blank] * SIT_DROP + head + TORSO[:-1] + SIT_LEGS
        top = SIT_DROP + len(head)
    else:
        body = head + TORSO + LEGS[legs]
        top = len(head)
    rows = [list(pad + r + pad) for r in body]
    for dy, x, pixels in ARMS[arms]:
        y = top + dy
        for i, ch in enumerate(pixels):
            if 0 <= y < len(rows) and 0 <= x + i < W + 2 * PAD:
                rows[y][x + i] = ch
    return ["".join(r) for r in rows]


FRAMES = {
    "idle": compose(),
    "blink": compose("blink"),
    "talk": compose("talk"),
    "smile": compose("smile"),
    "wave1": compose("smile", "wave1"),
    "wave2": compose("smile", "wave2"),
    "point": compose("talk", "point"),
    "pointQuiet": compose("open", "point"),
    "run1": compose("smile", "run1", "run1"),
    "run2": compose("smile", "run2", "run2"),
    "run3": compose("smile", "run1", "run3"),
    "sad1": compose("teary", "down", "sit"),
    "sad2": compose("teary2", "down", "sit"),
}


def write_ts(path: Path) -> None:
    height = len(FRAMES["idle"])
    assert all(len(f) == height and all(len(r) == W + 2 * PAD for r in f) for f in FRAMES.values())
    body = [
        "// Generated by scripts/guide-sprite.py — edit that, not this.",
        "",
        f"export const GUIDE_WIDTH = {W + 2 * PAD};",
        f"export const GUIDE_HEIGHT = {height};",
        "",
        "/** One character per pixel; '.' is transparent and 'A' is the accent. */",
        f"export const GUIDE_PALETTE: Record<string, string> = {json.dumps(PALETTE, indent=2)};",
        "",
        "export const GUIDE_FRAMES = {",
    ]
    for name, rows in FRAMES.items():
        body.append(f"  {name}: [")
        body.extend(f'    "{r}",' for r in rows)
        body.append("  ],")
    body += ["} as const;", "", "export type GuideFrame = keyof typeof GUIDE_FRAMES;", ""]
    path.write_text("\n".join(body))


def preview(path: Path, scale: int = 8) -> None:
    from PIL import Image

    names = list(FRAMES)
    height = len(FRAMES["idle"])
    w = W + 2 * PAD
    sheet = Image.new("RGB", ((w + 2) * len(names) * scale, (height + 2) * scale), "#111114")
    colours = {k: ("#ff5c1a" if v == "accent" else v) for k, v in PALETTE.items()}
    for n, name in enumerate(names):
        for y, row in enumerate(FRAMES[name]):
            for x, ch in enumerate(row):
                if ch == ".":
                    continue
                c = colours[ch]
                for dy in range(scale):
                    for dx in range(scale):
                        sheet.putpixel((((w + 2) * n + 1 + x) * scale + dx, (1 + y) * scale + dy),
                                       tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)))
    sheet.save(path)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "components" / "tour" / "guideSprite.ts"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_ts(out)
    if len(sys.argv) > 1:
        preview(Path(sys.argv[1]))
    print("wrote", out)
