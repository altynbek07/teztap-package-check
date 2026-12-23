"""Команда проверки пакета.

    check <папка|pptx> [--docx F] [--kind K] [--previous ПАПКА]   отчёт; код 0 — критичного нет, 1 — есть
    pairs <папка|pptx> [--docx F]                                  все пары «вопрос — ответ — строка файла»
    fix   <папка|pptx> [--only labels,highlights,timers,answer_timers,title,overlays,blanks] [--repeat 4:2:117]   починки в копии «… түзетілді.pptx»
    ack   <папка|pptx> <ключ> --reason "…"                         «так задумано» для этого пакета
"""

from __future__ import annotations

import argparse
import datetime
import http.client
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

from . import acks, fixes, report
from .answers import question_answer_pairs
from .checks import answer_key, run_all
from .finding import CRITICAL, FIXES
from .package import KIND_NAMES, find_files, load
from .rules import load_rules, rules_date

PLUGIN_JSON = Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"
VERSION_URL = ("https://raw.githubusercontent.com/altynbek07/teztap-package-check/main/"
               "plugins/package-check/.claude-plugin/plugin.json")
UPDATE_HINT = "обновите плагин и перезапустите проверку"
NO_CHECK = "Не удалось проверить, свежие ли правила — проверка идёт по установленным."


def _version(text: str) -> "tuple | None":
    """Номер версии из текста plugin.json — тройка чисел; не разобрать — None."""
    try:
        found = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", json.loads(text)["version"])
    except (ValueError, KeyError, TypeError):
        return None
    return tuple(map(int, found.groups())) if found else None


def _installed() -> "tuple | None":
    """Версия установленного плагина — из его plugin.json; файла нет или он испорчен — None."""
    try:
        return _version(PLUGIN_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):                      # нет файла или он не в UTF-8
        return None


def plugin_version() -> str:
    """Номер версии для шапки отчёта; поднимается при каждой правке плагина. Не прочитать — пусто."""
    return ".".join(map(str, _installed() or ()))


def _fetch(url: str, timeout: float) -> str:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "teztap-package-check"})
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return reply.read(8192).decode("utf-8", "replace")
    except (OSError, ValueError, http.client.HTTPException):
        return ""


def version_note(timeout: float = 3.0) -> str:
    """Пусто — плагин свежий. Иначе строка для шапки отчёта: вышла версия новее или проверить не удалось.
    Сверяется номер версии этого плагина с его plugin.json в GitHub: правки других плагинов каталога не в счёт."""
    try:
        remote, installed = _version(_fetch(VERSION_URL, timeout)), _installed()
    except Exception:                                  # сверка версии не должна ронять отчёт, что бы ни пришло
        return NO_CHECK
    if remote is None or installed is None:
        return NO_CHECK
    if remote > installed:
        return f"Вышли новые правила (версия {'.'.join(map(str, remote))}): {UPDATE_HINT}."
    return ""


def _open(args):
    """Пакет и предупреждения по аргументам команды."""
    pptx, docx, warnings = find_files(Path(args.target))
    if getattr(args, "docx", None):
        docx = Path(args.docx).expanduser()
        warnings = [w for w in warnings if "файл ответов" not in w]
        if not docx.exists():
            raise FileNotFoundError(f"Нет файла ответов: «{docx}»")
    try:
        return load(pptx, docx, getattr(args, "kind", None)), warnings
    except (zipfile.BadZipFile, KeyError) as error:
        raise FileNotFoundError(f"Файл «{pptx.name}» не открывается как презентация .pptx ({error})")


def _findings(pkg, previous=None) -> list:
    return run_all(pkg, load_rules(pkg.kind), Path(previous).expanduser() if previous else None)


def check(args) -> int:
    pkg, warnings = _open(args)
    with pkg:
        if args.previous and not Path(args.previous).expanduser().is_dir():
            warnings.append(f"папки прошлых пакетов «{args.previous}» нет — сравнение с прошлым пакетом не делалось")
        found = _findings(pkg, args.previous)
        open_, confirmed = acks.split(found, acks.load_acks(pkg.path, warnings))
        note = "" if args.offline else version_note()
        print(report.render(pkg, open_, confirmed, warnings, note, rules_date(), answer_key.compare(pkg)[1],
                            plugin_version()), end="")
    return 1 if any(f.severity == CRITICAL for f in open_) else 0


def pairs(args) -> int:
    pkg, warnings = _open(args)
    with pkg:
        print("\n".join([f"! {w}" for w in warnings] + question_answer_pairs(pkg)))
    return 0


def fix(args) -> int:
    pptx = find_files(Path(args.target))[0]
    only = {name.strip() for name in (args.only or "").split(",") if name.strip()}
    repeats = []
    for item in args.repeat or []:
        if not re.fullmatch(r"\d+:\d+:\d+", item):
            raise ValueError(f"--repeat «{item}»: нужно «раунд:вопрос:слайд повтора», например 4:2:117")
        repeats.append(tuple(int(x) for x in item.split(":")))
    if not only and not repeats:
        raise ValueError("не сказано, что чинить: --only " + ",".join(FIXES) + " и/или --repeat раунд:вопрос:слайд")
    skip: dict = {}
    pkg, _ = _open(args)
    with pkg:                                           # подтверждённое «так задумано» починка не трогает
        docx = pkg.answers_docx
        for f in acks.split(_findings(pkg), acks.load_acks(pptx))[1]:
            if f.fix in only:
                skip.setdefault(f.fix, set()).update(f.slides)
    target, done = fixes.apply(pptx, only, repeats, skip, docx)
    if not target and done:
        print("Починить само не получилось, копия не создавалась:")
        print("\n".join(f" - {line}" for line in done))
        return 0
    if not target:
        print("Чинить нечего: таких ошибок в пакете нет. Копия не создавалась.")
        return 0
    print(f"Исходный файл не изменён. Исправленная копия: {target}")
    print("\n".join(f" - {line}" for line in done))
    print("Теперь проверьте копию ещё раз (check).")
    return 0


def ack(args) -> int:
    pkg, _ = _open(args)
    with pkg:
        finding = next((f for f in _findings(pkg, args.previous) if f.key == args.key), None)
        if not finding:
            raise ValueError(f"находки с ключом «{args.key}» в этом пакете нет — ключ стоит в отчёте в квадратных скобках")
        acks.add_ack(pkg.path, finding.key, args.reason, datetime.date.today().isoformat(), finding.text)
    print(f"Записано в «{acks.acks_path(pkg.path).name}»: {finding.text} — так задумано ({args.reason}).")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="teztap-check", description="Проверка пакета TEZTAP на ошибки")
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="проверить пакет")
    c.add_argument("target", help="папка пакета или файл .pptx")
    c.add_argument("--docx", help="файл ответов, если он не один в папке")
    c.add_argument("--kind", choices=sorted(KIND_NAMES), help="тип игры, если не распознан по имени файла")
    c.add_argument("--previous", help="папка с прошлыми пакетами — сравнить служебные слайды с прошлым пакетом типа")
    c.add_argument("--offline", action="store_true", help="не проверять, вышли ли новые правила")
    c.set_defaults(run=check)
    s = sub.add_parser("pairs", help="все пары «вопрос — ответ на слайде — строка файла ответов»")
    s.add_argument("target")
    s.add_argument("--docx")
    s.set_defaults(run=pairs)
    f = sub.add_parser("fix", help="починить в копии файла")
    f.add_argument("target")
    f.add_argument("--docx")
    f.add_argument("--kind", choices=sorted(KIND_NAMES))
    f.add_argument("--only", help="что чинить, через запятую: " + ", ".join(FIXES))
    f.add_argument("--repeat", action="append", metavar="РАУНД:ВОПРОС:СЛАЙД",
                   help="поставить вопрос раунда на слайд повтора (текст — со слайда вопроса); можно несколько раз")
    f.set_defaults(run=fix)
    a = sub.add_parser("ack", help="отметить находку «так задумано»")
    a.add_argument("target")
    a.add_argument("key", help="ключ находки из отчёта (в квадратных скобках)")
    a.add_argument("--docx", help="тот же файл ответов, что при проверке")
    a.add_argument("--kind", choices=sorted(KIND_NAMES), help="тот же тип игры, что при проверке")
    a.add_argument("--previous", help="та же папка прошлых пакетов, что при проверке")
    a.add_argument("--reason", required=True, help="почему так задумано — словами редактора")
    a.set_defaults(run=ack)
    return p


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):          # консоль Windows бывает cp1251/cp866 — казахские буквы её роняют
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        print(f"Не получилось: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
