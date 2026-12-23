"""Находка проверки."""

from __future__ import annotations

from dataclasses import dataclass

CRITICAL, IMPORTANT, MINOR = "critical", "important", "minor"
SEVERITIES = (CRITICAL, IMPORTANT, MINOR)
SEVERITY_NAMES = {CRITICAL: "КРИТИЧНО", IMPORTANT: "ВАЖНО", MINOR: "МЕЛОЧЬ"}
FIXES = ("labels", "highlights", "timers", "title", "answer_timers", "overlays", "blanks")


@dataclass(frozen=True)
class Finding:
    check: str                      # имя проверки: "required", "timers", …
    severity: str                   # "critical" | "important" | "minor"
    text: str                       # по-русски, с номерами слайдов
    slides: tuple = ()
    detail: str = ""                # что именно: "аралық ұпайлар", "II-4"
    fix: "str | None" = None        # имя из FIXES | None

    @property
    def key(self) -> str:
        """По этому ключу редактор подтверждает «так задумано»."""
        return f"{self.check}:{self.detail}:{'-'.join(str(n) for n in self.slides)}"
