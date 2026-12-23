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


def test_partner_slides_change_every_game_and_are_not_reported(tmp_path):
    (tmp_path / "packs").mkdir()
    old = classic()
    i = find(old, "Серіктестеріміз")
    old[i + 1:i + 1] = [Slide(["Бэсамэ мучо"]), Slide(["Нүкте"])]
    make_pptx(tmp_path / "packs", old, OLD)
    slides = classic()
    slides.insert(find(slides, "Серіктестеріміз") + 1, Slide(["Mill on Air"]))
    assert diff(tmp_path, slides) == []


def test_missing_required_slide_names_the_freshest_package_that_has_it(tmp_path):
    """Прошлый пакет тоже без «Аралық ұпайлар» — донор ищется среди остальных пакетов типа, от свежих к старым."""
    packs = tmp_path / "packs"
    packs.mkdir()
    without = classic()
    del without[find(without, "АРАЛЫҚ ҰПАЙЛАР")]
    make_pptx(packs, without, OLD)
    make_pptx(packs, classic(), "TT_905_классика_ХХ_150127.pptx")
    with load(make_pptx(tmp_path, without, NEW)) as pkg:
        found = [f for f in run_all(pkg, load_rules("classic"), packs) if f.check == "required"]
    at = find(classic(), "АРАЛЫҚ ҰПАЙЛАР") + 1
    assert len(found) == 1 and f"взять из TT_905, слайд {at}" in found[0].text


def test_new_video_slide_is_not_reported(tmp_path):
    """Ролик города или партнёра бывает не в каждом пакете: новый слайд из одного видео — не изменение шаблона."""
    (tmp_path / "packs").mkdir()
    make_pptx(tmp_path / "packs", classic(), OLD)
    slides = classic()
    slides.insert(find(slides, "ТАПСЫРЫС БЕРУДІ") + 1, Slide(videos=["teztap almaty"], video_data=b"city video"))
    assert diff(tmp_path, slides) == []
