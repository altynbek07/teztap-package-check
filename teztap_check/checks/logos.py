"""Логотип TEZTAP на слайде виден дважды: копию логотипа макета поставили на сам слайд в другое место (TT_261,
слайды 133–135, TT_248, слайд 186 — второй логотип справа вверху).

Логотип — маленькая картинка макета у верхнего края. Не ошибка: копия ровно поверх логотипа макета (TT_261, 50–59),
логотип над карточкой, когда логотип макета закрыт фото (TT_261, 76–81), копия за краем слайда или под картинкой,
что лежит выше неё, и маленькие картинки самого макета без копий на слайде."""

from __future__ import annotations

import re

from lxml import etree

from ..finding import Finding
from ..reading import spans

CHECK = "logos"
SMALL, TOP = 0.1, 0.15      # логотип уже 10 % ширины слайда, его верх — выше 15 % высоты

NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
PIC, GROUP, EMBED = (f"{{{NS['p']}}}pic", f"{{{NS['p']}}}grpSp", f"{{{NS['r']}}}embed")


def _box(xfrm) -> "tuple | None":
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    return int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))


def pictures(deck, part: str) -> list:
    """Фигуры верхнего уровня, что бывают логотипом или закрывают его, снизу вверх: (файл, x, y, cx, cy).
    Файл — размер и CRC картинки; у группы с картинками — None: внутри свои координаты, берём её рамку."""
    targets, out = deck.rel_targets(part), []
    tree = etree.fromstring(deck.read(part)).find("p:cSld/p:spTree", NS)
    for node in (tree if tree is not None else []):
        if node.tag == PIC:
            blip, xfrm = node.find(".//a:blip", NS), node.find("p:spPr/a:xfrm", NS)
            target = targets.get(blip.get(EMBED)) if blip is not None else None
            box = _box(xfrm) if xfrm is not None else None
            if target and box and deck.exists(target):
                out.append((deck.checksum(target), *box))
        elif node.tag == GROUP and node.find(".//p:pic", NS) is not None:
            xfrm = node.find("p:grpSpPr/a:xfrm", NS)
            box = _box(xfrm) if xfrm is not None else None
            if box:
                out.append((None, *box))
    return out


def _center(p) -> tuple:
    return p[1] + p[3] / 2, p[2] + p[4] / 2


def _covered(logo, covers: list) -> bool:
    x, y = _center(logo)
    return any(c[1] <= x <= c[1] + c[3] and c[2] <= y <= c[2] + c[4] for c in covers)


def _places(logos: list) -> int:
    """Сколько разных мест: копии, сдвинутые меньше чем на полразмера, — одно место."""
    seen: list = []
    for p in logos:
        x, y = _center(p)
        if not any(abs(x - sx) < p[3] / 2 and abs(y - sy) < p[4] / 2 for sx, sy in seen):
            seen.append((x, y))
    return len(seen)


def _runs(numbers: list) -> list:
    """[2, 3, 4, 9] → [[2, 3, 4], [9]]."""
    out: list = []
    for n in numbers:
        if out and out[-1][-1] == n - 1:
            out[-1].append(n)
        else:
            out.append([n])
    return out


def slide_size(deck) -> tuple:
    size = re.search(r"<p:sldSz\b[^>]*>", deck.text("ppt/presentation.xml")).group(0)
    return int(re.search(r'\bcx="(\d+)"', size).group(1)), int(re.search(r'\bcy="(\d+)"', size).group(1))


def run(pkg, rules) -> list:
    deck = pkg.deck
    width, height = slide_size(deck)

    def on_slide(p) -> bool:
        x, y = _center(p)
        return 0 <= x <= width and 0 <= y <= height

    layouts: dict = {}
    twice = []
    for n, part in enumerate(pkg.order, 1):
        layout = next((t for t in deck.rel_targets(part).values() if "/slideLayouts/" in t), None)
        if layout not in layouts:
            layouts[layout] = [p for p in pictures(deck, layout) if p[3] < SMALL * width and p[2] < TOP * height] \
                if layout and deck.exists(layout) else []
        marks = layouts[layout]
        if not marks:
            continue
        files = {m[0] for m in marks}
        own = pictures(deck, part)
        covers = [p for p in own if p[0] not in files]
        copies = [p for i, p in enumerate(own) if p[0] in files and on_slide(p)
                  and not _covered(p, [c for c in own[i + 1:] if c[0] not in files])]
        if not copies:
            continue
        shown = [m for m in marks if on_slide(m) and not _covered(m, covers)]
        if _places(shown + copies) > max(1, _places(shown)):
            twice.append(n)
    out = []
    for run_ in _runs(twice):
        where = f"слайд {run_[0]}" if len(run_) == 1 else f"слайды {spans(run_)}"
        out.append(Finding(CHECK, rules.sev(CHECK), f"{where}: логотип TEZTAP виден два раза — лишняя копия на "
                           f"самом слайде, удалить", tuple(run_), "второй логотип"))
    return out
