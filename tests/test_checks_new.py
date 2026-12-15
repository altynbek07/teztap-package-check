import pytest

from teztap_check.checks import run_all
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import (LEAGUES, PLACES, Slide, answer, chance, classic, find, full, make_pptx, music, old, question, themed,
                     where)

NAMES = {"classic": "TT_900_классика_ХХ_010127.pptx", "themed": "TT_900_саяхат_ХХ_010127.pptx",
         "music": "TT_900_әнменәнші_ХХ_010127.pptx", "final": "TT_900_классика_ХХ_финал.pptx"}
MAKE = {"classic": classic, "themed": themed, "music": music}


def check(tmp_path, slides, kind="classic", name=None):
    with load(make_pptx(tmp_path, slides, name or NAMES[kind])) as pkg:
        assert pkg.kind == kind
        return run_all(pkg, load_rules(pkg.kind))


def one(found, name):
    assert [f.check for f in found] == [name], [(f.check, f.text) for f in found]
    return found[0]


@pytest.mark.parametrize("kind", ["classic", "themed", "music"])
def test_clean_packages_of_every_kind_have_no_findings(tmp_path, kind):
    assert check(tmp_path, MAKE[kind](), kind) == []


# ---------- каркас ----------

def test_two_slides_one_question_is_not_an_extra_question(tmp_path):
    slides = classic()
    i = where(slides, 6, 5)
    slides.insert(i, question(6, 5, 7))                       # «посмотрите отрывок», затем сам вопрос
    slides[i].texts[1] = "Посмотрите отрывок"
    assert [f for f in check(tmp_path, slides) if f.check == "skeleton"] == []


def test_two_answer_slides_for_one_question_is_fine(tmp_path):
    slides = classic()
    i = where(slides, 4, 3, 2)
    slides.insert(i + 1, answer(4, 3, 9))
    assert [f for f in check(tmp_path, slides) if f.check == "skeleton"] == []


def test_missing_question_is_critical_in_classic(tmp_path):
    slides = classic()
    for which in (2, 1, 0):
        del slides[where(slides, 2, 7, which)]
    f = one(check(tmp_path, slides), "skeleton")
    assert f.severity == "critical" and "вопросов 6, должно быть 7" in f.text


def test_themed_with_classic_skeleton_is_important_not_critical(tmp_path):
    slides = classic()
    del slides[-6:-1]                                          # концовку классики заменить местами
    slides[-1:-1] = [full(p) for p in PLACES]
    found = [f for f in check(tmp_path, slides, "themed") if f.check == "skeleton"]
    assert found and {f.severity for f in found} == {"important"} and "7 / 7 / 7 / 7 / 14 / 7" in found[0].text


def test_answer_slide_without_round_label(tmp_path):
    slides = classic()
    i = where(slides, 2, 1, 2)
    del slides[i].texts[0]
    found = check(tmp_path, slides)
    assert [f.check for f in found] == ["skeleton"] and "слайдов ответов 6" in found[0].text


def shazam(slides):
    """VI раунд музыкального пакета → Shazam: 5 исполнителей по 3 попытки, после каждой тройки — ответ."""
    a, b = where(slides, 6, 1) - 2, where(slides, 7, 1) - 3
    body = [Slide(["VI КЕЗЕҢ SHAZAM", "сұрақ", "15"]), Slide(["VI КЕЗЕҢ SHAZAM", "Бір әншінің үш әні қойылады"])]
    for song in range(1, 6):
        body += [chance(6, song, n) for n in (1, 2, 3)] + [Slide(["ДҰРЫС ЖАУАБЫ"]), chance(6, song, 3)]
    slides[a:b] = body
    return slides


def test_shazam_round_has_its_own_layout(tmp_path):
    assert [f for f in check(tmp_path, shazam(music()), "music") if f.check == "skeleton"] == []


def test_shazam_round_with_a_missing_chance(tmp_path):
    slides = shazam(music())
    del slides[next(i for i, s in enumerate(slides) if "2.2-СҰРАҚ" in s.texts)]
    f = one([f for f in check(tmp_path, slides, "music") if f.check == "skeleton"], "skeleton")
    assert "вопросов 14, а заставка раунда обещает 15" in f.text


def test_wrong_number_of_rounds(tmp_path):
    slides = classic()
    del slides[where(slides, 6, 1) - 3:find(slides, "INSTA STORIES БАЙҚАУ ЖЕҢІМПАЗЫ") - 2]
    assert "Раундов 5, должно быть 6" in [f for f in check(tmp_path, slides) if f.check == "skeleton"][0].text


# ---------- обязательные слайды ----------

@pytest.mark.parametrize("kind", ["classic", "themed", "music", "final"])
def test_missing_aralyq_upailar_is_critical_in_every_kind(tmp_path, kind):
    slides = MAKE.get(kind, classic)()
    del slides[find(slides, "АРАЛЫҚ ҰПАЙЛАР")]
    found = [f for f in check(tmp_path, slides, kind) if f.check == "required" and f.detail == "аралық ұпайлар"]
    assert len(found) == 1 and found[0].severity == "critical"


def test_missing_captain_slide_says_where_it_belongs(tmp_path):
    slides = classic()
    i = find(slides, "Үздік капитан")
    del slides[i]
    f = one(check(tmp_path, slides), "required")
    assert f.detail == "үздік капитан" and f"перед слайдом {i + 1}" in f.text


def test_empty_slide_in_ending_is_named_as_stories_winner(tmp_path):
    slides = classic()
    i = find(slides, "INSTA STORIES БАЙҚАУ ЖЕҢІМПАЗЫ")
    slides[i] = Slide()
    f = one(check(tmp_path, slides), "required")
    assert f.slides == (i + 1,) and "пустой" in f.text and f.severity == "critical"


def test_marker_is_found_whatever_the_case_and_spacing(tmp_path):
    slides = classic()
    slides[find(slides, "АРАЛЫҚ ҰПАЙЛАР")].texts = ["Аралық   ұпайлар"]
    assert check(tmp_path, slides) == []


# ---------- концовка ----------

def test_themed_with_leagues_is_foreign_ending(tmp_path):
    slides = themed()
    i = find(slides, "3-oryn")
    slides[i:i + 3] = [full(x) for x in LEAGUES]
    found = check(tmp_path, slides, "themed")
    ending = [f for f in found if f.check == "ending"]
    assert len(ending) == 1 and "не своего типа" in ending[0].text and ending[0].slides == (i + 1, i + 2, i + 3, i + 4)
    assert {f.check for f in found} == {"ending", "required"}          # мест 3-2-1 при этом нет


def test_league_word_in_a_question_is_not_an_ending(tmp_path):
    slides = themed()
    for i in [where(slides, 2, 2, which) for which in (0, 1, 2)]:
        slides[i].texts[1] += " liga"
    assert check(tmp_path, slides, "themed") == []


def test_old_template_ending(tmp_path):
    slides = classic()
    i = find(slides, "ashyq liga")
    slides[i:i + 3] = [old(x) for x in LEAGUES[1:]]            # слайды лиг: 7 фигур, 1 видео, 0 звуков, 2 клика
    found = check(tmp_path, slides)
    assert [f.check for f in found] == ["ending"] and "старого шаблона" in found[0].text
    assert found[0].slides == (i + 1, i + 2, i + 3) and found[0].severity == "critical"


# ---------- повтор против слайда правил ----------

def rules_slide(slides, r):
    return where(slides, r, 1) - 1


def test_repeat_promised_but_absent_is_critical(tmp_path):
    slides = classic()
    slides[rules_slide(slides, 6)].texts[1] = "Бұл кезең сұрақтары қайталанады"
    f = one(check(tmp_path, slides), "repeat_promise")
    assert f.severity == "critical" and f.slides == (rules_slide(slides, 6) + 1,)


def test_repeat_present_but_slide_says_no(tmp_path):
    slides = classic()
    slides[rules_slide(slides, 2)].texts[1] = "СҰРАҚТАР ҚАЙТАЛАНБАЙДЫ"
    assert one(check(tmp_path, slides), "repeat_promise").severity == "critical"


def test_no_repeat_and_slide_says_so_is_fine(tmp_path):
    slides = themed()                                           # III раунд без повтора, слайд правил так и говорит
    a, b = where(slides, 3, 7), where(slides, 3, 1, 2) - 2       # повтор убран, таймер перед ответами остался
    del slides[a + 1:b]
    slides[rules_slide(slides, 3)].texts[1] = "СҰРАҚТАР ҚАЙТАЛАНБАЙДЫ"
    assert check(tmp_path, slides, "themed") == []


def test_repeat_in_plus_announced_is_fine(tmp_path):
    slides = classic()                                          # повтор в «Плюсе», и слайд правил его обещает
    i = where(slides, 6, 7) + 1
    slides[i:i] = [Slide(["СҰРАҚТАРДЫ ҚАЙТАЛАУ"])] + [question(6, q, 7) for q in range(1, 8)]
    slides[rules_slide(slides, 6)].texts[1] = "Бұл кезең сұрақтары қайталанады"
    assert check(tmp_path, slides) == []


def test_silent_rules_slide_falls_back_to_the_scheme_as_minor(tmp_path):
    slides = classic()
    i = where(slides, 6, 7) + 1
    slides[i:i] = [Slide(["СҰРАҚТАРДЫ ҚАЙТАЛАУ"])] + [question(6, q, 7) for q in range(1, 8)]
    slides[rules_slide(slides, 6)].texts[1] = "Бұл кезеңде бәс тігуге болады"
    assert one(check(tmp_path, slides), "repeat_promise").severity == "minor"


# ---------- алфавиты, титульник, промо ----------

def test_latin_letter_in_kazakh_title(tmp_path):
    slides = music()
    i = where(slides, 3, 1) - 2
    slides[i].texts[0] = "III КЕЗЕҢ CАУНДТРЕК"                  # первая буква — латинская C
    f = one(check(tmp_path, slides, "music"), "scripts")
    assert f.severity == "important" and "CАУНДТРЕК" in f.text and i + 1 in f.slides


def test_cyrillic_letter_in_roman_numeral(tmp_path):
    slides = music()
    for i in (where(slides, 7, 1) - 2, where(slides, 7, 1) - 1):
        slides[i].texts[0] = "VIІ КЕЗЕҢ ПЛЮС"                   # третья буква — казахская І
    f = one(check(tmp_path, slides, "music"), "scripts")
    assert "кириллическая" in f.text and len(f.slides) == 2


def test_brand_with_kazakh_ending_is_not_mixed(tmp_path):
    slides = classic()
    slides[find(slides, "Серіктестеріміз")].texts.append("TEZTAPкерлер Wi-Fi 3D")
    assert check(tmp_path, slides) == []


def test_title_number_differs_from_file_name(tmp_path):
    slides = classic()
    slides[1].texts = ["№211", "01.01.2027"]
    f = one(check(tmp_path, slides), "title")
    assert f.severity == "important" and "№211" in f.text and f.slides == (2,)


def test_title_on_the_fifth_slide_is_still_checked(tmp_path):
    slides = classic()
    slides[1:1] = [Slide(["Внимание!"]), Slide(videos=1), Slide(["БІЗДЕ ЖАҢАЛЫҚ!"])]
    slides[4].texts = ["№223", "20.08.2026"]
    found = check(tmp_path, slides)
    assert [(f.check, f.detail, f.slides) for f in found] == [("title", "номер", (5,)), ("title", "дата", (5,))]


def test_title_date_differs_from_file_name(tmp_path):
    slides = classic()
    slides[1].texts = ["№900", "20.08.2026"]
    assert "20.08.2026" in one(check(tmp_path, slides), "title").text


def test_file_name_without_date_checks_only_the_number(tmp_path):
    slides = classic()
    slides[1].texts = ["№900", "20.08.2026"]
    assert "title" not in [f.check for f in check(tmp_path, slides, "final")]


def test_no_promo_is_minor(tmp_path):
    slides = [s for s in classic() if s.videos != ["teztap-online-promo-16x9"]]
    f = one(check(tmp_path, slides), "promo")
    assert f.severity == "minor" and "Нет промо-ролика" in f.text


def test_one_promo_of_two(tmp_path):
    slides = classic()
    del slides[next(i for i, s in enumerate(slides) if s.videos == ["teztap-online-promo-16x9"])]
    assert "только на слайде" in one(check(tmp_path, slides), "promo").text


# ---------- устойчивость ----------

def test_crash_of_one_check_does_not_lose_the_rest(tmp_path, monkeypatch):
    from teztap_check.checks import promo
    monkeypatch.setattr(promo, "run", lambda pkg, rules: 1 / 0)
    slides = classic()
    del slides[find(slides, "АРАЛЫҚ ҰПАЙЛАР")]
    found = check(tmp_path, slides)
    assert [f.check for f in found] == ["required", "promo"]
    assert found[1].severity == "important" and "не выполнилась" in found[1].text


# ---------- музыкальная игра: число вопросов раунда — с его заставки ----------

def music_round_of(slides, r, count):
    """Переделать раунд r музыкального пакета на count вопросов, заставка говорит то же."""
    from factory import MUSIC_NAMES, round_slides
    a = where(slides, r, 1) - 3
    b = where(slides, r + 1, 1) - 3
    slides[a:b] = round_slides(r, MUSIC_NAMES[r - 1], count, False)
    return slides


def test_music_round_follows_the_count_on_its_intro_slide(tmp_path):
    assert check(tmp_path, music_round_of(music(), 3, 15), "music") == []


def test_music_round_shorter_than_its_intro_promises(tmp_path):
    slides = music_round_of(music(), 3, 15)
    for which in (1, 0):
        del slides[where(slides, 3, 15, which)]
    f = one(check(tmp_path, slides, "music"), "skeleton")
    assert f.severity == "critical" and "вопросов 14" in f.text and "заставка раунда обещает 15" in f.text


def test_classic_intro_promising_another_count_is_reported(tmp_path):
    slides = classic()
    slides[where(slides, 2, 1) - 2].texts[2] = "8"
    f = one(check(tmp_path, slides), "skeleton")
    assert "заставка раунда обещает 8" in f.text and "вопросов 7" in f.text


def test_promo_is_not_required_before_teztap_online_launch(tmp_path):
    """Промо TEZTAP Online появилось 19.11.2026: в пакетах на более раннюю дату его и не должно быть."""
    slides = [s for s in classic() if "teztap-online-promo-16x9" not in s.video_names()]
    early = make_pptx(tmp_path, slides, "TT_234_классика_ХХ_081026.pptx")
    with load(early) as pkg:
        assert [f.check for f in run_all(pkg, load_rules("classic")) if f.check == "promo"] == []
    late = make_pptx(tmp_path, slides, "TT_259_классика_ХХ_101226.pptx")
    with load(late) as pkg:
        assert [f.check for f in run_all(pkg, load_rules("classic")) if f.check == "promo"] == ["promo"]


# ---------- таймер сдачи бланков (TT_261, 15.12.2026: «в 6 туре не было слайда таймера для сдачи бланка») ----------


@pytest.mark.parametrize("kind", ["classic", "music"])
def test_missing_submit_timer_is_critical(tmp_path, kind):
    slides = MAKE[kind]()
    heading = where(slides, 6, 1, 1) - 1                       # «ДҰРЫС ЖАУАПТАР» VI раунда
    assert slides[heading].texts == ["ДҰРЫС ЖАУАПТАР"]
    del slides[heading - 1]                                    # таймер перед ним
    f = one(check(tmp_path, slides, kind), "submit_timer")
    donor = where(slides, 5, 1, 1 if kind == "music" else 2) - 1   # таймер V раунда
    assert f.severity == "critical" and f.slides == (heading,) and f.detail == "6"
    assert f"слайд {heading}" in f.text and f"слайд {donor}" in f.text, f.text


def test_missing_submit_timer_in_first_round_names_the_next_timer(tmp_path):
    slides = classic()
    heading = where(slides, 1, 1, 2) - 1
    del slides[heading - 1]
    f = one(check(tmp_path, slides), "submit_timer")
    assert f"слайд {where(slides, 2, 1, 2) - 1}" in f.text, f.text
