"""Промо-ролик TEZTAP Online перед экранами перерыва: слайд с видео, фигура которого названа «…promo…».
Обязателен в пакетах игр с даты запуска TEZTAP Online (правило promo_since)."""

from __future__ import annotations

from ..finding import Finding
from ..reading import slide_stats, spans
from .title import file_date

CHECK = "promo"


def run(pkg, rules) -> list:
    if not rules.promo_count:
        return []
    played = file_date(pkg.path.name)                  # «10.12.2026»; ролик появился не сразу — в старых пакетах его нет
    if played and rules.promo_since and "-".join(reversed(played.split("."))) < rules.promo_since:
        return []
    slides = [n for n, part in enumerate(pkg.order, 1)
              if any("promo" in name.lower() for name in slide_stats(pkg.deck, part).shape_names)]
    if len(slides) >= rules.promo_count:
        return []
    text = "Нет промо-ролика перед экраном перерыва" if not slides else \
        f"Промо-ролик только на слайде {spans(slides)} — нужен перед каждым экраном перерыва ({rules.promo_count})"
    return [Finding(CHECK, rules.sev(CHECK), text, tuple(slides), "мало")]
