import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from teztap_check import cli
from teztap_check.cli import main, version_note

from factory import answer_key, classic, find, make_docx, make_pptx, where

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(cli, "version_note", lambda timeout=3.0: "")


def broken_classic(tmp_path):
    slides = classic()
    del slides[find(slides, "АРАЛЫҚ ҰПАЙЛАР")]
    slides[where(slides, 2, 4)].texts[0] = "6-КЕЗЕҢ"
    return make_pptx(tmp_path, slides)


def test_check_prints_header_and_exit_code(tmp_path, capsys):
    make_pptx(tmp_path, classic())
    make_docx(tmp_path, answer_key([7, 7, 7, 9, 4, 7]))
    assert main(["check", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Пакет TT_900_классика_ХХ_010127 · тип: классика · правила от " in out
    assert "КРИТИЧНО" not in out and "расхождений нет (41 пара сверена с файлом ответов)" in out


def test_check_exit_1_on_critical(tmp_path, capsys):
    broken_classic(tmp_path)
    assert main(["check", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "КРИТИЧНО (1)" in out and "ВАЖНО (1)" in out
    assert "[required:аралық ұпайлар:]" in out and "(можно починить: labels)" in out
    assert out.index("КРИТИЧНО") < out.index("ВАЖНО")


def test_output_survives_cp1251_console(tmp_path):
    broken_classic(tmp_path)                       # в отчёте будет «Аралық ұпайлар» — буквы, которых нет в cp1251
    r = subprocess.run([sys.executable, "-m", "teztap_check.cli", "check", str(tmp_path), "--offline"], cwd=ROOT,
                       env={**os.environ, "PYTHONIOENCODING": "cp1251"}, capture_output=True)
    assert r.returncode == 1 and b"Traceback" not in r.stderr
    assert "«Аралық ұпайлар»" in r.stdout.decode("utf-8")


def test_launcher_runs_the_check(tmp_path):
    make_pptx(tmp_path, classic())
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "teztap-check.py"), "check", str(tmp_path), "--offline"],
                       cwd=tmp_path, capture_output=True)
    assert r.returncode == 0 and "Пакет TT_900".encode() in r.stdout


def test_two_docx_means_no_key_check_and_a_warning(tmp_path, capsys):
    make_pptx(tmp_path, classic())
    make_docx(tmp_path, answer_key([7, 7, 7, 9, 4, 7]), "жауап 1.docx")
    make_docx(tmp_path, answer_key([7, 7, 7, 9, 4, 7]), "жауап 2.docx")
    assert main(["check", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "несколько .docx" in out and "сверена" not in out


def test_explicit_docx_and_kind(tmp_path, capsys):
    pptx = make_pptx(tmp_path, classic(), "презентация.pptx")
    key = answer_key([7, 7, 7, 9, 4, 7])
    key[1][0] = "Қате"
    (tmp_path / "other").mkdir()
    docx = make_docx(tmp_path / "other", key, "key.docx")
    assert main(["check", str(pptx)]) == 0 and "тип: не распознан" in capsys.readouterr().out
    assert main(["check", str(pptx), "--kind", "classic", "--docx", str(docx)]) == 1
    assert "Қате" in capsys.readouterr().out


def test_version_note_without_network_is_fast(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    t = time.monotonic()
    note = version_note()
    assert "не удалось" in note.lower() and time.monotonic() - t < 3


class _Reply:
    def __init__(self, text): self.text = text
    def read(self, n=-1): return self.text.encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _remote(monkeypatch, text):
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Reply(text))


def test_version_note_newer_and_same(monkeypatch):
    """Сверяется номер версии плагина: новее в GitHub — «вышли новые правила», тот же или старее — пусто."""
    monkeypatch.undo()
    _remote(monkeypatch, '{"name": "teztap-package-check", "version": "99.0.0"}')
    assert version_note() == "Вышли новые правила (версия 99.0.0): обновите плагин и перезапустите проверку."
    _remote(monkeypatch, cli.PLUGIN_JSON.read_text(encoding="utf-8"))
    assert version_note() == ""
    _remote(monkeypatch, '{"version": "0.0.1"}')
    assert version_note() == ""
    for broken in ("<html>404</html>", '{"version": "новая"}', '{"name": "x"}', "[]", '{"version": 2}'):
        _remote(monkeypatch, broken)
        assert "не удалось" in version_note().lower(), broken


def test_version_is_compared_as_numbers_not_text(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(cli, "PLUGIN_JSON", type("F", (), {"read_text": lambda self, encoding: '{"version": "1.9.0"}'})())
    _remote(monkeypatch, '{"version": "1.10.0"}')
    assert version_note().startswith("Вышли новые правила (версия 1.10.0)")


def test_broken_plugin_json_does_not_break_the_check(tmp_path, capsys, monkeypatch):
    """Свой plugin.json не читается — проверка идёт, в шапке нет версии, сверка честно говорит «не удалось»."""
    monkeypatch.undo()
    for broken in (tmp_path / "нет.json", tmp_path / "plugin.json"):
        (tmp_path / "plugin.json").write_text("{", encoding="utf-8")
        monkeypatch.setattr(cli, "PLUGIN_JSON", broken)
        _remote(monkeypatch, '{"version": "99.0.0"}')
        assert cli.plugin_version() == "" and "не удалось" in version_note().lower()
    deck = tmp_path / "deck"
    deck.mkdir()
    make_pptx(deck, classic())
    main(["check", str(deck), "--offline"])
    assert ", версия" not in capsys.readouterr().out.splitlines()[0]


def test_plugin_version_is_in_the_report_header(tmp_path, capsys):
    make_pptx(tmp_path, classic())
    main(["check", str(tmp_path)])
    version = json.loads(cli.PLUGIN_JSON.read_text(encoding="utf-8"))["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    assert f", версия {version}" in capsys.readouterr().out.splitlines()[0]


def test_stale_rules_note_is_the_first_line(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "version_note", lambda timeout=3.0: "Вышли новые правила от 01.01.2099: обновите")
    make_pptx(tmp_path, classic())
    main(["check", str(tmp_path)])
    assert capsys.readouterr().out.startswith("Вышли новые правила")


def test_folder_without_pptx_gives_message_not_traceback(tmp_path, capsys):
    assert main(["check", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert "нет презентации" in captured.out + captured.err


def test_not_a_pptx_gives_message(tmp_path, capsys):
    bad = tmp_path / "TT_900_классика.pptx"
    bad.write_bytes(b"not a zip")
    assert main(["check", str(bad)]) == 2
    captured = capsys.readouterr()
    assert "не открывается" in captured.out + captured.err


def test_pairs(tmp_path, capsys):
    make_pptx(tmp_path, classic())
    make_docx(tmp_path, answer_key([7, 7, 7, 9, 4, 7]))
    assert main(["pairs", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1-й раунд «ЖАТТЫҒУ»" in out and "файл: Ответ4х9" in out


def test_fix_then_check_the_copy(tmp_path, capsys):
    src = broken_classic(tmp_path)
    assert main(["fix", str(src), "--only", "labels,timers"]) == 0
    out = capsys.readouterr().out
    assert "түзетілді.pptx" in out and "«6-КЕЗЕҢ» → «2-КЕЗЕҢ»" in out
    assert main(["check", str(tmp_path / (src.stem + " түзетілді.pptx"))]) == 1
    assert "ВАЖНО" not in capsys.readouterr().out


def test_fix_with_unknown_name(tmp_path, capsys):
    assert main(["fix", str(broken_classic(tmp_path)), "--only", "skeleton"]) == 2


def test_ack_moves_finding_out_of_the_report(tmp_path, capsys):
    src = broken_classic(tmp_path)
    assert main(["ack", str(src), "required:аралық ұпайлар:", "--reason", "в этой игре без перерыва"]) == 0
    capsys.readouterr()
    assert main(["check", str(src)]) == 0
    out = capsys.readouterr().out
    assert "КРИТИЧНО" not in out and "Подтверждено редактором: 1" in out


def test_ack_of_unknown_key(tmp_path, capsys):
    assert main(["ack", str(broken_classic(tmp_path)), "нет:такого:", "--reason", "x"]) == 2


def test_unreadable_kind_is_said_in_the_report(tmp_path, capsys):
    from factory import Slide
    make_pptx(tmp_path, [Slide(["I КЕЗЕҢ ЖАТТЫҒУ"]), Slide(["мем без надписи раунда"])], "TT_901_мем_ХХ_010127.pptx")
    main(["check", str(tmp_path)])
    out = capsys.readouterr().out
    assert "вопросы этого типа игры не читаются" in out and "повтор" not in out


def test_fix_repeat_from_the_command_line(tmp_path, capsys):
    from factory import classic, question, where
    slides = classic()
    i = where(slides, 4, 2, 1)
    slides[i] = question(4, 3, 9)
    src = make_pptx(tmp_path, slides)
    assert main(["fix", str(src), "--repeat", f"4:2:{i + 1}"]) == 0
    assert "поставлен вопрос 2" in capsys.readouterr().out
    assert main(["fix", str(src)]) == 2
