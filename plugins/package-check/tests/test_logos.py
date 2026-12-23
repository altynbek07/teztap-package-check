"""Логотип TEZTAP на слайде виден дважды: копия логотипа макета поставлена на сам слайд в другое место (TT_261,
слайды 133–135 — второй логотип справа вверху)."""

from teztap_check.checks import logos
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import Slide, make_pptx

# слайд 12 192 000 × 6 858 000 EMU; логотип — маленький, у верхнего края
LOGO = ("logo", 5_710_000, 100_000, 770_000, 770_000)          # по центру, в вырезе карточки
RIGHT = ("logo", 8_760_000, 140_000, 770_000, 770_000)         # лишний: справа вверху
PHOTO = ("photo", 0, 0, 6_100_000, 6_858_000)                  # фото на левую половину — закрывает логотип макета


def found(tmp_path, slides):
    with load(make_pptx(tmp_path, slides, layout=[LOGO])) as pkg:
        return logos.run(pkg, load_rules("music"))


def test_second_logo_on_the_slide_is_reported(tmp_path):
    slides = [Slide(["вопрос"]), Slide(["вопрос"], pictures=[RIGHT]), Slide(["вопрос"])]
    out = found(tmp_path, slides)
    assert [f.slides for f in out] == [(2,)] and "логотип" in out[0].text.lower()


def test_slides_in_a_row_are_one_finding(tmp_path):
    slides = [Slide(["вопрос"])] + [Slide(["вопрос"], pictures=[RIGHT]) for _ in range(3)]
    out = found(tmp_path, slides)
    assert [f.slides for f in out] == [(2, 3, 4)] and "2–4" in out[0].text


def test_copy_on_the_same_place_is_not_a_second_logo(tmp_path):
    """TT_261, слайды 50–59: копия логотипа лежит ровно на логотипе макета — видно один."""
    assert found(tmp_path, [Slide(["вопрос"], pictures=[LOGO, LOGO])]) == []


def test_logo_of_layout_hidden_under_a_photo(tmp_path):
    """TT_261, слайды 76–81: фото закрывает логотип макета, логотип поставлен над карточкой справа — он один."""
    assert found(tmp_path, [Slide(["вопрос"], pictures=[PHOTO, RIGHT])]) == []


def test_big_picture_of_layout_is_not_a_logo(tmp_path):
    """Фон макета на весь слайд и тот же фон на слайде — не логотип."""
    back = ("back", 0, 0, 12_192_000, 6_858_000)
    with load(make_pptx(tmp_path, [Slide(["вопрос"], pictures=[back])], layout=[back])) as pkg:
        assert logos.run(pkg, load_rules("music")) == []


def test_two_different_small_pictures_of_layout_alone_are_not_reported(tmp_path):
    """В макете две разные маленькие картинки вверху, на слайде своих копий нет — это оформление макета."""
    icon = ("icon", 10_000_000, 100_000, 500_000, 500_000)
    with load(make_pptx(tmp_path, [Slide(["вопрос"])], layout=[LOGO, icon])) as pkg:
        assert logos.run(pkg, load_rules("music")) == []


def test_copy_outside_the_slide_is_not_seen(tmp_path):
    outside = ("logo", -2_000_000, 100_000, 770_000, 770_000)
    assert found(tmp_path, [Slide(["вопрос"], pictures=[outside])]) == []


def test_copy_under_a_later_picture_is_not_seen(tmp_path):
    """Копия логотипа закрыта картинкой, что лежит выше неё, — её не видно."""
    cover = ("photo", 8_000_000, 0, 2_000_000, 2_000_000)
    assert found(tmp_path, [Slide(["вопрос"], pictures=[RIGHT, cover])]) == []


def test_slide_size_attributes_in_any_order(tmp_path):
    import zipfile
    path = make_pptx(tmp_path, [Slide(["вопрос"], pictures=[RIGHT])], layout=[LOGO])
    fixed = tmp_path / "TT_903_әнменәнші_ХХ_010127.pptx"
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(fixed, "w") as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == "ppt/presentation.xml":
                data = data.replace(b'<p:sldSz cx="12192000" cy="6858000"/>', b'<p:sldSz cy="6858000" cx="12192000"/>')
            dst.writestr(item, data)
    with load(fixed) as pkg:
        assert [f.slides for f in logos.run(pkg, load_rules("music"))] == [(1,)]
