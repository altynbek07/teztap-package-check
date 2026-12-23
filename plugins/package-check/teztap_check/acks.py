"""«Так задумано»: находки, которые редактор подтвердил для этого пакета.

Файл «<имя пакета>.проверка.json» лежит рядом с презентацией у редактора, не в плагине. Исправленная копия
«… түзетілді.pptx» пользуется тем же файлом. Исключения для всех пакетов вносятся в правила."""

from __future__ import annotations

import json
import re
from pathlib import Path

FIXED_SUFFIX = re.compile(r" түзетілді(?: \d+)?$")
LIST = "подтверждено"


def base_stem(pptx: Path) -> str:
    """Имя пакета без расширения и без пометки исправленной копии."""
    return FIXED_SUFFIX.sub("", Path(pptx).stem)


def acks_path(pptx: Path) -> Path:
    return Path(pptx).with_name(base_stem(pptx) + ".проверка.json")


def load_acks(pptx: Path, warnings: "list | None" = None) -> dict:
    """Ключ находки → запись. Файл испорчен — пусто и предупреждение."""
    path = acks_path(pptx)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {a["ключ"]: a for a in data[LIST]}
    except (ValueError, KeyError, TypeError):
        if warnings is not None:
            warnings.append(f"файл «{path.name}» не читается — подтверждённые находки не учтены")
        return {}


def add_ack(pptx: Path, key: str, reason: str, today: str, text: str = "") -> None:
    broken: list = []
    acks = load_acks(pptx, broken)
    if broken:                                   # не затирать прежние подтверждения пустым списком
        raise ValueError(f"{broken[0]}; исправьте или удалите этот файл и повторите")
    acks[key] = {"ключ": key, "причина": reason, "дата": today, "находка": text}
    acks_path(pptx).write_text(json.dumps({LIST: list(acks.values())}, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")


def split(findings: list, acks: dict) -> tuple:
    """(открытые, подтверждённые редактором)."""
    def confirmed(f) -> bool:                       # тот же ключ, но другой текст (заменили ответ) — новая ошибка
        saved = acks.get(f.key)
        return bool(saved) and saved.get("находка", f.text) in ("", f.text)

    return [f for f in findings if not confirmed(f)], [f for f in findings if confirmed(f)]
