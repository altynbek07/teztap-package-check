"""Надпись поверх текста стоит не на своём слове. На слайде ответа франшиза кладёт поверх текста вопроса
надпись того же кегля со словом из текста — другим цветом, чтобы слово «загорелось». В TT_262 красное «сусын»
легло на 6 пт левее слова «сусынды», и буквы на экране двоились. Красное «шаршы» оказалось на словах «жасырып
отырған», а не на «шаршы». Так бывает, когда надпись ставят на компьютере без шрифта текста: строки там
переносятся по-другому.

Место слова считается по ширинам букв шрифта из teztap_check/fonts (сейчас Gilroy), поэтому самому редактору
шрифт не нужен. Текст в незнакомом шрифте или со сложной вёрсткой (отступы, интервалы, выключка по ширине)
не проверяется: лучше промолчать, чем ошибиться."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from lxml import etree

from ..finding import Finding
from ..reading import A, P

CHECK = "overlays"
FONTS = Path(__file__).resolve().parent.parent / "fonts"
PT = 12700                                   # EMU в пункте
INSETS = (91440, 45720, 91440, 45720)        # поля надписи PowerPoint по умолчанию: слева, сверху, справа, снизу
SHIFT_X = 0.12                               # сдвиг вбок больше этой доли кегля виден: буквы двоятся
SHIFT_Y = 0.25                               # сдвиг по высоте — доля высоты строки
SAME_SIZE = 0.1                              # надпись поверх слова — того же кегля, что текст (±10%)
LONGEST = 40                                 # надпись — слово или короткая фраза, не целый текст
FILLS = ("solidFill", "gradFill", "blipFill", "pattFill", "grpFill")


@lru_cache(maxsize=None)
def known_fonts() -> dict:
    """Шрифты с таблицей ширин: имя гарнитуры → таблица."""
    out = {}
    for path in FONTS.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[data["name"]] = data
    return out


def low(text: str) -> str:
    """Нижний регистр буква в букву: «İ».lower() — две буквы, а позиции в тексте должны сохраниться."""
    return "".join(ch.lower()[:1] for ch in text)


@dataclass
class Box:
    """Надпись с текстом, вёрстку которой можно посчитать."""
    sid: str
    paras: list            # строки-абзацы; разрыв строки внутри абзаца — тоже новая строка
    origin: list           # для каждой: (номер a:p в фигуре, с какой буквы абзаца она начинается; a:br — одна буква)
    x: int
    y: int
    cx: int
    cy: int
    insets: tuple
    widths: dict           # ширины букв начертания, в единицах шрифта
    units: int
    size: float            # кегль, пт
    line: float            # высота строки, EMU
    align: str             # l | ctr | r
    anchor: str            # t | ctr | b
    wrap: bool
    transparent: bool

    @property
    def text(self) -> str:
        return " ".join(self.paras)

    def width(self, text: str) -> float:
        """Ширина текста в EMU. Буквы нет в таблице — как у «о»."""
        default = self.widths.get("о", self.units / 2)
        return sum(self.widths.get(ch, default) for ch in text) * self.size / self.units * PT

    def lines(self) -> list:
        """Строки так, как их переносит PowerPoint (слово не влезло — на новую строку):
        (номер строки-абзаца, с какой её буквы строка начинается, текст строки)."""
        room, out = self.cx - self.insets[0] - self.insets[2], []
        for i, para in enumerate(self.paras):
            start = 0
            for m in re.finditer(r"[^ ]+", para):
                if m.start() > start and self.wrap and self.width(para[start:m.end()]) > room:
                    out.append((i, start, para[start:m.start()].rstrip(" ")))
                    start = m.start()
            out.append((i, start, para[start:]))
        return out

    def left(self, line: str) -> float:
        """Где начинается строка."""
        room, w = self.cx - self.insets[0] - self.insets[2], self.width(line.rstrip(" "))
        shift = {"ctr": (room - w) / 2, "r": room - w}.get(self.align, 0)
        return self.x + self.insets[0] + shift

    def top(self, count: int) -> float:
        """Верх первой строки, если строк count."""
        room, content = self.cy - self.insets[1] - self.insets[3], count * self.line
        shift = {"ctr": (room - content) / 2, "b": room - content}.get(self.anchor, 0)
        return self.y + self.insets[1] + shift


def _attr(el, name: str, default=None):
    return default if el is None else el.get(name, default)


def _one(values: list):
    """Одно значение на все куски текста или None."""
    return values[0] if values and all(v == values[0] for v in values) else None


def box(sp) -> "Box | None":
    """Надпись фигуры или None, если её вёрстку не посчитать."""
    if sp.find(f"{P}nvSpPr/{P}nvPr/{P}ph") is not None:            # заполнитель макета: свойства — в макете
        return None
    sp_pr, body = sp.find(f"{P}spPr"), sp.find(f"{P}txBody")
    xfrm = None if sp_pr is None else sp_pr.find(f"{A}xfrm")
    if body is None or xfrm is None or xfrm.find(f"{A}off") is None or xfrm.find(f"{A}ext") is None:
        return None
    if int(_attr(xfrm, "rot", 0)) or _attr(xfrm, "flipH") == "1" or _attr(xfrm, "flipV") == "1":
        return None
    pr = body.find(f"{A}bodyPr")
    if _attr(pr, "vert", "horz") != "horz" or int(_attr(pr, "rot", 0)):
        return None
    default = body.find(f"{A}lstStyle/{A}lvl1pPr/{A}defRPr")
    default_face = _attr(None if default is None else default.find(f"{A}latin"), "typeface")
    paras, origin, faces, sizes, bolds, aligns, spacing = [], [], [], [], [], [], []
    for pi, p in enumerate(body.findall(f"{A}p")):
        ppr = p.find(f"{A}pPr")
        if any(int(_attr(ppr, k, 0)) for k in ("marL", "marR", "indent", "lvl")):
            return None
        for gap in ("spcBef", "spcAft"):
            el = None if ppr is None else ppr.find(f"{A}{gap}")
            if el is not None and any(int(x.get("val", 0)) for x in el):
                return None
        lnspc = None if ppr is None else ppr.find(f"{A}lnSpc/{A}spcPct")
        if ppr is not None and ppr.find(f"{A}lnSpc") is not None and lnspc is None:
            return None                                             # интервал в пунктах — не считаем
        text = ""
        for el in p:
            tag = etree.QName(el).localname
            if tag == "br":
                text += "\n"
            elif tag in ("r", "fld"):
                piece = "".join(t.text or "" for t in el.iter(f"{A}t"))
                text += piece
                if piece.strip():
                    rpr = el.find(f"{A}rPr")
                    latin = None if rpr is None else rpr.find(f"{A}latin")
                    faces.append(_attr(latin, "typeface") or default_face)
                    sizes.append(_attr(rpr, "sz") or _attr(default, "sz"))
                    bolds.append((_attr(rpr, "b") or _attr(default, "b") or "0") in ("1", "true"))
                    if int(_attr(rpr, "spc", 0) or _attr(default, "spc", 0)):
                        return None                                 # разрядка букв — не считаем
        if text.strip():
            aligns.append(_attr(ppr, "algn", "l"))
            spacing.append(int(_attr(lnspc, "val", 100000)))
        start = 0
        for part in text.split("\n"):
            paras.append(part)
            origin.append((pi, start))
            start += len(part) + 1
    face, size, bold, align, pct = _one(faces), _one(sizes), _one(bolds), _one(aligns), _one(spacing)
    font = known_fonts().get(face)
    if not font or not size or bold is None or not pct or align not in ("l", "ctr", "r"):
        return None
    fit = None if pr is None else pr.find(f"{A}normAutofit")
    scale = int(_attr(fit, "fontScale", 100000)) / 100000
    squeeze = 1 - int(_attr(fit, "lnSpcReduction", 0)) / 100000
    points = int(size) / 100 * scale
    filled = any(sp_pr.find(f"{A}{f}") is not None for f in FILLS) or (
        sp_pr.find(f"{A}noFill") is None and _attr(sp.find(f"{P}style/{A}fillRef"), "idx", "0") != "0")
    off, ext = xfrm.find(f"{A}off"), xfrm.find(f"{A}ext")
    return Box(
        sid=sp.find(f"{P}nvSpPr/{P}cNvPr").get("id"), paras=paras, origin=origin,
        x=int(off.get("x")), y=int(off.get("y")), cx=int(ext.get("cx")), cy=int(ext.get("cy")),
        insets=tuple(int(_attr(pr, k, d)) for k, d in zip(("lIns", "tIns", "rIns", "bIns"), INSETS)),
        widths=font["bold" if bold else "regular"], units=font["units"], size=points,
        line=points * font["line"] * pct / 100000 * squeeze * PT, align=align, anchor=_attr(pr, "anchor", "t"),
        wrap=_attr(pr, "wrap", "square") != "none", transparent=not filled)


@dataclass(frozen=True)
class Miss:
    """Надпись sid не на своём слове в тексте фигуры base: насколько слово в тексте правее и ниже надписи (EMU),
    что под надписью сейчас и где слово в тексте — номер a:p и буква в нём."""
    sid: str
    base: str
    word: str
    dx: int
    dy: int
    size: float
    line: float
    under: str
    para: int
    offset: int


def _place(base: Box, word: str, left: float, top: float) -> "tuple | None":
    """Ближайшее к (left, top) место слова в тексте base: (x, y, расстояние, номер a:p, буква в нём) или None."""
    lines, best = base.lines(), None
    first = base.top(len(lines))
    for k, (i, start, line) in enumerate(lines):
        for m in re.finditer(re.escape(low(word)), low(line)):
            x = base.left(line) + base.width(line[:m.start()])
            y = first + k * base.line
            far = abs(x - left) / (base.size * PT) + abs(y - top) / base.line
            if best is None or far < best[2]:
                p, at = base.origin[i]
                best = (x, y, far, p, at + start + m.start())
    return best


def _under(base: Box, left: float, top: float, width: float) -> str:
    """Слова base, которые надпись закрывает хотя бы на четверть: строка — по высоте надписи."""
    lines = base.lines()
    k = round((top - base.top(len(lines))) / base.line)
    if not 0 <= k < len(lines):
        return ""
    line, got = lines[k][2], []
    start = base.left(line)
    for m in re.finditer(r"\S+", line):
        x, w = start + base.width(line[:m.start()]), base.width(m.group(0))
        if min(x + w, left + width) - max(x, left) >= w / 4:
            got.append(m.group(0))
    return " ".join(got).strip(" ,.;:«»")


def _covers(base: Box, left: float, top: float, width: float, line: float) -> bool:
    """Надпись лежит на строках текста base, а не рядом или в пустой части его рамки."""
    lines = base.lines()
    first = base.top(len(lines))
    return (base.x < left + width and left < base.x + base.cx
            and first - line / 2 < top < first + len(lines) * base.line - line / 2)


def misplaced(xml: str) -> list:
    """Надписи слайда, которые стоят не на своём слове в тексте под ними. Текстов под надписью с этим словом
    бывает несколько — надпись на месте, если она на слове хотя бы одного; иначе сравнивается с ближайшим."""
    root = etree.fromstring(xml.encode())
    tree = root.find(f".//{P}cSld/{P}spTree")
    if tree is None:
        return []
    boxes = [b for b in (box(sp) for sp in tree.findall(f"{P}sp")) if b and b.text.strip()]
    out = []
    for k, top_box in enumerate(boxes):
        word = top_box.text.strip()
        if (not top_box.transparent or len(top_box.paras) != 1 or len(word) > LONGEST
                or not re.search(r"[^\W\d_]{2}", word)):
            continue
        lines = top_box.lines()
        if len(lines) != 1:
            continue
        line = lines[0][2]
        indent = len(line) - len(line.lstrip())                        # пробелы перед словом сдвигают буквы
        left = top_box.left(line) + top_box.width(line[:indent])
        top, width = top_box.top(1), top_box.width(word)
        best = None
        for base in boxes[:k]:                                          # текст лежит ниже надписи
            if (len(base.text) <= len(word) or low(word) not in low(base.text)
                    or abs(top_box.size - base.size) > SAME_SIZE * base.size
                    or not _covers(base, left, top, width, top_box.line)):
                continue
            place = _place(base, word, left, top)
            if place is not None and (best is None or place[2] < best[1][2]):
                best = (base, place)
        if best is None:
            continue
        base, place = best
        dx, dy = place[0] - left, place[1] - top
        if abs(dx) > SHIFT_X * base.size * PT or abs(dy) > SHIFT_Y * base.line:
            out.append(Miss(top_box.sid, base.sid, word, round(dx), round(dy), base.size, base.line,
                            _under(base, left, top, width), place[3], place[4]))
    return out


def where(miss: Miss) -> str:
    """«стоит на 6 пт левее слова …» или «лежит на «жасырып отырған», а не на слове «шаршы»»."""
    if miss.under and low(miss.word) not in low(miss.under):
        return f"лежит на «{miss.under}», а не на слове «{miss.word}» в тексте"
    parts = []
    if abs(miss.dy) > SHIFT_Y * miss.line:
        parts.append(f"на {abs(miss.dy) / PT:.0f} пт {'выше' if miss.dy > 0 else 'ниже'}")
    if abs(miss.dx) > SHIFT_X * miss.size * PT:
        parts.append(f"на {abs(miss.dx) / PT:.0f} пт {'левее' if miss.dx > 0 else 'правее'}")
    return f"стоит {' и '.join(parts)} слова «{miss.word}» в тексте — буквы двоятся"


def run(pkg, rules) -> list:
    out = []
    for n, part in enumerate(pkg.order, 1):
        xml = pkg.deck.text(part)
        if xml.count("<a:t>") < 2:
            continue
        for miss in misplaced(xml):
            out.append(Finding(CHECK, rules.sev(CHECK), f"Слайд {n}: надпись «{miss.word}» поверх текста "
                               f"{where(miss)}", (n,), miss.word, fix="overlays"))
    return out
