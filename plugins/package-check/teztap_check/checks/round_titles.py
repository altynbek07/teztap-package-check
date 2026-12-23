"""Видео-названия раундов: перед заставкой «II КЕЗЕҢ …» стоит слайд с видео-названием раунда.

Видео узнаются по файлу — CRC-32 из индекса архива (таблица ROUND_TITLES). Незнакомое видео не считается ошибкой:
у тематических игр названия раундов свои."""

from __future__ import annotations

import re
import unicodedata
import zlib

from .. import reading
from ..finding import Finding
from ..reading import ROMAN_OF, round_intros, slide_text

CHECK = "round_titles"
# латинская буква вместо такой же кириллической — дело проверки scripts, название от этого не «другое»
LOOKALIKE = str.maketrans("ABCEHIKMOPTXY", "АВСЕНІКМОРТХУ")


def title_key(name: str) -> str:
    """Название раунда для сравнения: заглавные, без пробелов и знаков."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", name).upper().translate(LOOKALIKE))


def title_video(deck, part: str) -> "int | None":
    """CRC видео-названия: слайд без текста с одним видео; иначе None."""
    xml = deck.text(part)
    if slide_text(deck, part).strip() or xml.count("<a:videoFile") != 1:
        return None
    rid = re.search(r'<p14:media\b[^>]*r:embed="(\w+)"', xml)
    media = deck.rel_targets(part).get(rid.group(1)) if rid else None
    if not media:
        return None
    try:
        return deck.checksum(media)[1]
    except KeyError:
        return zlib.crc32(deck.read(media))


def bare_intro(deck, part: str) -> bool:
    """Заставки с названием нет: раунд начинается сразу со слайда лимитов «сұрақ / секунд / ұпай»."""
    return "сұрақ" in slide_text(deck, part).lower()


def run(pkg, rules) -> list:
    if rules.round_titles == "none":
        return []
    deck, order, known, out = pkg.deck, pkg.order, reading.ROUND_TITLES, []
    for n, number, name in round_intros(deck):
        if rules.round_titles == "bare" and not bare_intro(deck, order[n - 1]):
            continue
        where = f"перед {number}-м раундом «{name}»"
        crc = title_video(deck, order[n - 2])
        text = None
        if crc is None:
            text, slides = f"{where} нет видео-названия раунда (заставка — слайд {n})", (n,)
        elif crc in known and known[crc][0] != number:
            text = (f"{where} видео-название «{ROMAN_OF[known[crc][0]]} КЕЗЕҢ {known[crc][1]}» (слайд {n - 1}) "
                    f"— номер другой")
            slides = (n - 1,)
        elif crc in known and title_key(known[crc][1]) not in title_key(name):
            text, slides = f"{where} видео-название «{known[crc][1]}» (слайд {n - 1}) — название другое", (n - 1,)
        if text:
            out.append(Finding(CHECK, rules.sev(CHECK), text, slides, f"{number}"))
    return out
