import unicodedata

import pytest

from teztap_check.finding import Finding
from teztap_check.package import detect_kind, find_files, load

from factory import Slide, classic, make_pptx, music, themed


@pytest.mark.parametrize("name, kind, number", [
    ("TT_259_классика_ӘУ_101226.pptx", "classic", 259),
    ("TT_249_классика_АК_финал.pptx", "final", 249),
    ("TT_223_классикафинал_БТ_200826.pptx", "final", 223),
    ("TT_258_әнменәнші_Тек қайырмалар_ӘО_081226.pptx", "music", 258),
    ("TT_241_қазақәлемі_НЕ_251026 1.pptx", "themed", 241),
    (unicodedata.normalize("NFD", "TT_257_саяхат_ӘҚ_061226.pptx"), "themed", 257),
    ("TT_222_кпоп_А_180826.pptx", "music", 222),
    ("презентация.pptx", None, None),
])
def test_detect_kind(name, kind, number):
    assert detect_kind(name) == (kind, number)


def test_lock_file_is_not_a_package(tmp_path):
    real = make_pptx(tmp_path, classic())
    (tmp_path / ("~$" + real.name)).write_bytes(b"x")
    assert find_files(tmp_path)[0] == real


def test_no_docx_is_a_warning_not_an_error(tmp_path):
    pptx, docx, warnings = find_files(make_pptx(tmp_path, classic()).parent)
    assert docx is None and any("файл ответов" in w for w in warnings)


def test_two_docx_is_a_warning(tmp_path):
    make_pptx(tmp_path, classic())
    (tmp_path / "жауаптар 1.docx").write_bytes(b"x")
    (tmp_path / "жауаптар 2.docx").write_bytes(b"x")
    _, docx, warnings = find_files(tmp_path)
    assert docx is None and any("несколько" in w for w in warnings)


def test_one_docx_is_taken(tmp_path):
    make_pptx(tmp_path, classic())
    name = unicodedata.normalize("NFD", "TT_900_Жауаптар.docx")
    (tmp_path / name).write_bytes(b"x")
    assert find_files(tmp_path)[1] is not None


def test_single_docx_with_any_name_is_the_answer_key(tmp_path):
    make_pptx(tmp_path, classic())
    (tmp_path / "TT_900_классика_ХХ_010127.docx").write_bytes(b"x")
    assert find_files(tmp_path)[1] is not None


def test_named_answer_key_wins_over_other_docx(tmp_path):
    make_pptx(tmp_path, classic())
    (tmp_path / "сценарий.docx").write_bytes(b"x")
    (tmp_path / "zhauap_900.docx").write_bytes(b"x")
    assert find_files(tmp_path)[1].name == "zhauap_900.docx"


def test_several_pptx_takes_newest_and_warns(tmp_path):
    import os
    old = make_pptx(tmp_path, classic(), "TT_899_классика_ХХ_010127.pptx")
    new = make_pptx(tmp_path, classic())
    os.utime(old, (1, 1))
    pptx, _, warnings = find_files(tmp_path)
    assert pptx == new and any("TT_899" in w for w in warnings)


def test_folder_without_pptx(tmp_path):
    with pytest.raises(FileNotFoundError):
        find_files(tmp_path)


def test_unreadable_kind(tmp_path):
    pkg = load(make_pptx(tmp_path, [Slide(["I КЕЗЕҢ ЖАТТЫҒУ"]), Slide(["мем без надписи раунда"])]))
    assert pkg.readable is False


def test_load_classic(tmp_path):
    pkg = load(make_pptx(tmp_path, classic()))
    assert (pkg.kind, pkg.number, pkg.readable, len(pkg.rounds)) == ("classic", 900, True, 6)


def test_music_without_name_marker_is_found_by_matrix_round(tmp_path):
    """TT_261 «найнтиуан»: в имени нет «әнменәнші», а раунд «МАТРИЦА» бывает только в музыкальной игре."""
    pkg = load(make_pptx(tmp_path, music(), "TT_901_найнтиуан_РҚ_151226.pptx"))
    assert pkg.kind == "music"


def test_themed_without_matrix_round_stays_themed(tmp_path):
    pkg = load(make_pptx(tmp_path, themed(), "TT_902_саяхат_ӘҚ_061226.pptx"))
    assert pkg.kind == "themed"


def test_kind_given_by_hand_wins(tmp_path):
    pkg = load(make_pptx(tmp_path, music(), "TT_901_найнтиуан_РҚ_151226.pptx"), kind="themed")
    assert pkg.kind == "themed"


def test_finding_key():
    f = Finding("required", "critical", "нет слайда", (3, 4), "аралық ұпайлар")
    assert f.key == "required:аралық ұпайлар:3-4"


def test_previous_music_package_is_found_without_name_marker(tmp_path):
    """Сравнение с прошлым пакетом: музыкальный TT_261 «найнтиуан» — прошлый для музыкальной игры, не для тематики."""
    from teztap_check.checks.template_diff import previous_package
    old = tmp_path / "old"
    old.mkdir()
    make_pptx(old, music(), "TT_801_найнтиуан_РҚ_151226.pptx")
    make_pptx(old, themed(), "TT_800_саяхат_ӘҚ_061226.pptx")
    with load(make_pptx(tmp_path, music(), "TT_901_әнменәнші_ХХ_010127.pptx")) as pkg:
        assert previous_package(pkg, old).name.startswith("TT_801")
    with load(make_pptx(tmp_path, themed(), "TT_902_саяхат_ӘҚ_061226.pptx")) as pkg:
        assert previous_package(pkg, old).name.startswith("TT_800")
