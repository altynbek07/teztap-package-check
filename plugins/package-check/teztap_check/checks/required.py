"""Обязательные слайды: общее ядро и концовка типа игры. Что обязательно — записано в правилах."""

from __future__ import annotations

from ..finding import Finding
from ..reading import norm, slide_stats, visible_text

CHECK = "required"
STORIES_WINNER = "stories_winner"


def slide_texts(pkg) -> list:
    """Текст каждого слайда для поиска маркеров."""
    return [norm(visible_text(pkg.deck, part)) for part in pkg.order]


def ending_start(pkg) -> int:
    """Номер первого слайда после ответов последнего раунда (0 — раундов нет: смотреть весь пакет)."""
    last = pkg.rounds[-1] if pkg.rounds else None
    return max(last.slides) + 1 if last and last.slides else 0


def find_marker(texts: list, marker: str, start: int = 0) -> list:
    return [n for n, text in enumerate(texts, 1) if n >= start and marker in text]


def _empty_after_rounds(pkg) -> "int | None":
    for n in range(max(ending_start(pkg), 1), len(pkg.order) + 1):
        if slide_stats(pkg.deck, pkg.order[n - 1]).shapes == 0:
            return n
    return None


def run(pkg, rules) -> list:
    texts, out = slide_texts(pkg), []
    for req in rules.required:
        if find_marker(texts, req.marker):
            continue
        empty = _empty_after_rounds(pkg) if req.id == STORIES_WINNER else None
        if empty:
            out.append(Finding(CHECK, req.severity, f"Слайд {empty} пустой — на его месте должен быть {req.name}",
                               (empty,), req.marker))
        else:
            out.append(Finding(CHECK, req.severity, f"Нет слайда {req.name}", (), req.marker))
    ending = [(e, find_marker(texts, e.marker, ending_start(pkg))) for e in rules.ending]
    for i, (e, found) in enumerate(ending):
        if found:
            continue
        after = next((hits[0] for _, hits in ending[i + 1:] if hits), None)
        hint = f" — должен стоять перед слайдом {after}" if after else ""
        out.append(Finding(CHECK, e.severity, f"Нет слайда {e.name}{hint}", (), e.marker))
    return out
