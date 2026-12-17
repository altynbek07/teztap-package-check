"""Пакет франшизы: какие файлы в папке, какой тип игры, раунды."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .deck import Deck
from .reading import round_intros, rounds

ANSWER_WORDS = ("жауап", "zhauap")      # так франшиза называет файл ответов
MUSIC_WORDS = ("әнменәнші", "кпоп", "kpop")   # музыкальные игры в имени файла
MUSIC_ROUND = "МАТРИЦА"   # раунд, который бывает только в музыкальной игре (TT_165, TT_202…TT_261)
KIND_NAMES = {"classic": "классика", "themed": "тематика", "music": "музыкальный", "final": "финал"}


@dataclass
class Package:
    path: Path
    deck: Deck
    kind: "str | None"
    number: "int | None"
    order: list
    rounds: list
    notes: list                      # (слайд, текст): заставка чужого раунда
    answers_docx: "Path | None"
    readable: bool                   # False: раунды есть, вопросов ноль («мем»)

    def xml(self, n: int) -> str:
        """XML слайда по номеру (с 1)."""
        return self.deck.text(self.order[n - 1])

    def close(self) -> None:
        self.deck.close()

    def __enter__(self) -> "Package":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def detect_kind(name: str) -> "tuple[str | None, int | None]":
    """Тип и номер из имени файла: «TT_259_классика_ӘУ_101226.pptx» → ("classic", 259)."""
    flat = re.sub(r"\s+", "", nfc(name).lower())
    m = re.search(r"tt_(\d+)_", flat)
    if not m:
        return None, None
    number = int(m.group(1))
    if "финал" in flat:
        return "final", number
    if "классика" in flat:
        return "classic", number
    if any(word in flat for word in MUSIC_WORDS):
        return "music", number
    return "themed", number


def kind_of(pptx: Path, deck: "Deck | None" = None, look_inside: bool = True) -> "tuple[str | None, int | None]":
    """Тип и номер пакета: по имени файла, без «TT_» — по имени папки. «Тематика» — тип по умолчанию: колода с раундом
    «МАТРИЦА» — музыкальная (TT_261 «найнтиуан» без «әнменәнші»). deck — уже открытая колода; нет — откроем сами;
    look_inside=False — только по имени (тематику от музыкальной отличать не нужно)."""
    kind, number = detect_kind(pptx.name)
    if kind is None:
        kind, number = detect_kind(pptx.parent.name + "_")
    if kind != "themed" or not look_inside:
        return kind, number
    own = deck or Deck(pptx)
    try:
        if any(name.startswith(MUSIC_ROUND) for _, _, name in round_intros(own)):
            kind = "music"
    except Exception:                       # noqa: BLE001 — битая чужая колода остаётся при типе по имени
        pass
    finally:
        if deck is None:
            own.close()
    return kind, number


def _visible(folder: Path, ext: str) -> list:
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.suffix.lower() == ext and not p.name.startswith(("~$", ".")))


def find_files(target: Path) -> "tuple[Path, Path | None, list[str]]":
    """Презентация, файл ответов и предупреждения. target — pptx или папка пакета."""
    target, warnings = Path(target).expanduser(), []
    if target.is_file():
        pptx, folder = target, target.parent
    elif target.is_dir():
        folder = target
        found = _visible(folder, ".pptx")
        if not found:
            raise FileNotFoundError(f"В папке «{folder}» нет презентации .pptx")
        pptx = max(found, key=lambda p: p.stat().st_mtime)
        if len(found) > 1:
            others = ", ".join(p.name for p in found if p != pptx)
            warnings.append(f"в папке несколько презентаций — проверяю самую свежую «{pptx.name}»; ещё есть: {others}")
    else:
        raise FileNotFoundError(f"Нет такого файла или папки: «{target}»")
    keys = _visible(folder, ".docx")
    if len(keys) > 1:                            # несколько docx — берём тот, что назван файлом ответов
        named = [p for p in keys if any(w in nfc(p.name).lower() for w in ANSWER_WORDS)]
        keys = named or keys
    if len(keys) == 1:
        return pptx, keys[0], warnings
    if keys:
        warnings.append("файл ответов: в папке несколько .docx (" + ", ".join(p.name for p in keys)
                        + ") — сверка с файлом ответов не делалась, укажите нужный")
    else:
        warnings.append("файл ответов (.docx) в папке не найден — сверка с файлом ответов не делалась")
    return pptx, None, warnings


def load(pptx: Path, docx: "Path | None" = None, kind: "str | None" = None) -> Package:
    pptx = Path(pptx)
    deck = Deck(pptx)
    found_kind, number = kind_of(pptx, deck)
    notes: list = []
    found = rounds(deck, notes)
    return Package(path=pptx, deck=deck, kind=kind or found_kind, number=number, order=deck.slide_order(),
                   rounds=found, notes=notes, answers_docx=Path(docx) if docx else None,
                   readable=any(r.questions for r in found))
