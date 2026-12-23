"""Медиа на слайдах вопросов: не запускается, без звука.

В повторе и ответах музыкальных пакетов песни лежат незапущенными всегда — их не смотрим. Видео без звука бывает
задумано (угадать песню по клипу) — несколько слайдов раунда идут одной строкой-вопросом."""

from __future__ import annotations

from ..finding import MINOR, Finding
from ..timers import media_slide_problems, shape_sound

CHECK = "media"


def run(pkg, rules) -> list:
    out = []
    for rnd in pkg.rounds:
        found: dict = {}
        for n in rnd.questions:
            xml, part = pkg.xml(n), pkg.order[n - 1]
            if "<a:videoFile" in xml or "<a:audioFile" in xml:
                for name, kind in media_slide_problems(xml, lambda m, part=part: shape_sound(pkg.deck, part, m)):
                    found.setdefault(kind, []).append((n, name))
        for kind, items in found.items():
            if len(items) > 2:
                slides = tuple(n for n, _ in items)
                out.append(Finding(CHECK, MINOR, f"{rnd.number}-й раунд, вопросы на слайдах "
                                   f"{', '.join(str(n) for n in slides)}: у медиа {kind} — так задумано?",
                                   slides, f"{rnd.number}:{kind}"))
            else:
                out += [Finding(CHECK, rules.sev(CHECK), f"слайд {n}: «{name}» — {kind}", (n,), f"{name}:{kind}")
                        for n, name in items]
    return out
