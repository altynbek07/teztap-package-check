"""Выделение анимацией на слайде вопроса или повтора: ответ подсвечивается до показа ответов."""

from __future__ import annotations

from ..finding import Finding
from ..reading import highlighted, shapes

CHECK = "highlights"


def lit(xml: str) -> list:
    """Тексты (или имена) фигур, которые выделяет анимация."""
    by_id = {s.sid: s for s in shapes(xml)}
    return [by_id[i].text or by_id[i].name for i in dict.fromkeys(highlighted(xml)) if i in by_id]


def run(pkg, rules) -> list:
    if not pkg.readable:
        return []
    out = []
    for rnd in pkg.rounds:
        for n in rnd.questions + rnd.repeats:
            found = lit(pkg.xml(n))
            if found:
                out.append(Finding(CHECK, rules.sev(CHECK),
                                   f"слайд {n} (вопрос {rnd.number}-го раунда): анимация выделяет "
                                   f"«{' / '.join(found)}» — как будто ответ, убрать", (n,), f"{rnd.number}", fix="highlights"))
    return out
