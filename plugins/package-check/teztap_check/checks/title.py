"""Титульный слайд против имени файла: номер игры «№259» и дата «10.12.2026» (в имени — TT_259_…_101226)."""

from __future__ import annotations

import re

from ..finding import Finding
from ..package import nfc
from ..reading import visible_text

CHECK = "title"
FIRST = 6          # титульник бывает после дисклеймеров и заставки


def file_date(name: str) -> "str | None":
    """Дата из имени файла «…_101226.pptx» → «10.12.2026»."""
    m = re.search(r"_(\d{2})(\d{2})(\d{2})(?:\D[^_]*)?$", nfc(name).rsplit(".", 1)[0])
    return f"{m.group(1)}.{m.group(2)}.20{m.group(3)}" if m else None


def title_slide(deck) -> "int | None":
    """Титульник — первый из начальных слайдов, где стоит «№…». Номера дальше (договор, лицензия) — не титульник."""
    for n, part in enumerate(deck.slide_order()[:FIRST], 1):
        if re.search(r"№\s*\d+", visible_text(deck, part)):
            return n
    return None


def run(pkg, rules) -> list:
    if pkg.number is None:
        return []
    found, want_date = {}, file_date(pkg.path.name)
    for n in filter(None, [title_slide(pkg.deck)]):
        text = visible_text(pkg.deck, pkg.order[n - 1])
        number = re.search(r"№\s*(\d+)", text)
        if int(number.group(1)) != pkg.number:
            found.setdefault("номер", Finding(CHECK, rules.sev(CHECK), f"Слайд {n}: на титульнике №{number.group(1)}, "
                                              f"а в имени файла — TT_{pkg.number}", (n,), "номер", fix="title"))
        date = re.search(r"\d{2}\.\d{2}\.\d{4}", text)
        if date and want_date and date.group(0) != want_date:
            found.setdefault("дата", Finding(CHECK, rules.sev(CHECK), f"Слайд {n}: на титульнике дата {date.group(0)}, "
                                             f"а в имени файла — {want_date}", (n,), "дата", fix="title"))
    return list(found.values())
