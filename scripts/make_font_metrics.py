#!/usr/bin/env python3
"""Для автора плагина: ширины букв шрифта → teztap_check/fonts/<имя>.json.

Плагину сам шрифт не нужен (у редактора его может и не быть — так и съезжают надписи): он считает раскладку
строк по этой таблице. Запуск: python3 scripts/make_font_metrics.py Gilroy <Regular.ttf> <Bold.ttf>
Нужен Pillow. Высота строки PowerPoint у Gilroy — 1,213 кегля (снята с надписей TT_262 с автоподбором высоты).
"""

import json
import sys
from pathlib import Path

from PIL import ImageFont

UNITS = 1000
RANGES = [(0x20, 0x7E), (0xA0, 0xFF), (0x400, 0x4FF), (0x2010, 0x2026), (0x2030, 0x203A), (0x2116, 0x2116),
          (0x20B8, 0x20B8)]
LINE = {"Gilroy": 1.213}


def widths(path: str) -> dict:
    font = ImageFont.truetype(path, UNITS)
    missing = font.getlength("\uffff")                 # .notdef: буквы нет в шрифте — PowerPoint возьмёт другой
    out = {}
    for lo, hi in RANGES:
        for code in range(lo, hi + 1):
            ch = chr(code)
            width = font.getlength(ch)
            if ch == " " or width != missing:
                out[ch] = round(width)
    return out


def main(name: str, regular: str, bold: str) -> None:
    target = Path(__file__).resolve().parent.parent / "teztap_check" / "fonts" / f"{name.lower()}.json"
    target.parent.mkdir(exist_ok=True)
    data = {"name": name, "units": UNITS, "line": LINE[name], "regular": widths(regular), "bold": widths(bold)}
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{target}: {len(data['regular'])} букв")


if __name__ == "__main__":
    main(*sys.argv[1:4])
