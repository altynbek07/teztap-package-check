"""Таймеры: без звука, когда идёт один; звучит поверх медиа; стартует сам, а медиа — по клику."""

from __future__ import annotations

from ..finding import Finding
from ..timers import timer_changes

CHECK = "timers"


def run(pkg, rules) -> list:
    return [Finding(CHECK, rules.sev(CHECK), f"слайд {n}: {c.problem}", (n,), f"{c.timer}:{c.kind}", fix="timers")
            for n, c in timer_changes(pkg.deck)]
