"""Таймеры: без звука, когда идёт один; звучит поверх медиа; стартует сам, а медиа — по клику; не запускается."""

from __future__ import annotations

from ..finding import CRITICAL, MINOR, Finding
from ..reading import P
from ..timers import _Slide, timer_changes

CHECK = "timers"


def all_timers(pkg) -> list:
    """(слайд, имя таймера, запускается ли он кликом или анимацией) по всем слайдам с таймером."""
    out = []
    for n, part in enumerate(pkg.order, 1):
        xml = pkg.deck.text(part)
        if "<a:videoFile" not in xml:
            continue
        slide = _Slide(xml, lambda name: True)
        started = {t.get("spid") for cmd in slide.root.iter(f"{P}cmd") for t in cmd.iter(f"{P}spTgt")}
        out += [(n, slide.names.get(sid, "таймер"), sid in started) for sid in slide.timers]
    return out


def run(pkg, rules) -> list:
    answers = {n for rnd in pkg.rounds for n in rnd.answers + rnd.inline_answers}
    out = [Finding(CHECK, rules.sev(CHECK), f"слайд {n}: {c.problem}", (n,), f"{c.timer}:{c.kind}", fix="timers")
           for n, c in timer_changes(pkg.deck) if n not in answers]
    for n, name, started in all_timers(pkg):
        if n in answers:                               # на слайде ответа таймера быть не должно: остался от вопроса
            how = "и запускается" if started else "он не запускается"
            out.append(Finding(CHECK, MINOR, f"слайд {n} (ответ): остался таймер «{name}», {how} — на слайде ответа "
                               f"таймера быть не должно, убрать", (n,), f"{name}:лишний", fix="answer_timers"))
        elif not started:
            out.append(Finding(CHECK, CRITICAL, f"слайд {n}: таймер «{name}» не запускается ни кликом, ни сам — "
                               f"отсчёта не будет", (n,), f"{name}:не запускается"))
    return out
