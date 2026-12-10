from teztap_check.deck import Deck
from teztap_check.reading import rounds, slide_stats

from factory import Slide, classic, make_pptx


def test_rounds_of_synthetic_classic(tmp_path):
    with Deck(make_pptx(tmp_path, classic())) as deck:
        got = [(r.number, len(r.questions), len(r.repeats), len(r.answers)) for r in rounds(deck)]
    assert got == [(1, 7, 7, 7), (2, 7, 7, 7), (3, 7, 7, 7), (4, 9, 9, 9), (5, 4, 4, 4), (6, 7, 0, 7)]


def test_slide_stats_counts_media_and_clicks(tmp_path):
    path = make_pptx(tmp_path, [Slide(["super liga"], videos=4, audios=2, clicks=3, extra_shapes=8)])
    with Deck(path) as deck:
        s = slide_stats(deck, deck.slide_order()[0])
    assert (s.shapes, s.videos, s.audios, s.clicks) == (9, 4, 2, 3)
