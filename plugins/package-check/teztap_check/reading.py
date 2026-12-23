"""Чтение пакета: фигуры слайда, раунды, медиа, анимация.

Раунд — от заставки «II КЕЗЕҢ …» до следующей. В нём слайды вопросов (надпись «2-КЕЗЕҢ»), повтор после
«СҰРАҚТАРДЫ ҚАЙТАЛАУ» и ответы после «ДҰРЫС ЖАУАПТАР» — в том же порядке.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field

from lxml import etree

from .deck import Deck

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7}
ROMAN_OF = {v: k for k, v in ROMAN.items()}
ROMAN_FIX = str.maketrans("ІӀ", "II")   # «ІV КЕЗЕҢ», «VIІ КЕЗЕҢ» — казахская І вместо латинской I
ROUND_INTRO = re.compile(r"^(VII|VI|IV|V|III|II|I)\s*КЕЗЕҢ")
LABEL = re.compile(r"(\d)-КЕЗЕҢ")
REPEAT_MARK = "СҰРАҚТАРДЫҚАЙТАЛАУ"
ANSWERS_MARK = "ДҰРЫСЖАУАПТАР"
ONE_ANSWER_MARK = "ДҰРЫСЖАУАБЫ"        # ответ на один вопрос сразу после него

# Видео-названия раундов франшизы: CRC-32 файла → (номер раунда, название)
ROUND_TITLES = {
    0x5DC2ED2B: (1, "ЖАТТЫҒУ"), 0x0E90DD91: (2, "ТАЗА ЛОГИКА"), 0x1860C0CD: (3, "МЕДИА"),
    0xA1640984: (4, "ТАҚЫРЫП"), 0x5BD9A0B6: (5, "КАПИТАНДЫҚ"), 0x0766301C: (6, "ПЛЮС"),
    0xEFAA1C17: (2, "ҰРПАҚТАР ҚАҚТЫҒЫСЫ"), 0x82E826B3: (3, "АРНАЙЫ КЕЗЕҢ"), 0x4A33DBD3: (5, "ШАЗАМ"),
}

VIDEO_EXT = ("mp4", "mov", "m4v", "avi", "wmv")
AUDIO_EXT = ("mp3", "wav", "m4a", "wma")


@dataclass
class Shape:
    sid: str
    name: str
    text: str
    x: int
    y: int
    pieces: str = ""     # те же куски через пробел: бывает выделена часть слова («импро|виза|ция»)


@dataclass
class Round:
    number: int
    questions: list[int] = field(default_factory=list)   # номера слайдов (с 1)
    repeats: list[int] = field(default_factory=list)
    answers: list[int] = field(default_factory=list)
    intro: int = 0                                        # слайд первой заставки раунда
    repeat_mark: int = 0                                  # слайд «СҰРАҚТАРДЫ ҚАЙТАЛАУ», 0 — нет
    inline_answers: list[int] = field(default_factory=list)   # ответ сразу после вопроса («ДҰРЫС ЖАУАБЫ», Shazam)

    @property
    def slides(self) -> list[int]:
        return sorted(self.questions + self.repeats + self.answers + self.inline_answers)


@dataclass(frozen=True)
class SlideStats:
    shapes: int
    videos: int
    audios: int
    clicks: int
    media_names: tuple[str, ...]
    shape_names: tuple[str, ...]


def shapes(xml: str) -> list[Shape]:
    """Фигуры слайда с координатами на слайде: у фигур внутри группы свои координаты — пересчитываем."""
    root = etree.fromstring(xml.encode())
    tree = root.find(f".//{P}cSld/{P}spTree")
    out: list[Shape] = []

    def walk(node, tx):
        for el in node:
            if not isinstance(el.tag, str):
                continue
            tag = etree.QName(el).localname
            if tag == "grpSp":
                g = el.find(f"{P}grpSpPr/{A}xfrm")
                if g is None or g.find(f"{A}chOff") is None:
                    walk(el, tx)
                    continue
                off, ext = _xy(g, "off"), _xy(g, "ext")
                ch_off, ch_ext = _xy(g, "chOff"), _xy(g, "chExt")
                sx = ext[0] / ch_ext[0] if ch_ext[0] else 1
                sy = ext[1] / ch_ext[1] if ch_ext[1] else 1
                walk(el, lambda x, y, tx=tx, off=off, sx=sx, sy=sy, ch=ch_off:
                     tx(off[0] + (x - ch[0]) * sx, off[1] + (y - ch[1]) * sy))
            elif tag in ("sp", "pic"):
                nv = el.find(f".//{P}cNvPr")
                xf = el.find(f".//{A}xfrm")
                x, y = tx(*_xy(xf, "off")) if xf is not None else (0, 0)
                paras = [[t.text or "" for t in p.iter(f"{A}t")] for p in el.iter(f"{A}p")]
                text = re.sub(r"\s+", " ", " ".join("".join(r) for r in paras)).strip()
                pieces = re.sub(r"\s+", " ", " ".join(" ".join(r) for r in paras)).strip()
                out.append(Shape(nv.get("id"), nv.get("name") or "", text, int(x), int(y), pieces))

    if tree is not None:
        walk(tree, lambda x, y: (x, y))
    return out


def _xy(xfrm, tag: str) -> tuple[int, int]:
    el = xfrm.find(f"{A}{tag}")
    if el is None:
        return 0, 0
    a, b = ("cx", "cy") if "xt" in tag else ("x", "y")
    return int(el.get(a, 0)), int(el.get(b, 0))


def slide_text(deck: Deck, part: str) -> str:
    """Весь текст слайда одной строкой, без пробелов между фрагментами."""
    return "".join(html.unescape(t) for t in re.findall(r"<a:t>(.*?)</a:t>", deck.text(part), re.S))


def visible_text(deck: Deck, part: str) -> str:
    """Текст слайда по фигурам, через « / », пробелы схлопнуты."""
    return " / ".join(" ".join(s.text.split()) for s in shapes(deck.text(part)) if s.text.strip())


def norm(text: str) -> str:
    """Текст для поиска маркеров: NFC, нижний регистр, пробелы схлопнуты."""
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


QUESTION_MARK = re.compile(r"(\d{1,2})(?:\.(\d))?-СҰРАҚ")


def question_id(xml: str) -> tuple | None:
    """Номер вопроса на слайде. Музыкальный шаблон: надпись «4-СҰРАҚ» или «1.2-СҰРАҚ» → (4,) или (1, 2).
    Остальные: ряд кружков «1 2 3 … 7» внизу слайда, пройденные и текущий — жирные → (3,).
    None — номера нет или в ряду ничего не выделено."""
    for s in shapes(xml):
        mark = QUESTION_MARK.fullmatch(s.text.replace(" ", ""))
        if mark:
            return tuple(int(g) for g in mark.groups() if g)
    bold = [int(m.group(2)) for m in re.finditer(r"<a:rPr\b([^>]*)>(?:(?!<a:t>).)*?<a:t>(\d{1,2})</a:t>", xml, re.S)
            if 'b="1"' in m.group(1)]
    row = re.findall(r"<a:t>(\d{1,2})</a:t>", xml)
    return (max(bold),) if bold and len(row) >= 3 else None


def question_count(xml_of, slides: list[int]) -> int:
    """Сколько вопросов на этих слайдах: по номерам вопросов (вопрос или ответ может занимать два слайда).
    Номера не читаются, идут не по порядку или не с первого подряд — по слайдам. xml_of(номер слайда) → XML."""
    ids = [question_id(xml_of(n)) for n in slides]
    if not ids or None in ids or ids != sorted(ids):
        return len(slides)
    first = sorted({i[0] for i in ids})
    return len(set(ids)) if first == list(range(1, len(first) + 1)) else len(slides)


def highlighted(xml: str) -> list[str]:
    """id фигур, которые выделяет анимация (presetClass="emph")."""
    timing = re.search(r"<p:timing>.*</p:timing>", xml, re.S)
    if not timing:
        return []
    return re.findall(r'presetClass="emph"[^>]*>.*?<p:spTgt spid="(\d+)"', timing.group(0), re.S)


def label(shape_list: list[Shape]) -> int | None:
    for s in shape_list:
        m = LABEL.fullmatch(s.text.replace(" ", ""))
        if m:
            return int(m.group(1))
    return None


def _intro(deck: Deck, part: str):
    return ROUND_INTRO.match(slide_text(deck, part).strip().translate(ROMAN_FIX))


def rounds(deck: Deck, notes: list[tuple[int, str]] | None = None) -> list[Round]:
    """Раунды по заставкам. Заставки подряд — один раунд: «VIІ КЕЗЕҢ ПЛЮС», а следом правила «VI КЕЗЕҢ ПЛЮС» —
    опечатка, она уходит в notes как (слайд, текст)."""
    found: list[Round] = []
    part, after_intro, inline = "questions", False, False
    for n, p in enumerate(deck.slide_order(), 1):
        flat = slide_text(deck, p).replace(" ", "").replace("\n", "")
        intro = _intro(deck, p)
        if intro:
            number = ROMAN[intro.group(1)]
            if after_intro and found and number < found[-1].number:   # итог раунда «II КЕЗЕҢ …» перед «III» — не опечатка
                if notes is not None:
                    notes.append((n, f"слайд {n}: заставка «{intro.group(0)}» внутри {found[-1].number}-го раунда"))
            elif not found or found[-1].number != number:
                found.append(Round(number, intro=n))
                part = "questions"
            after_intro = True
            continue
        after_intro = after_intro and not flat
        if not found:
            continue
        if REPEAT_MARK in flat:
            part = "repeats"
            found[-1].repeat_mark = n
        elif ANSWERS_MARK in flat:
            part = "answers"
        elif ONE_ANSWER_MARK in flat:
            inline = True
        elif label(shapes(deck.text(p))) is not None:
            getattr(found[-1], "inline_answers" if inline else part).append(n)
            inline = False
    return found


def round_intros(deck: Deck) -> list[tuple[int, int, str]]:
    """(слайд, номер раунда, название) для первой заставки каждого раунда: «II КЕЗЕҢ ЖОЛАЙРЫҚ» → (42, 2, «ЖОЛАЙРЫҚ»)."""
    order, out = deck.slide_order(), []
    for n in range(2, len(order) + 1):
        text = slide_text(deck, order[n - 1]).strip().translate(ROMAN_FIX)
        intro = re.match(r"^(VII|VI|IV|V|III|II|I)\s*КЕЗЕҢ\s*([^a-zа-яәғқңөұүһі]*)", text)
        if intro and not _intro(deck, order[n - 2]):
            out.append((n, ROMAN[intro.group(1)], intro.group(2).strip()))   # вторая заставка (правила) — не в счёт
    return out


def slide_height(deck: Deck) -> int:
    return int(re.search(r'<p:sldSz cx="\d+" cy="(\d+)"', deck.text("ppt/presentation.xml")).group(1))


def spans(numbers: list[int]) -> str:
    """[3, 4, 5, 9] → «3–5, 9»."""
    out, start = [], None
    for i, n in enumerate(numbers):
        if start is None:
            start = n
        if i + 1 == len(numbers) or numbers[i + 1] != n + 1:
            out.append(f"{start}" if start == n else f"{start}–{n}")
            start = None
    return ", ".join(out)


# ---------- медиа ----------


def slide_stats(deck: Deck, part: str) -> SlideStats:
    """Признаки «живого» слайда: фигуры, видео и звук по связям слайда, клики анимации."""
    xml = deck.text(part)
    media = sorted({t.rsplit("/", 1)[-1] for t in deck.rel_targets(part).values() if "/media/" in t})
    ext = [m.lower().rsplit(".", 1)[-1] for m in media]
    return SlideStats(
        shapes=len(re.findall(r"<p:(?:sp|pic|graphicFrame)\b", xml)),
        videos=sum(e in VIDEO_EXT for e in ext),
        audios=sum(e in AUDIO_EXT for e in ext),
        clicks=xml.count('nodeType="clickEffect"'),
        media_names=tuple(media),
        shape_names=tuple(html.unescape(n) for n in re.findall(r'<p:cNvPr\b[^>]*\bname="([^"]*)"', xml)),
    )


def shape_media(deck: Deck, part: str, shape: str) -> str:
    """Файл медиафигуры в ppt/media (имя файла). LookupError — фигуры нет или она не медиа."""
    root = etree.fromstring(deck.read(part))
    for pic in root.iter(f"{P}pic"):
        nv = pic.find(f".//{P}cNvPr")
        if nv is None or (nv.get("name") or "").strip() != shape.strip():
            continue
        rid = next((el.get(f"{R}embed") for el in pic.iter() if isinstance(el.tag, str)
                    and etree.QName(el).localname == "media" and el.get(f"{R}embed")), None)
        target = deck.rel_targets(part).get(rid) if rid else None
        if target:
            return target.rsplit("/", 1)[-1]
    raise LookupError(f"{part}: нет медиафигуры {shape!r}")


def media_has_sound(deck: Deck, media_name: str) -> bool:
    """Звучит ли файл из ppt/media: аудио — всегда, видео — если в нём есть звуковая дорожка."""
    ext = media_name.lower().rsplit(".", 1)[-1]
    if ext in AUDIO_EXT:
        return True
    if ext not in VIDEO_EXT:
        return False
    try:
        return _mp4_has_sound_track(deck.read(f"ppt/media/{media_name}"))
    except KeyError:
        return False


def _mp4_has_sound_track(data: bytes) -> bool:
    """Ищет дорожку с обработчиком 'soun' в атоме moov."""
    moov = _find_atom(data, b"moov")
    if moov is None:
        return b"soun" in data[:1 << 20]  # нестандартный файл: грубая проверка
    start, end = moov
    pos = start
    while True:
        i = data.find(b"hdlr", pos, end)
        if i < 0:
            return False
        # hdlr: +4 version/flags, +4 pre_defined, затем 4 байта типа обработчика
        if data[i + 12: i + 16] == b"soun":
            return True
        pos = i + 4


def _find_atom(data: bytes, want: bytes) -> tuple[int, int] | None:
    """Границы содержимого атома верхнего уровня."""
    pos, size_total = 0, len(data)
    while pos + 8 <= size_total:
        size = int.from_bytes(data[pos: pos + 4], "big")
        kind = data[pos + 4: pos + 8]
        head = 8
        if size == 1:
            size = int.from_bytes(data[pos + 8: pos + 16], "big")
            head = 16
        elif size == 0:
            size = size_total - pos
        if size < head:
            return None
        if kind == want:
            return pos + head, min(pos + size, size_total)
        pos += size
    return None
