"""Повтор вопросов против слайда правил раунда: «қайталанады» — блок «СҰРАҚТАРДЫ ҚАЙТАЛАУ» должен быть,
«қайталанбайды» — его быть не должно. Слайд правил молчит — сверка со схемой типа игры (мелочь)."""

from __future__ import annotations

from ..finding import Finding
from ..reading import norm, slide_text

CHECK = "repeat_promise"
YES, NO = "қайталанады", "қайталанбайды"


def promise(pkg, rnd) -> "tuple[bool | None, int]":
    """Что обещают слайды от заставки до первого вопроса: (True | False | None, слайд)."""
    end = min(rnd.slides) if rnd.slides else rnd.intro + 3
    for n in range(rnd.intro, min(end, len(pkg.order) + 1)):
        text = norm(slide_text(pkg.deck, pkg.order[n - 1]))
        if NO in text:
            return False, n
        if YES in text:
            return True, n
    return None, rnd.intro


def run(pkg, rules) -> list:
    if not pkg.readable:
        return []
    out = []
    for rnd in pkg.rounds:
        has = bool(rnd.repeat_mark or rnd.repeats)
        said, n = promise(pkg, rnd)
        if said is True and not has:
            out.append(Finding(CHECK, rules.sev(CHECK), f"{rnd.number}-й раунд: слайд {n} обещает, что вопросы "
                               f"повторяются («{YES}»), а блока «СҰРАҚТАРДЫ ҚАЙТАЛАУ» нет", (n,), f"{rnd.number}:нет"))
        elif said is False and has:
            out.append(Finding(CHECK, rules.sev(CHECK), f"{rnd.number}-й раунд: слайд {n} говорит, что вопросы не "
                               f"повторяются («{NO}»), а блок «СҰРАҚТАРДЫ ҚАЙТАЛАУ» есть (слайд {rnd.repeat_mark})",
                               (n,), f"{rnd.number}:есть"))
        elif said is None and rules.rounds and has != (rnd.number in rules.repeat_in):
            what = "есть" if has else "нет"
            usual = "нет" if has else "есть"
            out.append(Finding(CHECK, rules.sev("repeat_scheme"), f"{rnd.number}-й раунд: повтора вопросов {what}, "
                               f"обычно у типа «{rules.kind_name}» в этом раунде он {usual}; слайд правил про повтор "
                               f"не говорит", (rnd.intro,), f"{rnd.number}:схема"))
    return out
