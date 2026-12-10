from teztap_check.checks import run_all
from teztap_check.checks.template_diff import previous_package, run
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import Slide, classic, find, make_pptx, themed

OLD, NEW = "TT_899_классика_ХХ_251226.pptx", "TT_900_классика_ХХ_010127.pptx"


def diff(tmp_path, slides, previous=True):
    packs = tmp_path / "packs"
    packs.mkdir(exist_ok=True)
    with load(make_pptx(tmp_path, slides, NEW)) as pkg:
        return run(pkg, load_rules("classic"), previous_package(pkg, packs) if previous else None)


def test_missing_service_slide_is_reported_with_its_source(tmp_path):
    (tmp_path / "packs").mkdir()
    make_pptx(tmp_path / "packs", classic(), OLD)
    slides = classic()
    i = find(slides, "Сұрақты тыңдаңыз")
    del slides[i]
    found = diff(tmp_path, slides)
    assert len(found) == 1 and found[0].severity == "minor" and "пропал слайд" in found[0].text
    assert f"взять из TT_899, слайд {i + 1}" in found[0].text


def test_new_and_rewritten_slides(tmp_path):
    (tmp_path / "packs").mkdir()
    make_pptx(tmp_path / "packs", classic(), OLD)
    slides = classic()
    slides.insert(5, Slide(["БІЗДЕ ЖАҢАЛЫҚ бүгін ерекше кеш"]))
    slides[find(slides, "ТАПСЫРЫС БЕРУДІ")].texts = ["ТАПСЫРЫС БЕРУДІ ҰМЫТПАҢЫЗДАР достар"]
    texts = [f.text for f in diff(tmp_path, slides)]
    assert len(texts) == 2 and any("новый слайд 6" in t for t in texts) and any("переписан" in t for t in texts)


def test_same_template_gives_nothing(tmp_path):
    (tmp_path / "packs").mkdir()
    make_pptx(tmp_path / "packs", classic(), OLD)
    assert diff(tmp_path, classic()) == []


def test_without_folder_nothing(tmp_path):
    assert diff(tmp_path, classic(), previous=False) == []


def test_only_another_kind_in_folder(tmp_path):
    (tmp_path / "packs").mkdir()
    make_pptx(tmp_path / "packs", themed(), "TT_898_саяхат_ХХ_201226.pptx")
    assert diff(tmp_path, classic()) == []


def test_previous_is_the_latest_older_one_also_inside_subfolders(tmp_path):
    packs = tmp_path / "packs"
    for number in (880, 899, 905):
        sub = packs / f"TT_{number}_классика_ХХ"
        sub.mkdir(parents=True)
        make_pptx(sub, [Slide(["x"])], f"TT_{number}_классика_ХХ_010127.pptx")
    (packs / "TT_899_классика_ХХ" / "~$TT_899_классика_ХХ_010127.pptx").write_bytes(b"x")
    with load(make_pptx(tmp_path, classic(), NEW)) as pkg:
        assert previous_package(pkg, packs).name == "TT_899_классика_ХХ_010127.pptx"


def test_run_all_takes_previous_folder(tmp_path):
    (tmp_path / "packs").mkdir()
    make_pptx(tmp_path / "packs", classic(), OLD)
    slides = classic()
    del slides[find(slides, "Сұрақты тыңдаңыз")]
    with load(make_pptx(tmp_path, slides, NEW)) as pkg:
        found = run_all(pkg, load_rules("classic"), tmp_path / "packs")
    assert sorted(f.check for f in found) == ["required", "template_diff"]
