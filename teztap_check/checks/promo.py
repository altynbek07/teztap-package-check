"""Промо-ролик перед перерывами: слайд с видео, фигура которого названа «…promo…»."""

from __future__ import annotations

from ..finding import Finding
from ..reading import slide_stats, spans

CHECK = "promo"


def run(pkg, rules) -> list:
    if not rules.promo_count:
        return []
    slides = [n for n, part in enumerate(pkg.order, 1)
              if any("promo" in name.lower() for name in slide_stats(pkg.deck, part).shape_names)]
    if len(slides) >= rules.promo_count:
        return []
    text = "Нет промо-ролика перед экраном перерыва" if not slides else \
        f"Промо-ролик только на слайде {spans(slides)} — нужен перед каждым экраном перерыва ({rules.promo_count})"
    return [Finding(CHECK, rules.sev(CHECK), text, tuple(slides), "мало")]
