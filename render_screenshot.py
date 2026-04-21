#!/usr/bin/env python3
"""Рендер текстового терминального вывода в PNG (имитация скриншота терминала)."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BG = (30, 30, 30)
FG = (220, 220, 220)
TITLE_BG = (60, 60, 60)
TITLE_FG = (255, 200, 100)
PROMPT_FG = (100, 200, 255)

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]

def find_font(size=14):
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def render(text: str, out_path: str, title: str = "", width_chars=110):
    font = find_font(14)
    title_font = find_font(15)

    # Wrap long lines
    lines = []
    for ln in text.splitlines():
        while len(ln) > width_chars:
            # break at a word boundary if possible
            cut = ln.rfind(' ', 0, width_chars)
            if cut < width_chars // 2:
                cut = width_chars
            lines.append(ln[:cut])
            ln = ln[cut:].lstrip()
        lines.append(ln)

    # Measure
    bbox = font.getbbox("M")
    ch_w = bbox[2] - bbox[0]
    ch_h = (bbox[3] - bbox[1]) + 6

    pad = 14
    title_h = 32 if title else 0
    w = max(60, width_chars) * ch_w + pad * 2
    h = len(lines) * ch_h + pad * 2 + title_h

    img = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(img)

    if title:
        draw.rectangle([0, 0, w, title_h], fill=TITLE_BG)
        # 3 кружка как в macOS term
        for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            draw.ellipse([10 + i*20, 10, 22 + i*20, 22], fill=col)
        draw.text((80, 8), title, font=title_font, fill=TITLE_FG)

    y = pad + title_h
    for ln in lines:
        colour = FG
        if ln.startswith("$ ") or ln.startswith("# "):
            colour = PROMPT_FG
        draw.text((pad, y), ln, font=font, fill=colour)
        y += ch_h

    img.save(out_path)
    print(f"saved: {out_path} ({w}x{h})")

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("usage: render_screenshot.py <input.txt> <out.png> <title>")
        sys.exit(1)
    text = Path(sys.argv[1]).read_text()
    render(text, sys.argv[2], sys.argv[3])
