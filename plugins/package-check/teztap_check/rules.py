"""Правила проверки: общее ядро (rules/common.json) и надстройка типа игры (rules/<тип>.json).

Правила лежат отдельно от кода и читаются человеком: что обязательно в пакете, решает Алтынбек.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
VERSION_FILE = RULES_DIR.parent / "VERSION"


@dataclass(frozen=True)
class Required:
    id: str
    marker: str                    # ищется в тексте слайда: нижний регистр, пробелы схлопнуты
    name: str                      # как назвать слайд в отчёте
    severity: str = "critical"


@dataclass
class Rules:
    date: str                                        # дата правил из VERSION
    kind_name: str = ""
    rounds: "list[int] | None" = None                # вопросов по раундам
    rounds_severity: str = "critical"
    repeat_in: list = field(default_factory=list)    # раунды, где обычно есть повтор
    required: list = field(default_factory=list)     # Required
    ending: list = field(default_factory=list)       # Required: слайды концовки по порядку
    foreign_ending: list = field(default_factory=list)   # маркеры концовки чужого типа
    full_slide: dict = field(default_factory=dict)   # признаки «живого» слайда концовки
    promo_count: int = 0
    promo_since: str = ""                            # с какой даты игры промо-ролик обязателен (ГГГГ-ММ-ДД)
    round_titles: str = "all"                        # "all" | "bare" | "none"
    severity: dict = field(default_factory=dict)     # важность по имени проверки
    rounds_from_slide: bool = False                  # число вопросов раунда — с его заставки, схема — запасная
    round_variants: list = field(default_factory=list)   # раунды со своей раскладкой: {"marker", "questions", …}

    def sev(self, check: str) -> str:
        return self.severity.get(check, "important")


def rules_date() -> str:
    return VERSION_FILE.read_text(encoding="utf-8").strip()


def _read(name: str) -> dict:
    return json.loads((RULES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def load_rules(kind: "str | None") -> Rules:
    common = _read("common")
    own = _read(kind) if kind else {}
    return Rules(
        date=rules_date(),
        kind_name=own.get("name", ""),
        rounds=own.get("rounds"),
        rounds_severity=own.get("rounds_severity", "critical"),
        repeat_in=own.get("repeat_in", []),
        required=[Required(**r) for r in common["required"] + own.get("required", [])],
        ending=[Required(id=e["marker"], marker=e["marker"], name=e["name"]) for e in own.get("ending", [])],
        foreign_ending=own.get("foreign_ending", []),
        full_slide={**common["full_slide"], **own.get("full_slide", {})},
        promo_count=own.get("promo_count", common["promo_count"]),
        promo_since=own.get("promo_since", common.get("promo_since", "")),
        round_titles=own.get("round_titles", "all"),
        severity={**common["severity"], **own.get("severity", {})},
        rounds_from_slide=own.get("rounds_from_slide", False),
        round_variants=own.get("round_variants", []),
    )
