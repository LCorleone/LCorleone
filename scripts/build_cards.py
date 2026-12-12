#!/usr/bin/env python3
"""
July Lu's GitHub profile README, redrawn as retro pixel-RPG "game cards".

One self-contained generator (standard library only) that

  * draws every card pixel by pixel with a 5x7 font into assets/*.svg,
  * caches the live GitHub numbers in data/site.json,
  * keeps the generated zone of README.md in step with the data.

Run locally from the repo root:

    GITHUB_TOKEN="$(gh auth token)" python3 scripts/build_cards.py

With no token the last cached snapshot in data/site.json is used; in CI
(strict mode) a failed fetch raises instead of committing stale numbers.
Same-day reruns are byte-identical (all randomness is day-seeded).

Cards: header / status / quests / chapters / achievements / journey plus
four game-cartridge cards for the pinned repos.

The pixel-card idea is inspired by github.com/xinrui-z; the drawing code,
sprites and scene compositions in this file are written from scratch.
"""

from __future__ import annotations

import html
import json
import math
import os
import random
import re
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

# ---------------------------------------------------------------- EDIT ME --
# All of July's personal content lives in this block. Edit here, push, and
# the next daily run (or a manual workflow_dispatch) redraws every card.

USER = os.environ.get("PROFILE_USER", "LCorleone")
NAME = "JULY LU"
TAGLINE = "AI AGENT ARCHITECT · GATEWAY BUILDER"
MOTTO = "NO VICTORY. NO SURVIVE."
CHARACTER_CLASS = "AGENT ARCHITECT"
TRAITS = "SHIPS DAILY · SYSTEMS-FIRST · WORKTREE NATIVE"
PERKS = "PI AGENTS · LLM GATEWAYS · GARMIN TELEMETRY · HOLD'EM GTO"

QUESTS = [
    ("BUILDING", "GARMIN-MINIAPP — MYGO NATIVE CLIENT, 6 BIO CHARTS"),
    ("ROUTING", "MAGPIE + ONE-API — EVERY AGENT, ONE GATEWAY"),
    ("DELEGATING", "PI-SUBAGENTS — ASYNC LANES & COUNCIL"),
    ("TRAINING", "POKER — GTO ADVISOR + LLM PERSONAS"),
]

# (year, chapter name, highlights) — the last entry is "you are here".
CHAPTERS = [
    ("2022", "FOUNDATIONS", "LEETCODE · BLOG · MY_ROBOT"),
    ("2023", "MEETING LLMS", "LLM_CHAT · FINANCECHATGLM · TRADE"),
    ("2024", "DATA & DOCS", "DOCUTRANSLATE · TORCHV UNSTRUCTURED"),
    ("2025", "AGENT TOOLING", "PI-CLIENT · PI-ENGLISH-POLISHER · A-STOCK-DATA"),
    ("2026", "AGENT SYSTEMS", "PI-DESKTOP · PI-WX-AGENT · PI-SUBAGENTS · MAGPIE · ONE-API · GARMIN"),
]

# (icon, big value, title, note) — icons: star / flag / heart / seal.
ACHIEVEMENTS = [
    ("star", "26", "STARS · PI-DESKTOP", "native RPC shell for the pi agent"),
    ("flag", "V1.9.1", "PI-DESKTOP RELEASE", "context-usage calibration & scope retry"),
    ("heart", "6", "SPORTS-SCIENCE MODELS", "hrv baselines · acwr · recovery"),
    ("seal", "2", "GATEWAYS IN SERVICE", "one-api idempotent refunds · magpie tool_use guard"),
]

# Pinned repos as game cartridges, linked from the README.
CARTRIDGES = [
    {"file": "cart-garmin.svg", "repo": "garmin-miniapp", "title": "GARMIN-MINIAPP",
     "lines": ["MYGO DESKTOP +", "HRV TELEMETRY"], "icon": "watch"},
    {"file": "cart-pidesktop.svg", "repo": "pi-desktop", "title": "PI-DESKTOP",
     "lines": ["NATIVE SHELL FOR", "THE PI AGENT"], "icon": "monitor"},
    {"file": "cart-subagents.svg", "repo": "pi-subagents", "title": "PI-SUBAGENTS",
     "lines": ["ASYNC MULTI-AGENT", "WORKFLOW LANES"], "icon": "robot"},
    {"file": "cart-poker.svg", "repo": "poker", "title": "POKER",
     "lines": ["HOLD'EM GTO +", "LLM PERSONAS"], "icon": "spade"},
]

# The hand-written "secret room" under PRESS START in the README. The daily
# redraw never touches it — edit these freely.
LOADOUT = "TypeScript · Go · Python · Rust · C++ · C# · React 19 · SQLite · Linux · Docker"
SHIP_LOG = [
    "2026.10.31 · garmin-miniapp — mygo desktop client, 6 X-axis-aligned bio charts (8bda2a6, 69f61f8, a9288e1)",
    "2026.10.28 · pi-subagents v0.83.1 — UTF-8 lane-board truncation, trust-guarded probes (#3097, #3080)",
    "2026.10.17 · pi-wx-agent — pre-1.0 hardening: cross-session push, owner-only tools, disposal-race fix",
    "2026.10.05 · magpie — streaming tool_use state guard, stop-reason telemetry, plugin proxy (#910, #916, #918)",
    "2026.09.22 · one-api — durable idempotent refund recovery, audio retry isolation (b0755aa, b2e2b4c, c8b2585)",
    "2026.08.24 · pi-desktop v1.9.1 — RPC context-usage calibration, workspace scope retry",
]
CREDIT = "Pixel cards redrawn daily by scripts/build_cards.py · style inspired by [xinrui-z](https://github.com/xinrui-z)"

# ------------------------------------------------------------------ style --

BG, FG, MID, DIM, DARK, DEEP = "#0d0d0d", "#f2f2f2", "#a6a6a6", "#6b6b6b", "#2a2a2a", "#181818"
ACCENT = "#ffd23f"  # the one accent: battle gold

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DATA = ROOT / "data"
CACHE = DATA / "site.json"

STRICT = bool(os.environ.get("CI"))  # in Actions: fail rather than fake data
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
UA = "pixel-profile-cards"
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
SEED = date.today().toordinal()  # same-day reruns draw the same stars

# ------------------------------------------------------------ 5x7 font ----
# Standard 5x7 pixel-font glyph shapes (the classic embedded-display font).
# Each glyph is 7 rows of 5 cells. Upper case only; text is uppercased.

GLYPHS: dict[str, list[str]] = {ch: rows.split() for ch, rows in {
    "A": ".###. #...# #...# ##### #...# #...# #...#",
    "B": "####. #...# #...# ####. #...# #...# ####.",
    "C": ".###. #...# #.... #.... #.... #...# .###.",
    "D": "####. #...# #...# #...# #...# #...# ####.",
    "E": "##### #.... #.... ####. #.... #.... #####",
    "F": "##### #.... #.... ####. #.... #.... #....",
    "G": ".###. #...# #.... #.### #...# #...# .####",
    "H": "#...# #...# #...# ##### #...# #...# #...#",
    "I": ".###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.",
    "J": "..### ...#. ...#. ...#. ...#. #..#. .##..",
    "K": "#...# #..#. #.#.. ##... #.#.. #..#. #...#",
    "L": "#.... #.... #.... #.... #.... #.... #####",
    "M": "#...# ##.## #.#.# #.#.# #...# #...# #...#",
    "N": "#...# #...# ##..# #.#.# #..## #...# #...#",
    "O": ".###. #...# #...# #...# #...# #...# .###.",
    "P": "####. #...# #...# ####. #.... #.... #....",
    "Q": ".###. #...# #...# #...# #.#.# #..#. .##.#",
    "R": "####. #...# #...# ####. #.#.. #..#. #...#",
    "S": ".#### #.... #.... .###. ....# ....# ####.",
    "T": "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
    "U": "#...# #...# #...# #...# #...# #...# .###.",
    "V": "#...# #...# #...# #...# #...# .#.#. ..#..",
    "W": "#...# #...# #...# #.#.# #.#.# #.#.# .#.#.",
    "X": "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
    "Y": "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..",
    "Z": "##### ....# ...#. ..#.. .#... #.... #####",
    "0": ".###. #...# #..## #.#.# ##..# #...# .###.",
    "1": "..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.",
    "2": ".###. #...# ....# ...#. ..#.. .#... #####",
    "3": "##### ...#. ..#.. ...#. ....# #...# .###.",
    "4": "...#. ..##. .#.#. #..#. ##### ...#. ...#.",
    "5": "##### #.... ####. ....# ....# #...# .###.",
    "6": "..##. .#... #.... ####. #...# #...# .###.",
    "7": "##### ....# ...#. ..#.. .#... .#... .#...",
    "8": ".###. #...# #...# .###. #...# #...# .###.",
    "9": ".###. #...# #...# .#### ....# ...#. .##..",
    ".": "..... ..... ..... ..... ..... .##.. .##..",
    ",": "..... ..... ..... ..... .##.. ..#.. .#...",
    ":": "..... .##.. .##.. ..... .##.. .##.. .....",
    "/": "..... ....# ...#. ..#.. .#... #.... .....",
    "-": "..... ..... ..... ##### ..... ..... .....",
    "_": "..... ..... ..... ..... ..... ..... #####",
    "!": "..#.. ..#.. ..#.. ..#.. ..#.. ..... ..#..",
    "?": ".###. #...# ....# ...#. ..#.. ..... ..#..",
    "'": "..#.. ..#.. .#... ..... ..... ..... .....",
    "(": "...#. ..#.. .#... .#... .#... ..#.. ...#.",
    ")": ".#... ..#.. ...#. ...#. ...#. ..#.. .#...",
    "@": ".###. #...# #.### #.#.# #.### #.... .###.",
    "#": ".#.#. .#.#. ##### .#.#. ##### .#.#. .#.#.",
    "%": "##... ##..# ...#. ..#.. .#... #..## ...##",
    "&": ".##.. #..#. #.#.. .#... #.#.# #..#. .##.#",
    "=": "..... ..... ##### ..... ##### ..... .....",
    "+": "..... ..#.. ..#.. ##### ..#.. ..#.. .....",
    "·": "..... ..... ..... .##.. .##.. ..... .....",
    "▶": ".#... .##.. .###. .#### .###. .##.. .#...",
    "▼": "##### .###. ..#.. ..... ..... ..... .....",
    "★": "..#.. ..#.. ##### .###. .#.#. #...# .....",
}.items()}
GLYPHS[" "] = ["....."] * 7

for _ch, _rows in GLYPHS.items():
    if len(_rows) != 7 or any(len(_r) != 5 for _r in _rows):
        raise SystemExit(f"bad glyph {_ch!r}")

STEP = 6  # 5 px glyph + 1 px gap
FOLD = str.maketrans({
    "’": "'", "‘": "'", "“": "'", "”": "'", '"': "'",
    "–": "-", "—": "-", "→": "-", "…": "...",
})


def norm(ch: str) -> str:
    ch = ch.translate(FOLD)
    if ch in GLYPHS:
        return ch
    up = ch.upper()
    return up if up in GLYPHS else "?"


def clean(t: str) -> str:
    """Any text -> exactly the characters this font can draw."""
    t = str(t).translate(FOLD)
    t = re.sub(r"\s+", " ", t).strip()
    return "".join(norm(ch) for ch in t)


def human(t: str) -> str:
    """ALL-CAPS config text -> sentence case, one segment per '·'."""
    return " · ".join(seg.strip().lower().capitalize() for seg in t.split("·") if seg.strip())


def text_px(t: str, s: int) -> int:
    return (len(t) * STEP - 1) * s if t else 0


def fit(t: str, s: int, max_px: int) -> str:
    t = clean(t)
    if text_px(t, s) <= max_px:
        return t
    while t and text_px(t + "..", s) > max_px:
        t = t[:-1]
    return t.rstrip() + ".."


def wrap(t: str, s: int, max_px: int, max_lines: int = 2) -> list[str]:
    t = clean(t)
    lines: list[str] = []
    cur = ""
    for word in t.split():
        cand = f"{cur} {word}".strip()
        if not cur or text_px(cand, s) <= max_px:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        rest = " ".join(lines[max_lines - 1:])
        lines = lines[: max_lines - 1] + [fit(rest, s, max_px)]
    return lines or [""]


def glyph_runs(ch: str, x: int, y: int, s: int) -> str:
    """One glyph -> path segments, merging each row's horizontal runs."""
    out = []
    for r, row in enumerate(GLYPHS[ch]):
        c = 0
        while c < 5:
            if row[c] != "#":
                c += 1
                continue
            c0 = c
            while c < 5 and row[c] == "#":
                c += 1
            w = (c - c0) * s
            out.append(f"M{x + c0 * s} {y + r * s}h{w}v{s}h-{w}z")
    return "".join(out)


def draw_text(t: str, x: int, y: int, s: int, fill: str = FG,
              align: str = "start", extra: str = "") -> str:
    t = clean(t)
    if align == "end":
        x -= text_px(t, s)
    elif align == "middle":
        x -= text_px(t, s) // 2
    d = "".join(glyph_runs(ch, x + i * STEP * s, y, s) for i, ch in enumerate(t))
    return f'<path d="{d}" fill="{fill}"{extra}/>' if d else ""


def duo_text(a: str, b: str, x: int, y: int, s: int, fill_a: str, fill_b: str,
             align: str = "middle") -> str:
    """Two differently-colored runs on one baseline (year + chapter name)."""
    a, b = clean(a), clean(b)
    gap = STEP * s  # one space between the runs; clean() strips padding
    total = text_px(a, s) + gap + text_px(b, s)
    if align == "end":
        x -= total
    elif align == "middle":
        x -= total // 2
    return draw_text(a, x, y, s, fill_a) + draw_text(b, x + text_px(a, s) + gap, y, s, fill_b)

# ------------------------------------------------------------- sprites ----
# '#' ink (BG on dark cards, dark ink on white tiles)  '.' paper (FG)
# 'a' accent  'm' mid  'k' dark  'd' dim  'i' deep  'o' outline  ' ' clear

CHARACTER = [  # 16x20, cap -> scarf -> jacket -> boots
    "    kkkkkkkk    ",
    "   kkkkkkkkkk   ",
    "   kk......kk   ",
    "   k........k   ",
    "   k..#..#..k   ",
    "   k........k   ",
    "   k...##...k   ",
    "   kk......kk   ",
    "    kkkkkkkk    ",
    "     aaaaaa     ",
    "    kkkkkkkk    ",
    "   kkkkkkkkkk   ",
    "   kkakkkkakk   ",
    "   kkkkkkkkkk   ",
    "    kkkkkkkk    ",
    "     kk  kk     ",
    "     kk  kk     ",
    "     kk  kk     ",
    "    kkk..kkk    ",
    "    aa    aa    ",
]

WALKER = [  # 10x8 chibi with gold cap + scarf
    "  aaaaaa  ",
    "  ......  ",
    "  .#..#.  ",
    "  ......  ",
    "   aaaa   ",
    "  mmmmmm  ",
    "  mmaamm  ",
    "  mmmmmm  ",
]
WALKER_LEGS = [  # (frame A, frame B)
    ("  m    m  ", "  a    a  "),
    ("    mm    ", "   a  a   "),
]

COIN = [  # 8x7 gold disc, dark slit wriggles like a tiny $
    "  aaaa  ",
    " aakaaa ",
    " aakaaa ",
    " aaakaa ",
    " aakaaa ",
    " aakaaa ",
    "  aaaa  ",
]

PENNANT_A = [  # 8x5 victory flag, two wave frames
    "aaaaaa  ",
    "aaaaaaaa",
    "aaaaaa  ",
    "aaaa    ",
    "aa      ",
]
PENNANT_B = [
    "aaaaaa  ",
    "aaaaaaa ",
    "aaaaaaa ",
    "aaaaa   ",
    "aa      ",
]

CLOUD_FAR = [
    "      #####         ",
    "   #########   ###  ",
    "  ################# ",
    " ###################",
    "  ################# ",
]
CLOUD_NEAR = [
    "   ####     ",
    " #########  ",
    "############",
    " ########## ",
]

QUEST_ICONS = {  # light ink on dark card: '#' -> FG, 'a' -> accent
    "build": [
        " ######## ",
        " ######## ",
        " ######## ",
        "    ##    ",
        "    ##    ",
        "    ##    ",
        "    ##    ",
        "    a#    ",
        "    a#    ",
    ],
    "rout": [
        "     #     ",
        "  #  #  #  ",
        " ######### ",
        " #a#####a# ",
        " ######### ",
        "  #     #  ",
    ],
    "deleg": [
        "#####a      ",
        "      #####a",
        "            ",
        "  #####a    ",
        "       ###a ",
    ],
    "train": [
        "    #    ",
        "   ###   ",
        "  #####  ",
        "  #####  ",
        "   ###   ",
        "   ###   ",
        "  ## ##  ",
    ],
    "scroll": [
        " ######## ",
        " #      # ",
        " # aa   # ",
        " #      # ",
        " #  aa  # ",
        " #      # ",
        " ######## ",
    ],
}

STATUS_ICONS = {  # on DEEP chips: '#' -> MID, 'a' -> accent
    "star": [
        "..#..",
        "..#..",
        "#####",
        ".###.",
        ".#.#.",
        "#...#",
        ".....",
    ],
    "repo": [
        "#######",
        "#     #",
        "# ##a #",
        "# ##a #",
        "#     #",
        "#######",
    ],
    "follower": [
        "  ###  ",
        "  ###  ",
        "#######",
        "###a###",
        "#######",
        " ## ## ",
    ],
    "week": [
        "   #   ",
        "   ##  ",
        "  ###  ",
        " ##a## ",
        " #aaa# ",
        "  ###  ",
    ],
}

ACHIEVEMENT_ICONS = {  # dark ink on white tiles: '#' -> BG, 'a' -> accent
    "star": [
        "     #     ",
        "     #     ",
        "  #  #  #  ",
        "   # # #   ",
        "###########",
        " ######### ",
        "  ##a a##  ",
        "  ##   ##  ",
        " ##     ## ",
        "##       ##",
    ],
    "flag": [
        "#        ",
        "# aaaaaa ",
        "# aaaaaa ",
        "# aaaa   ",
        "# aa     ",
        "#        ",
        "#        ",
        "#        ",
        "#        ",
        "##       ",
    ],
    "heart": [
        " ## ## ",
        "##a####",
        "#######",
        " ##### ",
        "  ###  ",
        "   #   ",
    ],
    "seal": [
        "  #####  ",
        " ####### ",
        " ##  a## ",
        " ####a## ",
        "  #####  ",
        "  #   #  ",
        " ##   ## ",
        " #     # ",
    ],
}

CHAPTER_ICONS = {  # dark ink on white tiles: '#' -> BG, 'a' -> accent
    "stone": [
        "   ###   ",
        "  #####  ",
        " ####### ",
        "####a####",
        "#########",
    ],
    "chat": [
        " ####### ",
        " #     # ",
        " # a a # ",
        " #     # ",
        " ####### ",
        "   ##    ",
        "  ##     ",
    ],
    "data": [
        " ####### ",
        " #     # ",
        " ####### ",
        " #   a # ",
        " #     # ",
        " ####### ",
    ],
    "tool": [
        " ##  ##  ",
        " ##  ##  ",
        " ######  ",
        "   ##    ",
        "   ##    ",
        "   ##    ",
        "   ##    ",
        "   a#    ",
        "   ##    ",
    ],
    "system": [
        "#######",
        "#a    #",
        "#######",
        "#a    #",
        "#######",
        "#a    #",
        "#######",
        " ## ## ",
    ],
}

CART_ICONS = {  # dark ink on white labels: '#' -> BG, 'a' -> accent
    "watch": [
        "    ####    ",
        "   ##aa##   ",
        "  ########  ",
        "  #..##..#  ",
        "  #...##.#  ",
        "  #......#  ",
        "  ########  ",
        "   ######   ",
        "    ####    ",
    ],
    "monitor": [
        " ########## ",
        " # ####   # ",
        " # a      # ",
        " # #####  # ",
        " #        # ",
        " #########a ",
        "     ##     ",
        "     ##     ",
        "  ########  ",
    ],
    "robot": [
        "     a      ",
        "     #      ",
        "  ########  ",
        "  #.#..#.#  ",
        "  #.#..#.#  ",
        "  #..##..#  ",
        "  ########  ",
        "    ####    ",
        " ########## ",
        " #a######a# ",
        " ########## ",
        "  ##    ##  ",
    ],
    "spade": [
        "     ##     ",
        "    ####    ",
        "   ######   ",
        "  ########  ",
        "  ########  ",
        "  ########  ",
        "   ######   ",
        "    ####    ",
        "    ####    ",
        "   ##  ##   ",
        "  ##    ##  ",
    ],
}

CHECK = [  # cleared-chapter badge mark: '#' -> BG on gold
    "#     #",
    " #   # ",
    "  # #  ",
    "   #   ",
]

INKS = {"#": BG, ".": FG, "o": FG, "a": ACCENT, "m": MID, "k": DARK, "d": DIM, "i": DEEP}


def blit(rows: list[str], x: int, y: int, s: int, inks: dict[str, str] | None = None) -> str:
    """Sprite rows -> <rect> runs, one rect per horizontal run of one ink."""
    inks = INKS if inks is None else inks
    out = []
    for r, row in enumerate(rows):
        c = 0
        while c < len(row):
            ch = row[c]
            if ch not in inks:
                c += 1
                continue
            c0 = c
            while c < len(row) and row[c] == ch:
                c += 1
            out.append(
                f'<rect x="{x + c0 * s}" y="{y + r * s}" width="{(c - c0) * s}" '
                f'height="{s}" fill="{inks[ch]}"/>'
            )
    return "".join(out)


def outlined(rows: list[str]) -> list[str]:
    """Pad a sprite with a 1-cell paper outline so dark shapes read on BG."""
    w = max(len(r) for r in rows)
    grid = [" " * (w + 2)] + [" " + r.ljust(w) + " " for r in rows] + [" " * (w + 2)]
    solid = {(r, c) for r, row in enumerate(grid) for c, ch in enumerate(row) if ch != " "}
    out = []
    for r, row in enumerate(grid):
        line = list(row)
        for c, ch in enumerate(row):
            if ch != " ":
                continue
            if any((r + dr, c + dc) in solid for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                line[c] = "o"
        out.append("".join(line))
    return out


def moon_sprite(rnd: random.Random, r: int = 13, halo: int = 3) -> list[str]:
    """White disc with seeded craters and a dithered halo ring."""
    n = 2 * (r + halo)
    c = n / 2
    craters: set[tuple[int, int]] = set()
    for _ in range(9):
        a = rnd.uniform(0, math.tau)
        d = rnd.uniform(0, r - 4)
        gx, gy = c + d * math.cos(a), c + d * math.sin(a)
        w = rnd.choice((2, 3))
        for dx in range(w):
            for dy in range(w):
                craters.add((int(gx) + dx, int(gy) + dy))
    rows = []
    for y in range(n):
        row = []
        for x in range(n):
            dist = math.hypot(x + 0.5 - c, y + 0.5 - c)
            if dist <= r:
                row.append("m" if (x, y) in craters else ".")
            elif r + 1 < dist <= r + halo and (x + y) % 2 == 0:
                row.append("k")
            else:
                row.append(" ")
        rows.append("".join(row))
    return rows

for _n, _rows in {
    "CHARACTER": CHARACTER, "WALKER": WALKER, "COIN": COIN,
    "PENNANT_A": PENNANT_A, "PENNANT_B": PENNANT_B,
    "CLOUD_FAR": CLOUD_FAR, "CLOUD_NEAR": CLOUD_NEAR, "CHECK": CHECK,
    **QUEST_ICONS, **STATUS_ICONS, **ACHIEVEMENT_ICONS, **CHAPTER_ICONS, **CART_ICONS,
    **{f"legs{i}": pair[i] for pair in WALKER_LEGS for i in (0, 1)},
}.items():
    _w = len(_rows[0])
    if any(len(_r) != _w for _r in _rows):
        raise SystemExit(f"ragged sprite {_n}")

# --------------------------------------------------------- svg plumbing ---

def rect(x, y, w, h, fill: str, extra: str = "") -> str:
    return (f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" '
            f'fill="{fill}"{extra}/>')


def notch_path(x: int, y: int, w: int, h: int, n: int) -> str:
    """Rectangle with 45-degree notched (cut) corners, as a closed path."""
    n = max(0, min(n, w // 2, h // 2))
    pts = [(x + n, y), (x + w - n, y), (x + w, y + n), (x + w, y + h - n),
           (x + w - n, y + h), (x + n, y + h), (x, y + h - n), (x, y + n)]
    return "M" + "L".join(f"{p[0]} {p[1]}" for p in pts) + "Z"


def panel(x: int, y: int, w: int, h: int, fill: str = BG, edge: str | None = FG,
          n: int = 4, t: int = 2) -> str:
    """A pixel window: edge octagon + inset fill octagon."""
    out = f'<path d="{notch_path(x, y, w, h, n)}" fill="{edge}"/>' if edge else ""
    if w > 2 * t and h > 2 * t:
        out += f'<path d="{notch_path(x + t, y + t, w - 2 * t, h - 2 * t, max(1, n - t))}" fill="{fill}"/>'
    else:
        out += f'<path d="{notch_path(x, y, w, h, n)}" fill="{fill}"/>'
    return out


def ring(x: int, y: int, w: int, h: int, n: int, t: int, fill: str) -> str:
    """A notched border frame (octagon minus inner octagon)."""
    d = notch_path(x, y, w, h, n) + notch_path(x + t, y + t, w - 2 * t, h - 2 * t, max(1, n - t))
    return f'<path d="{d}" fill="{fill}" fill-rule="evenodd"/>'


def title_tab(title: str, x: int, y: int, s: int = 3, pad: int = 14) -> str:
    """The accent tab that titles a window card."""
    t = clean(title)
    w = text_px(t, s) + 2 * pad
    h = 7 * s + 12
    return panel(x, y, w, h, ACCENT, FG, 4, 2) + draw_text(t, x + pad, y + 6, s, BG)


def window_card(w: int, h: int, title: str | None) -> list[str]:
    """Standard card: dark panel, inner hairline, accent title tab."""
    parts = [panel(0, 14, w, h - 14, BG, FG, 6, 3),
             ring(16, 30, w - 32, h - 46, 4, 2, DARK)]
    if title:
        parts.append(title_tab(title, 36, 0))
    return parts


def svg_doc(w: int, h: int, body: str, css: str, alt: str, defs: str = "") -> str:
    esc = html.escape(alt, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges" role="img" aria-label="{esc}">\n'
        f"<title>{esc}</title>\n<style>{css}</style>\n{defs}{body}\n</svg>\n"
    )


def dotted_line(x0: int, y: int, x1: int, color: str = FG, pitch: int = 14,
                dot: tuple[int, int] = (6, 4)) -> str:
    dots = [rect(x, y - dot[1] // 2, dot[0], dot[1], color)
            for x in range(x0, x1 - dot[0] + 1, pitch)]
    return "".join(dots)


def pop_in(body: str, delay: float) -> str:
    return f'<g class="pop" style="animation-delay:{delay:.2f}s">{body}</g>'


def overlaps(x: int, y: int, w: int, h: int, zones) -> bool:
    return any(x < zx + zw and x + w > zx and y < zy + zh and y + h > zy
               for zx, zy, zw, zh in zones)

# --------------------------------------------------------------- motion ---
# Animations only ever flash decorations on top, or start hidden and stay
# visible afterwards — a viewer with animations off (or reduced-motion
# preference) always sees the complete picture.

BASE_CSS = (
    ".pop{animation:pop .01s steps(1,end) both}"
    "@keyframes pop{from{opacity:0}to{opacity:1}}"
    ".tw{animation:tw 2.8s steps(1,end) infinite}"
    "@keyframes tw{50%{opacity:.2}}"
    ".led{animation:led 1.1s steps(1,end) infinite}"
    "@keyframes led{50%{opacity:.1}}"
    ".blink{animation:led 1s steps(1,end) infinite}"
    ".ff{animation:ff 3.2s steps(1,end) infinite}"
    "@keyframes ff{0%{transform:translate(0,0);opacity:1}"
    "25%{transform:translate(4px,-6px);opacity:.3}"
    "50%{transform:translate(-2px,-10px);opacity:1}"
    "75%{transform:translate(-6px,-4px);opacity:.25}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


def char_css(s: int) -> str:
    return (
        ".nod{animation:nod 3.4s steps(1,end) infinite}"
        f"@keyframes nod{{42%{{transform:translateY({s}px)}}58%{{transform:translateY({s}px)}}}}"
        ".lid{opacity:0;animation:lid 4.6s steps(1,end) infinite}"
        "@keyframes lid{0%{opacity:0}90%{opacity:0}93%{opacity:1}97%{opacity:0}100%{opacity:0}}"
    )


def drifting_clouds(specs, width: int, color: str) -> tuple[str, str]:
    """specs: (sprite, y, scale, seconds, phase). Returns (body, css)."""
    body, css = [], []
    for k, (spr, y, s, dur, phase) in enumerate(specs):
        cw = len(spr[0]) * s
        start_x = int(width - (width + cw) * phase)
        body.append(f'<g class="cld{k}">{blit(spr, 0, y, s, {"#": color})}</g>')
        css.append(
            f".cld{k}{{animation:cld{k} {dur}s linear infinite;"
            f"animation-delay:-{dur * phase:.1f}s;transform:translateX({start_x}px)}}"
            f"@keyframes cld{k}{{from{{transform:translateX({width}px)}}"
            f"to{{transform:translateX(-{cw}px)}}}}"
        )
    return "".join(body), "".join(css)

# ----------------------------------------------------------------- data ---

GQL_QUERY = """query($login: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def _request(url: str, payload: dict | None = None):
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"  # never printed or logged
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def graphql_year(login: str) -> tuple[int, list[tuple[str, int]], str]:
    res = _request("https://api.github.com/graphql", {"query": GQL_QUERY, "variables": {"login": login}})
    if res.get("errors"):
        raise RuntimeError("graphql: " + res["errors"][0].get("message", "error"))
    user = res["data"]["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], int(d["contributionCount"]))
            for w in cal["weeks"] for d in w["contributionDays"]]
    return int(cal["totalContributions"]), days, (user.get("createdAt") or "")[:4]


def rest_user(login: str) -> dict:
    return _request(f"https://api.github.com/users/{login}")


def rest_repos(login: str) -> list[dict]:
    out = []
    for page in range(1, 6):
        batch = _request(f"https://api.github.com/users/{login}/repos?per_page=100&type=owner&page={page}")
        out.extend(batch)
        if len(batch) < 100:
            break
    return out


def week_key(d: date) -> date:
    """GitHub weeks start on Sunday."""
    return d - timedelta(days=(d.weekday() + 1) % 7)


def weeks_from_days(days) -> tuple[list[tuple[str, int]], list[tuple[date, int]]]:
    """The last 365 days, grouped into (up to) 53 Sunday-start weeks."""
    per_day = dict(days)
    end = date.today()
    daily = []
    cur = end - timedelta(days=364)
    while cur <= end:
        iso = cur.isoformat()
        daily.append((iso, int(per_day.get(iso, 0))))
        cur += timedelta(days=1)
    weeks: list[list] = []
    for iso, n in daily:
        key = week_key(date.fromisoformat(iso))
        if not weeks or weeks[-1][0] != key:
            weeks.append([key, 0])
        weeks[-1][1] += n
    weeks = weeks[-53:]
    return daily, [(w[0], w[1]) for w in weeks]


def level_of(exp: int) -> int:
    # sqrt/3.4 so ~1400 contributions lands on LV 11
    return max(0, round(math.sqrt(max(exp, 0)) / 3.4))


def level_span(lv: int) -> tuple[int, int]:
    lo = int(((lv - 0.5) * 3.4) ** 2)
    hi = int(((lv + 0.5) * 3.4) ** 2)
    return max(0, lo), hi


def write_cache(stats: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    snap = {
        "updated": date.today().isoformat(),
        "exp": stats["exp"],
        "stars": stats["stars"],
        "repos": stats["repos"],
        "followers": stats["followers"],
        "best_week": stats["best_week"],
        "since": stats.get("since"),
        "repo_stars": stats.get("repo_stars", {}),
        "repo_langs": stats.get("repo_langs", {}),
        "daily": {iso: n for iso, n in stats["daily"]},
    }
    CACHE.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def read_cache() -> dict | None:
    if not CACHE.exists():
        return None
    try:
        snap = json.loads(CACHE.read_text(encoding="utf-8"))
        daily = sorted(snap.get("daily", {}).items())
        if not daily:
            return None
        daily, weeks = weeks_from_days(daily)
        return {
            "exp": int(snap.get("exp", sum(n for _, n in daily))),
            "stars": int(snap.get("stars", 0)),
            "repos": int(snap.get("repos", 0)),
            "followers": int(snap.get("followers", 0)),
            "best_week": int(snap.get("best_week", max((n for _, n in weeks), default=0))),
            "daily": daily,
            "weeks": weeks,
            "since": snap.get("since"),
            "repo_stars": {str(k).lower(): int(v) for k, v in snap.get("repo_stars", {}).items()},
            "repo_langs": {str(k).lower(): str(v) for k, v in snap.get("repo_langs", {}).items()},
            "live": False,
            "preview": False,
        }
    except (ValueError, KeyError) as exc:
        print(f"[warn] bad data/site.json: {exc}", file=sys.stderr)
        return None


def preview_stats() -> dict:
    """Stable demo numbers for a token-less, cache-less local run."""
    rnd = random.Random(20260101)
    end = date.today()
    days = []
    for k in range(364, -1, -1):
        days.append(((end - timedelta(days=k)).isoformat(), max(0, int(rnd.gauss(8, 6)))))
    daily, weeks = weeks_from_days(days)
    return {
        "exp": sum(n for _, n in daily), "stars": 0, "repos": 0, "followers": 0,
        "best_week": max(n for _, n in weeks), "daily": daily, "weeks": weeks,
        "since": None, "repo_stars": {}, "repo_langs": {}, "live": False, "preview": True,
    }


def fetch_stats() -> dict:
    """Live numbers with a token, cached snapshot without, strict in CI."""
    if TOKEN:
        try:
            _, gql_days, since = graphql_year(USER)
            user = rest_user(USER)
            repos = rest_repos(USER)
            owned = [r for r in repos if not r.get("fork")]
            daily, weeks = weeks_from_days(gql_days)
            stats = {
                "exp": sum(n for _, n in daily),
                "stars": sum(int(r.get("stargazers_count", 0)) for r in owned),
                "repos": int(user.get("public_repos", len(repos))),
                "followers": int(user.get("followers", 0)),
                "best_week": max((n for _, n in weeks), default=0),
                "daily": daily,
                "weeks": weeks,
                "since": since or None,
                "repo_stars": {r["name"].lower(): int(r.get("stargazers_count", 0)) for r in owned},
                "repo_langs": {r["name"].lower(): (r.get("language") or "") for r in owned},
                "live": True,
                "preview": False,
            }
            write_cache(stats)
            print(f"github: {stats['exp']} exp · {stats['stars']} stars · "
                  f"{stats['repos']} repos · {stats['followers']} followers · "
                  f"best week {stats['best_week']}")
            return stats
        except Exception as exc:  # noqa: BLE001
            if STRICT:
                raise SystemExit(f"live fetch failed in CI: {exc}") from exc
            print(f"[warn] live fetch failed: {exc}", file=sys.stderr)
    cached = read_cache()
    if cached is not None:
        print("github: using the data/site.json snapshot")
        return cached
    if STRICT:
        raise SystemExit("no live data and no data/site.json; refusing preview numbers in CI")
    print("[warn] no token and no cache: drawing PREVIEW numbers", file=sys.stderr)
    return preview_stats()

# --------------------------------------------------------------- header ---

def ridge_columns(rnd: random.Random, n: int, lo: int, hi: int, hold: int = 6) -> list[int]:
    """A jagged ridge: each peak is held for a few columns while the height
    climbs or drops in hard steps, then quantized to a 4 px grid."""
    cols: list[int] = []
    h = rnd.randrange(lo, hi)
    target = h
    for i in range(n):
        if i % hold == 0:
            target = rnd.randrange(lo, hi)
        if h != target:
            step = rnd.randint(4, 12) * (1 if target > h else -1)
            h = max(lo, min(hi, h + step))
        cols.append(h)
    return [h - h % 4 for h in cols]


def character(x: int, y: int, s: int) -> str:
    """Full-body sprite; the head nods and the eyes blink."""
    rows = outlined(CHARACTER)
    head, torso = rows[:10], rows[10:]
    lid = (
        '<g class="lid">'
        + rect(x + 6 * s, y + 4 * s, s, s, FG)
        + rect(x + 9 * s, y + 4 * s, s, s, FG)
        + rect(x + 6 * s, y + 5 * s, 2 * s, max(1, s // 2), MID)
        + rect(x + 9 * s, y + 5 * s, 2 * s, max(1, s // 2), MID)
        + "</g>"
    )
    return blit(torso, x - s, y + 9 * s, s) + f'<g class="nod">{blit(head, x - s, y - s, s)}{lid}</g>'


def card_header(stats: dict, seed: int) -> str:
    W, H, G = 880, 330, 288
    rnd = random.Random(seed)
    exp = stats["exp"]
    css = [BASE_CSS, char_css(4)]

    defs = (
        "<defs>"
        '<clipPath id="scene"><rect x="5" y="5" width="870" height="320"/></clipPath>'
        f'<pattern id="skyA" width="4" height="4" patternUnits="userSpaceOnUse">{rect(0, 0, 2, 2, DEEP)}</pattern>'
        f'<pattern id="skyB" width="4" height="4" patternUnits="userSpaceOnUse">{rect(0, 0, 2, 2, DEEP)}{rect(2, 2, 2, 2, DEEP)}</pattern>'
        "</defs>"
    )

    scene = [rect(0, 0, W, H, BG)]
    scene.append(f'<rect x="5" y="204" width="870" height="20" fill="url(#skyA)"/>')
    scene.append(f'<rect x="5" y="224" width="870" height="{G - 224}" fill="url(#skyB)"/>')

    # twinkling stars (kept clear of everything that matters)
    zones = [
        (696, 12, 148, 152),          # moon
        (36, 22, 470, 100),           # the name
        (36, 118, 690, 34),           # tagline
        (36, 154, 640, 30),           # sub line
        (136, 184, 460, 90),          # speech bubble
        (40, 186, 140, 116),          # character
    ]
    for _ in range(52):
        for _try in range(40):
            r = rnd.random()
            sz = 8 if r < 0.18 else (4 if r < 0.6 else 2)
            x, y = rnd.randrange(12, W - 16 - sz), rnd.randrange(12, 182 - sz)
            if not overlaps(x, y, sz, sz, zones):
                break
        else:
            continue
        st = (f'style="animation-delay:-{rnd.random() * 2.8:.2f}s;'
              f'animation-duration:{1.6 + rnd.random() * 1.8:.1f}s"')
        if sz == 8:
            scene.append(f'<path class="tw" {st} fill="{FG}" '
                         f'd="M{x + 2} {y}h4v8h-4zM{x} {y + 2}h8v4h-8z"/>')
        else:
            scene.append(rect(x, y, sz, sz, MID if sz > 2 else DIM, f' class="tw" {st}'))

    # drifting clouds, far layer first (they pass behind the moon)
    cloud_svg, cloud_css = drifting_clouds(
        [(CLOUD_FAR, 34, 4, 100, 0.12), (CLOUD_NEAR, 96, 4, 78, 0.55),
         (CLOUD_FAR, 148, 3, 130, 0.78), (CLOUD_NEAR, 16, 3, 108, 0.34)],
        W, DARK)
    scene.append(cloud_svg)
    css.append(cloud_css)

    scene.append(blit(moon_sprite(rnd), 706, 24, 4))

    # jagged mountains, far then near
    cols = (W - 10) // 8
    for i, h in enumerate(ridge_columns(rnd, cols, 40, 104)):
        x, top = 5 + i * 8, G - h
        scene.append(rect(x, top, 8, h, DARK))
        if h >= 84:
            scene.append(rect(x, top, 8, 4, MID))
        elif h >= 72:
            scene.append(rect(x + 2, top, 4, 4, DIM))
    for i, h in enumerate(ridge_columns(rnd, cols, 8, 40, 4)):
        scene.append(rect(5 + i * 8, G - h, 8, h, DEEP))

    # ground: hairline, tufts, gold flowers, pebbles
    scene.append(rect(5, G, W - 10, H - G - 5, BG))
    scene.append(rect(5, G, W - 10, 4, DIM))
    for _ in range(36):
        scene.append(rect(rnd.randrange(10, W - 14, 2), G - 4, 2, 4,
                          MID if rnd.random() < 0.5 else DIM))
    for _ in range(8):
        x = rnd.randrange(200, W - 40, 2)
        scene.append(rect(x + 1, G - 6, 2, 6, DIM))
        scene.append(rect(x, G - 10, 4, 4, ACCENT))
    for _ in range(26):
        scene.append(rect(rnd.randrange(10, W - 14, 4), rnd.randrange(G + 8, H - 12, 4), 2, 2, DARK))

    # fireflies flickering near the ground
    for _ in range(9):
        x, y = rnd.randrange(600, W - 40, 2), rnd.randrange(206, 268, 2)
        st = (f'style="animation-duration:{2.4 + rnd.random() * 2.2:.1f}s;'
              f'animation-delay:-{rnd.random() * 4:.1f}s"')
        scene.append(rect(x, y, 4, 4, ACCENT, f' class="ff" {st}'))

    # the character
    scene.append(character(64, G - 80, 4))

    # the name assembles itself: gold shadow first, then the white glyph
    ns = 10
    nx, ny = 56, 40
    letters = []
    for i, ch in enumerate(clean(NAME)):
        d = glyph_runs(ch, nx + i * STEP * ns, ny, ns)
        if not d:
            continue
        t0 = 0.15 + i * 0.1 + rnd.random() * 0.05
        letters.append(f'<path class="pop" style="animation-delay:{t0:.2f}s" '
                       f'transform="translate({ns // 2} {ns // 2})" d="{d}" fill="{ACCENT}"/>')
        letters.append(f'<path class="pop" style="animation-delay:{t0 + 0.14:.2f}s" '
                       f'd="{d}" fill="{FG}"/>')
    cursor = rect(nx + text_px(clean(NAME), ns) + 6, ny + 6 * ns, 5 * ns, ns, FG, ' class="blink"')

    # speech bubble: the motto
    bs = 2
    motto = clean(MOTTO)
    bw = text_px(motto, bs) + 44
    bh = 7 * bs + 28
    bx, by = 168, 200
    bubble = [
        f'<path d="{notch_path(bx, by, bw, bh, 4)}" fill="{FG}"/>',
        rect(bx - 4, by + 20, 4, 12, FG),
        rect(bx - 8, by + 24, 4, 8, FG),
        rect(bx - 12, by + 26, 4, 4, FG),
        draw_text(motto, bx + 22, by + 14, bs, BG),
    ]

    tag = draw_text(TAGLINE, nx, 128, 3, FG)
    sub_bits = [f"{exp} EXP IN THE LAST YEAR"]
    if stats.get("since"):
        sub_bits.append(f"PLAYING SINCE {stats['since']}")
    if stats.get("preview"):
        sub_bits.append("PREVIEW DATA")
    sub = draw_text(" · ".join(sub_bits), nx, 162, 2, MID)

    text = "".join(letters) + cursor + tag + sub + pop_in("".join(bubble), 1.5)
    frame = ring(0, 0, W, H, 6, 4, FG)
    body = f'<g clip-path="url(#scene)">{"".join(scene)}</g>{frame}{text}'
    alt = f"{NAME} · {TAGLINE} · {MOTTO}"
    return svg_doc(W, H, body, "".join(css), alt, defs)

# --------------------------------------------------------------- status ---

def card_status(stats: dict) -> str:
    W, H = 880, 306
    exp, lv = stats["exp"], level_of(stats["exp"])
    _, hi = level_span(lv)
    lo = level_span(lv - 1)[1]
    frac = 0 if hi <= lo else min(1.0, max(0.0, (exp - lo) / (hi - lo)))
    body = window_card(W, H, "STATUS")

    # portrait tile
    px, py, pt = 44, 62, 88
    body.append(panel(px, py, pt, pt, DEEP, DARK, 4, 2))
    head_rows = outlined(CHARACTER)[:10]
    body.append(blit(head_rows, px + 12, py + 26, 4))
    body.append(draw_text("JULY", px + pt // 2, py + pt + 12, 2, MID, align="middle"))

    # level + EXP bar
    lx = 160
    body.append(draw_text("LV", lx, 66, 2, MID))
    body.append(draw_text(str(lv), lx, 76, 8, ACCENT))
    cells, cw, ch = 14, 12, 14
    by = 148
    filled = max(0, min(cells, round(frac * cells)))
    body += [rect(lx + k * cw, by, cw - 2, ch, DARK) for k in range(cells)]
    body += [rect(lx + k * cw, by, cw - 2, ch, ACCENT,
                  f' class="pop" style="animation-delay:{0.4 + k * 0.06:.2f}s"')
             for k in range(filled)]
    body.append(draw_text(f"{exp} / {hi} EXP", lx, by + 24, 2, MID))

    # class / traits / perks
    kx, vw = 400, 436
    body.append(draw_text("CLASS", kx, 62, 2, MID))
    body.append(draw_text(CHARACTER_CLASS, kx, 72, 3, FG))
    body.append(draw_text("TRAITS", kx, 106, 2, MID))
    for i, line in enumerate(wrap(TRAITS, 2, vw, 2)):
        body.append(draw_text(line, kx, 116 + i * 20, 2, FG))
    body.append(draw_text("PERKS", kx, 164, 2, MID))
    for i, line in enumerate(wrap(PERKS, 2, vw, 2)):
        body.append(draw_text(line, kx, 174 + i * 20, 2, FG))
    body.append(dotted_line(44, 214, 836, DARK, 12, (6, 2)))

    # four live stat boxes
    chips = [
        ("star", str(stats["stars"]), "STARS"),
        ("repo", str(stats["repos"]), "PUBLIC REPOS"),
        ("follower", str(stats["followers"]), "FOLLOWERS"),
        ("week", str(stats["best_week"]), "BEST WEEK"),
    ]
    gap = 12
    cwid = (836 - 44 - gap * 3) // 4
    for k, (icon, value, label) in enumerate(chips):
        x = 44 + k * (cwid + gap)
        body.append(panel(x, 228, cwid, 64, DEEP, DARK, 4, 2))
        rows = STATUS_ICONS[icon]
        iw = len(rows[0]) * 3
        body.append(blit(rows, x + 16, 228 + 16 + (21 - len(rows) * 3) // 2, 3, {"#": MID, "a": ACCENT}))
        body.append(draw_text(fit(value, 4, cwid - 60), x + 16 + iw + 12, 236, 4, FG))
        body.append(draw_text(fit(label, 2, cwid - 32), x + 16, 268, 2, MID))
    return svg_doc(W, H, "".join(body), BASE_CSS, status_alt(stats))


def status_alt(stats: dict) -> str:
    exp, lv = stats["exp"], level_of(stats["exp"])
    return (f"Status: LV {lv} · {exp} EXP · class {human(CHARACTER_CLASS)} · "
            f"traits: {human(TRAITS)} · perks: {human(PERKS)} · {stats['stars']} stars · "
            f"{stats['repos']} public repos · {stats['followers']} followers · "
            f"best week {stats['best_week']} contributions")

# --------------------------------------------------------------- quests ---

def quest_icon(verb: str) -> list[str]:
    v = verb.lower()
    for key in ("build", "rout", "deleg", "train"):
        if v.startswith(key):
            return QUEST_ICONS[key]
    return QUEST_ICONS["scroll"]


def card_quests(stats: dict) -> str:
    W = 880
    tx = 104
    tw = 540
    rows, y = [], 86
    for verb, text in QUESTS:
        lines = wrap(text, 2, tw, 2)
        rows.append((y, verb, lines))
        y += 28 + len(lines) * 22 + 26
    H = rows[-1][0] + 28 + len(rows[-1][2]) * 22 + 18 + 30

    body = window_card(W, H, "NOW")
    for k, (y, verb, lines) in enumerate(rows):
        if k:
            body.append(dotted_line(48, y - 20, 836, DARK, 12, (6, 2)))
        icon = quest_icon(verb)
        body.append(blit(icon, 48, y - 2, 3, {"#": FG, "a": ACCENT}))
        body.append(draw_text(verb, tx, y, 3, FG))
        for i, line in enumerate(lines):
            body.append(draw_text(line, tx, y + 28 + i * 22, 2, MID))
        marker = "▶ IN PROGRESS"
        body.append(draw_text(marker, W - 44, y + 6, 2, ACCENT, align="end",
                              extra=' class="blink"'))
    return svg_doc(W, H, "".join(body), BASE_CSS, quests_alt())


def quests_alt() -> str:
    items = "; ".join(f"{verb.lower()}: {text}" for verb, text in QUESTS)
    return f"Now — {items}"

# ------------------------------------------------------------- chapters ---

def card_chapters(stats: dict) -> str:
    W = 880
    tile, ts = 56, 4
    # serpentine world map: top row runs left to right, the route wraps
    # around the right margin and the bottom row runs right to left.
    row1 = [160, 440, 720]
    row2 = [610, 200]
    ty1, ty2 = 100, 280
    centers = row1 + row2
    tys = [ty1] * 3 + [ty2] * 2
    cur = len(CHAPTERS) - 1

    lines_by_node = []
    for i, (year, name, proj) in enumerate(CHAPTERS):
        lines_by_node.append(wrap(proj, 2, 216 if i < 3 else 260, 4))
    max_lines = max(len(x) for x in lines_by_node)
    ty_text = ty2 + tile + 14
    H = ty_text + 14 + 20 + (max_lines - 1) * 20 + 20 + 30

    body = window_card(W, H, "WORLD MAP")
    body.append(draw_text("LIFE SO FAR · 2022 - 2026", 836, 46, 2, DIM, align="end"))

    def node_pos(i: int) -> tuple[int, int]:
        return centers[i] - tile // 2, tys[i]

    # dotted route: top row, then the right-margin wrap, then the bottom row
    for i in (0, 1):
        x0, x1 = node_pos(i)[0] + tile + 8, node_pos(i + 1)[0] - 8
        body.append(dotted_line(x0, ty1 + tile // 2, x1))
    x2r, y2r = node_pos(2)[0] + tile, ty1 + tile // 2
    body.append(dotted_line(x2r, y2r, 838))
    for yy in range(y2r, ty2 + tile // 2 + 1, 14):
        body.append(rect(835, yy, 4, 6, FG))
    body.append(dotted_line(646, ty2 + tile // 2, 838))
    x3, x4 = node_pos(3)[0] - 8, node_pos(4)[0] + tile + 8
    body.append(dotted_line(x4, ty2 + tile // 2, x3))

    icon_keys = ["stone", "chat", "data", "tool", "system"]
    for i, (year, name, proj) in enumerate(CHAPTERS):
        x, ty = node_pos(i)
        now = i == cur
        body.append(f'<path d="{notch_path(x + 4, ty + 4, tile, tile, 4)}" fill="{DARK}"/>')
        body.append(panel(x, ty, tile, tile, FG, ACCENT if now else DARK, 4, 2))
        icon = CHAPTER_ICONS[icon_keys[i]]
        iw, ih = len(icon[0]) * ts, len(icon) * ts
        body.append(blit(icon, x + (tile - iw) // 2, ty + (tile - ih) // 2, ts, {"#": BG, "a": ACCENT}))
        if icon_keys[i] == "system":
            # blinking server LEDs on the "now" node
            for b in (1, 3, 5):
                body.append(rect(x + (tile - iw) // 2 + ts, ty + (tile - ih) // 2 + b * ts,
                                 ts, ts, ACCENT, ' class="led"'))
        if i < cur:
            bx, by = x + tile - 12, ty - 12
            body.append(panel(bx, by, 26, 26, ACCENT, BG, 4, 2))
            body.append(blit(CHECK, bx + 2, by + 7, 3, {"#": BG}))
        cy = centers[i]
        ty_t = ty + tile + 14
        body.append(duo_text(f"{year} ", name, cy, ty_t, 2, ACCENT, FG, align="middle"))
        for k, line in enumerate(lines_by_node[i]):
            body.append(draw_text(line, cy, ty_t + 20 + k * 20, 2, MID, align="middle"))

    # YOU ARE HERE + a hopping chibi beside the current tile
    cx, ty = centers[cur], tys[cur]
    body.append(draw_text("YOU ARE HERE", cx, ty - 34, 2, ACCENT, align="middle", extra=' class="blink"'))
    body.append(draw_text("▼", cx, ty - 16, 2, ACCENT, align="middle", extra=' class="blink"'))
    spr = outlined(WALKER + [WALKER_LEGS[0][0]])
    sp = 3
    wx = cx - tile // 2 - len(spr[0]) * sp - 8
    wy = ty + tile - len(spr) * sp
    body.append(f'<g class="hop">{blit(spr, wx, wy, sp, {"#": BG, ".": FG, "o": FG, "a": ACCENT, "m": MID})}</g>')
    css = BASE_CSS + (
        ".hop{animation:hop 1.2s steps(1,end) infinite}"
        "@keyframes hop{50%{transform:translateY(-7px)}}"
    )
    return svg_doc(W, H, "".join(body), css, chapters_alt())


def chapters_alt() -> str:
    parts = [f"{year} {name.lower()}" for year, name, _ in CHAPTERS]
    return "World map — " + " → ".join(parts) + " (you are here)"

# --------------------------------------------------------- achievements ---

def card_achievements(stats: dict) -> str:
    W = 880
    cols, gap, top = 2, 16, 78
    tw = (W - 88 - gap * (cols - 1)) // cols
    tile, ts = 64, 4
    th = 124
    rows = (len(ACHIEVEMENTS) + cols - 1) // cols
    H = top + rows * th + (rows - 1) * gap + 30

    body = window_card(W, H, "ACHIEVEMENTS · 2026")
    tx_off = 14 + tile + 16
    text_w = tw - tx_off - 14
    for k, (icon, value, title, note) in enumerate(ACHIEVEMENTS):
        x = 44 + (k % cols) * (tw + gap)
        y = top + (k // cols) * (th + gap)
        parts = [panel(x, y, tw, th, DEEP, DARK, 4, 2)]
        iy = y + (th - tile) // 2
        rows_ = ACHIEVEMENT_ICONS[icon]
        iw, ih = len(rows_[0]) * ts, len(rows_) * ts
        parts.append(panel(x + 14, iy, tile, tile, FG, None, 4, 2))
        parts.append(blit(rows_, x + 14 + (tile - iw) // 2, iy + (tile - ih) // 2, ts,
                          {"#": BG, "a": ACCENT, "m": DIM}))
        tx = x + tx_off
        parts.append(draw_text(fit(value, 4, text_w), tx, y + 14, 4, ACCENT))
        parts.append(draw_text(fit(title, 2, text_w), tx, y + 52, 2, FG))
        for i, line in enumerate(wrap(note, 2, text_w, 3)):
            parts.append(draw_text(line, tx, y + 74 + i * 20, 2, MID))
        body.append(pop_in("".join(parts), 0.3 + k * 0.22))
    return svg_doc(W, H, "".join(body), BASE_CSS, achievements_alt())


def achievements_alt() -> str:
    items = "; ".join(
        f"{value} {title.lower()}" + (f" ({note})" if note else "")
        for _, value, title, note in ACHIEVEMENTS
    )
    return f"Achievements 2026: {items}"

# ---------------------------------------------------------- cartridges ---

def cartridge_shell(x: int, y: int, w: int, h: int) -> list[str]:
    """A pixel game cartridge: white shell, grip ridges, contact pins."""
    out = [
        f'<path d="{notch_path(x, y, w, h, 10)}" fill="{FG}"/>',
        f'<path d="{notch_path(x + 4, y + 4, w - 8, h - 8, 8)}" fill="{DARK}"/>',
    ]
    out += [rect(x + 56, y + 16 + k * 8, w - 132, 3, DEEP) for k in range(3)]
    out.append(rect(x + w - 44, y + 18, 8, 8, ACCENT, ' class="led"'))
    out.append(rect(x + 84, y + h - 32, w - 168, 22, BG))
    out += [rect(px, y + h - 28, 8, 14, MID) for px in range(x + 92, x + w - 96, 16)]
    return out


def card_cart(cfg: dict, stats: dict) -> str:
    W, H = 400, 260
    body = cartridge_shell(0, 0, W, H)

    # label sticker
    lx, ly, lw, lh = 36, 60, 328, 152
    body.append(f'<path d="{notch_path(lx, ly, lw, lh, 6)}" fill="{FG}"/>')
    body.append(f'<path d="{notch_path(lx, ly, lw, 40, 6)}" fill="{ACCENT}"/>')
    body.append(draw_text(fit(cfg["title"], 3, lw - 24), lx + 12, ly + 9, 3, BG))

    icon = CART_ICONS[cfg["icon"]]
    isz = 4
    body.append(blit(icon, lx + 16, ly + 58, isz, {"#": BG, "a": ACCENT, ".": FG}))
    tx = lx + 16 + len(icon[0]) * isz + 12
    for i, line in enumerate(cfg["lines"][:2]):
        body.append(draw_text(fit(line, 2, lx + lw - 24 - (tx - lx)), tx, ly + 60 + i * 24, 2, BG))

    # live repo meta: stars + language
    stars = stats["repo_stars"].get(cfg["repo"].lower())
    lang = stats["repo_langs"].get(cfg["repo"].lower(), "")
    my = ly + lh - 34
    x = tx
    if stars:
        body.append(draw_text("★", x, my, 2, ACCENT))
        body.append(draw_text(str(stars), x + 16, my, 2, BG))
        x += 16 + text_px(str(stars), 2) + 14
    if lang:
        body.append(draw_text(fit(lang.upper(), 2, lx + lw - 60 - x), x, my, 2, DIM))
    body.append(draw_text("▶", lx + lw - 30, my, 2, ACCENT, extra=' class="blink"'))
    css = BASE_CSS
    alt = cart_alt(cfg, stats)
    return svg_doc(W, H, "".join(body), css, alt)


def cart_alt(cfg: dict, stats: dict) -> str:
    stars = stats["repo_stars"].get(cfg["repo"].lower())
    lines = " ".join(cfg["lines"]).lower()
    extra = f" · {stars} stars" if stars else ""
    return f"{cfg['title']} — {lines} · github.com/{USER}/{cfg['repo']}{extra}"

# -------------------------------------------------------------- journey ---

def card_journey(stats: dict) -> str:
    weeks = stats["weeks"] or [(date.today(), 0)]
    n = len(weeks)
    W, H = 880, 300
    x0, cw = 44, 12
    base, levels_n, bh = 234, 11, 8
    counts = [c for _, c in weeks]
    peak = max(counts)
    lv = [0 if c <= 0 else max(1, math.ceil(math.sqrt(c / max(peak, 1)) * levels_n)) for c in counts]
    tops = [base - v * bh for v in lv]
    fx = x0 + n * cw + 52

    # coins mark the best days: weeks whose best single day clears the bar
    wk_best: dict[date, int] = {}
    for iso, c in stats["daily"]:
        d = date.fromisoformat(iso)
        k = week_key(d)
        wk_best[k] = max(wk_best.get(k, 0), c)
    best_days = sorted(v for v in wk_best.values() if v > 0)
    thresh = max(3, best_days[int(len(best_days) * 0.85)]) if best_days else 3
    coin_idx = [i for i, (k, _) in enumerate(weeks) if wk_best.get(k, 0) >= thresh][:24]

    css = [BASE_CSS]
    defs = (
        "<defs>"
        '<clipPath id="field"><rect x="18" y="34" width="844" height="252"/></clipPath>'
        '<pattern id="brick" width="12" height="8" patternUnits="userSpaceOnUse">'
        f"{rect(0, 0, 12, 8, DARK)}{rect(0, 6, 12, 2, DEEP)}{rect(5, 0, 2, 6, DEEP)}"
        "</pattern></defs>"
    )
    body = window_card(W, H, "JOURNEY")

    scene = []
    # terrain columns
    for i, v in enumerate(lv):
        if not v:
            continue
        x, top = x0 + i * cw, tops[i]
        cap = ACCENT if i == counts.index(peak) and peak > 0 else FG
        scene.append(rect(x, top + 4, cw - 1, v * bh - 4, "url(#brick)"))
        scene.append(rect(x, top, cw - 1, 4, cap))
    scene.append(rect(x0, base, fx + 16 - x0, 4, DIM))

    # walker: hops across the terrain, standing on the highest column under
    # its feet at each waypoint
    sp = 3
    spr = outlined(WALKER + [WALKER_LEGS[0][0]])
    spr2 = outlined(WALKER + [WALKER_LEGS[1][0]])
    sw = len(spr[0]) * sp
    half = sw / 2
    cx0, cx1 = x0 + half + 2, x0 + n * cw - half - 2
    dur = round(n * 0.26, 1)
    NW = 30

    def stand(cx: float) -> int:
        a = math.floor((cx - half - x0) / cw)
        b = math.floor((cx + half - 1 - x0) / cw)
        ys = [tops[j] if 0 <= j < n else base for j in range(a, b + 1)]
        return min(ys) - len(spr) * sp

    wpts = []
    for k in range(NW):
        xk = cx0 + (cx1 - cx0) * k / (NW - 1)
        hop = 9 if k % 2 else 0
        wpts.append((100.0 * k / (NW - 1), stand(xk) - hop))
    kf = "".join(f"{p:.1f}%{{transform:translate({cx0 + (cx1 - cx0) * k / (NW - 1):.0f}px,{y}px)}}"
                 for k, (p, y) in enumerate(wpts))
    css.append(
        f".walk{{animation:walk {dur}s steps(1,end) infinite}}"
        f"@keyframes walk{{{kf}}}"
        ".legA{animation:led .34s steps(1,end) infinite}"
        ".legB{opacity:0;animation:legB .34s steps(1,end) infinite}"
        "@keyframes legB{0%{opacity:0}50%{opacity:1}100%{opacity:1}}"
    )
    scene.append(
        f'<g class="walk" transform="translate({cx0:.0f} {stand(cx0)})">'
        f'<g class="legA">{blit(spr, 0, 0, sp, {"#": BG, ".": FG, "o": FG, "a": ACCENT, "m": MID})}</g>'
        f'<g class="legB">{blit(spr2, 0, 0, sp, {"#": BG, ".": FG, "o": FG, "a": ACCENT, "m": MID})}</g></g>'
    )

    # coins: spin, vanish when collected, +1 pops up
    for k, i in enumerate(coin_idx):
        ccx = x0 + i * cw + cw // 2
        cx, cy = ccx - 8, tops[i] - 30
        p = 100.0 * (ccx - cx0) / (cx1 - cx0)
        scene.append(
            f'<g class="coin{k}"><g class="spin">{blit(COIN, cx, cy, 2)}</g></g>'
            + draw_text("+1", ccx, cy - 20, 2, ACCENT, align="middle", extra=f' class="plus{k}"')
        )
        css.append(
            f".coin{k}{{animation:coin{k} {dur}s steps(1,end) infinite}}"
            f"@keyframes coin{k}{{0%{{opacity:1}}{p:.1f}%{{opacity:1}}{p + 0.1:.1f}%{{opacity:0}}100%{{opacity:0}}}}"
            f".plus{k}{{animation:plus{k} {dur}s steps(1,end) infinite}}"
            f"@keyframes plus{k}{{0%{{opacity:0}}{p:.1f}%{{opacity:1}}{min(p + 2, 99):.1f}%{{opacity:0}}100%{{opacity:0}}}}"
        )
    css.append(
        ".spin{transform-box:fill-box;transform-origin:center;animation:spin .9s steps(1,end) infinite}"
        "@keyframes spin{0%{transform:scaleX(1)}25%{transform:scaleX(.6)}50%{transform:scaleX(.2)}75%{transform:scaleX(.6)}}"
    )

    # best week flag: star + gold column cap
    if peak > 0:
        best = counts.index(peak)
        scene.append(draw_text("★", x0 + best * cw + cw // 2 - 6, tops[best] - 40, 2, ACCENT,
                               extra=' class="blink"'))

    # victory flag
    scene.append(rect(fx, base - 96, 4, 96, FG))
    scene.append(rect(fx - 2, base - 104, 8, 8, ACCENT))
    scene.append(f'<g class="flagA">{blit(PENNANT_A, fx + 4, base - 92, 3)}</g>')
    scene.append(f'<g class="flagB">{blit(PENNANT_B, fx + 4, base - 92, 3)}</g>')
    css.append(
        ".flagA{animation:led .5s steps(1,end) infinite}"
        ".flagB{opacity:0;animation:legB .5s steps(1,end) infinite}"
    )
    sparks = "".join(
        rect(fx + 2 + round(24 * math.cos(a)), base - 82 + round(24 * math.sin(a)), 4, 4, ACCENT)
        for a in (k * math.pi / 4 for k in range(8))
    )
    scene.append(
        f'<g class="clear">{sparks}'
        + draw_text("COURSE CLEAR!", (x0 + fx) // 2, 72, 4, FG, align="middle")
        + "</g>"
    )
    css.append(
        ".clear{animation:clear 12s linear infinite}"
        "@keyframes clear{0%{opacity:0}88%{opacity:0}90%{opacity:1}99%{opacity:1}100%{opacity:0}}"
    )
    body.append(f'<g clip-path="url(#field)">{"".join(scene)}</g>')

    # month ticks
    last_x, prev = -999, None
    for i, (wk, _) in enumerate(weeks):
        m = wk.month if isinstance(wk, date) else None
        if m and m != prev:
            x = x0 + i * cw
            if (i == 0 or x - last_x >= 42) and x + 36 <= x0 + n * cw:
                body.append(draw_text(MONTHS[m - 1], x, base + 18, 2, DIM))
                last_x = x
        prev = m

    # HUD
    body.append(blit(COIN, 44, 44, 2))
    body.append(draw_text(f"X {len(coin_idx)}", 66, 46, 2, FG))
    hud = f"{stats['exp']} CONTRIBUTIONS · BEST WEEK {peak}"
    if stats.get("preview"):
        hud += " · PREVIEW DATA"
    body.append(draw_text(fit(hud, 2, 420), 836, 46, 2, MID, align="end"))
    return svg_doc(W, H, "".join(body), "".join(css), journey_alt(stats))


def journey_alt(stats: dict) -> str:
    return (f"The last year as a platformer level: {stats['exp']} contributions, "
            f"best week {stats['best_week']}")

# --------------------------------------------------------------- readme ---

MARK_START = "<!-- pixel-cards:start -->"
MARK_END = "<!-- pixel-cards:end -->"


def readme_zone(stats: dict) -> str:
    """The generated part of README.md: card stack + cartridges + journey."""
    stack = [
        ("assets/header.svg", f"{NAME} · {TAGLINE} · {MOTTO}"),
        ("assets/status.svg", status_alt(stats)),
        ("assets/achievements.svg", achievements_alt()),
        ("assets/quests.svg", quests_alt()),
        ("assets/chapters.svg", chapters_alt()),
    ]
    out = []
    for src, alt in stack:
        out.append(f'<img src="{src}" width="100%" alt="{html.escape(alt, quote=True)}" />')
        out.append("")
    out.append("<p>")
    links = []
    for cfg in CARTRIDGES:
        alt = cart_alt(cfg, stats)
        links.append(
            f'<a href="https://github.com/{USER}/{cfg["repo"]}">'
            f'<img src="assets/{cfg["file"]}" width="195" alt="{html.escape(alt, quote=True)}" /></a>'
        )
    out.append("".join(links))
    out += ["</p>", ""]
    out.append(f'<img src="assets/journey.svg" width="100%" '
               f'alt="{html.escape(journey_alt(stats), quote=True)}" />')
    return "\n".join(out)


def readme_full(stats: dict) -> str:
    """First-run README: generated zone + the hand-written PRESS START room."""
    ship_log = "\n".join(f"- {entry}" for entry in SHIP_LOG)
    return "\n".join([
        "<div align=\"center\">",
        "",
        MARK_START,
        readme_zone(stats),
        MARK_END,
        "",
        "</div>",
        "",
        "<!-- everything below PRESS START is hand-written; the daily redraw "
        "never touches it -->",
        "<details>",
        "<summary>PRESS START</summary>",
        "",
        "**🧰 LOADOUT**",
        "",
        LOADOUT,
        "",
        "**🚀 2026 SHIP LOG**",
        "",
        ship_log,
        "",
        "</details>",
        "",
        "---",
        "",
        f"<sub>{CREDIT}</sub>",
        "",
    ])


def update_readme(stats: dict) -> None:
    path = ROOT / "README.md"
    zone = f"{MARK_START}\n{readme_zone(stats)}\n{MARK_END}"
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if MARK_START in text and MARK_END in text:
            text = re.sub(
                re.escape(MARK_START) + r".*?" + re.escape(MARK_END),
                lambda _m: zone,
                text,
                flags=re.S,
            )
        else:
            text = readme_full(stats)  # old layout: rewrite once
    else:
        text = readme_full(stats)
    path.write_text(text, encoding="utf-8")

# ----------------------------------------------------------------- main ---

def main() -> None:
    stats = fetch_stats()
    ASSETS.mkdir(parents=True, exist_ok=True)
    cards = {
        "header.svg": card_header(stats, SEED),
        "status.svg": card_status(stats),
        "quests.svg": card_quests(stats),
        "chapters.svg": card_chapters(stats),
        "achievements.svg": card_achievements(stats),
        "journey.svg": card_journey(stats),
    }
    for cfg in CARTRIDGES:
        cards[cfg["file"]] = card_cart(cfg, stats)
    for name, content in cards.items():
        (ASSETS / name).write_text(content, encoding="utf-8")
        print(f"wrote assets/{name} ({len(content) / 1024:.1f} KB)")
    update_readme(stats)
    print("README.md refreshed")


if __name__ == "__main__":
    main()
