#!/usr/bin/env python3
"""Запуск проверки пакета TEZTAP. Только стандартная библиотека: этот файл работает на любом Python 3.

Проверке нужна одна библиотека — lxml. Если она уже есть в этом Python, проверка идёт сразу. Если нет —
один раз создаётся отдельное окружение в ~/.teztap-package-check/venv и lxml ставится туда; системный Python
не меняется.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home() / ".teztap-package-check"
VENV = HOME / "venv"
NEEDS = "lxml"


def say(text):
    print(text, file=sys.stderr, flush=True)


def venv_python():
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def ensure_venv():
    """Окружение с lxml; None — поставить не удалось (причина уже напечатана)."""
    python = venv_python()
    if python.exists() and subprocess.run([str(python), "-c", f"import {NEEDS}"], capture_output=True).returncode == 0:
        return python
    say("Первый запуск: ставлю библиотеку lxml в отдельное окружение (один раз, около минуты)…")
    HOME.mkdir(parents=True, exist_ok=True)
    made = subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], capture_output=True, text=True)
    if made.returncode != 0:
        say("Не получилось создать окружение Python:\n" + (made.stderr or made.stdout).strip())
        return None
    got = subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", NEEDS],
                         capture_output=True, text=True)
    if got.returncode != 0:
        say("Не получилось установить lxml (нужен интернет):\n" + (got.stderr or got.stdout).strip()[-1500:])
        say(f"Можно поставить вручную: «{python}» -m pip install lxml")
        return None
    return python


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if sys.version_info < (3, 9):
        say("Нужен Python 3.9 или новее, а здесь %d.%d. Установите свежий Python с python.org." % sys.version_info[:2])
        return 2
    try:
        import lxml  # noqa: F401
    except ImportError:
        python = ensure_venv()
        if python is None:
            return 2
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1")
        return subprocess.run([str(python), "-m", "teztap_check.cli"] + sys.argv[1:], env=env).returncode
    sys.path.insert(0, str(ROOT))
    from teztap_check.cli import main as run
    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
