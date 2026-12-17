"""Логотип TEZTAP на слайде виден дважды: копию логотипа макета поставили на сам слайд в другое место (TT_261,
слайды 133–135 — второй логотип справа вверху).

Логотип — маленькая картинка макета у верхнего края. Не ошибка: копия ровно поверх логотипа макета (TT_261, 50–59)
и логотип над карточкой, когда логотип макета закрыт фото (TT_261, 76–81)."""

from __future__ import annotations

import re

from ..finding import Finding
from ..reading import spans

CHECK = "logos"
SMALL, TOP = 0.1, 0.15      # логотип уже 10 % ширины слайда, его верх — выше 15 % высоты

PIC = re.compile(r"<p:pic>.*?</p:pic>", re.S)
GROUP = re.compile(r"<p:grpSp>.*?</p:grpSp>", re.S)    # в группе свои координаты — такие картинки не смотрим
BLIP = re.compile(r'<a:blip r:embed="([^"]+)"')
BOX = re.compile(r'<a:off x="(-?\d+)" y="(-?\d+)"/>\s*<a:ext cx="(\d+)" cy="(\d+)"')


def pictures(deck, part: str) -> list:
    """Картинки части вне групп: (файл — размер и CRC, x, y, cx, cy)."""
    targets, out = deck.rel_targets(part), []
    for pic in PIC.findall(GROUP.sub("", deck.text(part))):
        rid, box = BLIP.search(pic), BOX.search(pic)
        target = targets.get(rid.group(1)) if rid else None
        if target and box and deck.exists(target):
            out.append((deck.checksum(target), *map(int, box.groups())))
    return out


def _center(p) -> tuple:
    return p[1] + p[3] / 2, p[2] + p[4] / 2


def _covered(logo, others: list) -> bool:
    x, y = _center(logo)
    return any(o[1] <= x <= o[1] + o[3] and o[2] <= y <= o[2] + o[4] for o in others)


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


def run(pkg, rules) -> list:
    deck = pkg.deck
    width, height = map(int, re.search(r'<p:sldSz cx="(\d+)" cy="(\d+)"', deck.text("ppt/presentation.xml")).groups())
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
        others = [p for p in own if p[0] not in files]
        shown = [p for p in own if p[0] in files] + [m for m in marks if not _covered(m, others)]
        if _places(shown) >= 2:
            twice.append(n)
    out = []
    for run_ in _runs(twice):
        where = f"слайд {run_[0]}" if len(run_) == 1 else f"слайды {spans(run_)}"
        out.append(Finding(CHECK, rules.sev(CHECK), f"{where}: логотип TEZTAP виден два раза — лишняя копия на "
                           f"самом слайде, удалить", tuple(run_), "второй логотип"))
    return out
