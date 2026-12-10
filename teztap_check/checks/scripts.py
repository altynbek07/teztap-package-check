"""Смешение алфавитов в заголовках служебных слайдов и заставках раундов: латинская буква в кириллическом
слове («AРНАЙЫ» с латинской A) и кириллическая І в римской цифре («VIІ»). На экране не видно, но слово
не находится поиском и ломает разбор пакета."""

from __future__ import annotations

import re
import unicodedata

from ..finding import Finding
from ..reading import shapes, spans

CHECK = "scripts"
TITLE_WORDS = 8          # длинные тексты (правила, дисклеймер) не смотрим
ROMAN_LOOK = set("IVXІӀ")


def _script(ch: str) -> str:
    name = unicodedata.name(ch, "")
    return "lat" if name.startswith("LATIN") else "cyr" if name.startswith("CYRILLIC") else ""


def mixed(word: str) -> "str | None":
    """Чужие буквы слова или None. «TEZTAPкерлер» — не ошибка: чужих букв должно быть одна-две."""
    lat = [c for c in word if _script(c) == "lat"]
    cyr = [c for c in word if _script(c) == "cyr"]
    if not lat or not cyr:
        return None
    if set(word) <= ROMAN_LOOK:
        return "".join(cyr)
    few, many = sorted((lat, cyr), key=len)
    return "".join(few) if len(few) <= 2 and len(many) >= 3 else None


def run(pkg, rules) -> list:
    inside = {n for r in pkg.rounds for n in r.slides}
    found: dict = {}
    for n, part in enumerate(pkg.order, 1):
        if n in inside:
            continue
        for s in shapes(pkg.deck.text(part)):
            if not s.text or len(s.text.split()) > TITLE_WORDS:
                continue
            for word in re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", s.text)):
                alien = mixed(word)
                if alien:
                    found.setdefault((word, alien), []).append(n)
    out, roman = [], {}
    for (word, alien), slides in found.items():
        if set(word) <= ROMAN_LOOK:                      # римские цифры — одной находкой на пакет
            roman[word] = slides
            continue
        slides = sorted(set(slides))
        kind = "латинская" if _script(alien[0]) == "lat" else "кириллическая"
        out.append(Finding(CHECK, rules.sev(CHECK), f"Слайд{'ы' if len(slides) > 1 else ''} {spans(slides)}: в «{word}» "
                           f"{kind} «{alien}» — буква из другого алфавита", tuple(slides), word))
    if roman:
        slides = sorted({n for ns in roman.values() for n in ns})
        words = ", ".join(f"«{w}»" for w in sorted(roman))
        out.append(Finding(CHECK, rules.sev(CHECK), f"Слайд{'ы' if len(slides) > 1 else ''} {spans(slides)}: в римских "
                           f"цифрах {words} кириллическая «І» вместо латинской «I»", tuple(slides), "римские цифры"))
    return out
