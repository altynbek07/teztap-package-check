"""Таймер «ПАРАҚТАРДЫ ТАПСЫРАМЫЗ» перед ответами раунда: за это время команды сдают бланки.

У I–VI раундов франшизы надпись и видео таймера стоят на макете слайда, сам слайд пустой; у VII раунда — на самом
слайде; бывает таймер видео без надписи. Поэтому пропажей считается только «ДҰРЫС ЖАУАПТАР» сразу после вопроса или
повтора. TT_261: в VI раунде таймера не было, ведущий заметил уже на игре (15.12.2026); так же было в TT_242 и TT_248."""

from __future__ import annotations

from ..finding import Finding
from ..reading import ANSWERS_MARK, label, shapes, slide_text

CHECK = "submit_timer"


def _headings(pkg) -> list:
    """(номер слайда «ДҰРЫС ЖАУАПТАР», раунд вопроса перед ним | None)."""
    out = []
    for n in range(2, len(pkg.order) + 1):
        here = pkg.xml(n)
        if ANSWERS_MARK in slide_text(pkg.deck, pkg.order[n - 1]).replace(" ", "") and label(shapes(here)) is None:
            out.append((n, label(shapes(pkg.xml(n - 1)))))
    return out


def run(pkg, rules) -> list:
    headings = _headings(pkg)
    timers = [n - 1 for n, before in headings if before is None]   # слайд перед ответами другого раунда
    out = []
    for n, rnd in headings:
        if rnd is None:
            continue
        donor = max((t for t in timers if t < n), default=min(timers, default=None))
        copy = f" — скопировать таймер другого раунда (слайд {donor}) и поставить перед ним" if donor else ""
        out.append(Finding(CHECK, rules.sev(CHECK),
                           f"{rnd}-й раунд: нет таймера «ПАРАҚТАРДЫ ТАПСЫРАМЫЗ» — после последнего вопроса сразу "
                           f"«ДҰРЫС ЖАУАПТАР» (слайд {n}), командам не дают времени сдать бланки{copy}", (n,), f"{rnd}"))
    return out
