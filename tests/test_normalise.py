from hypothesis import given
from hypothesis import strategies as st

from app.engine.normalise import build_view, fold


def test_zero_width_removed_and_offsets_map_back():
    text = "Share O​T‍P now"
    view = build_view(text)
    i = view.text.index("otp")
    s, e = view.span(i, i + 3)
    assert text[s:e] == "O​T‍P"


def test_devanagari_and_fullwidth_digits_become_ascii():
    assert build_view("१२३ ４５").text == "123 45"


def test_whitespace_collapses_and_prefers_newline():
    assert build_view("a  \t b \n\n c").text == "a b\nc"


def test_fold_is_casefold_nfkc():
    assert fold("ＳＢＩ ＯＴＰ") == "sbi otp"


@given(st.text(max_size=300))
def test_index_map_is_monotonic_and_in_bounds(text):
    view = build_view(text)
    assert len(view.text) == len(view.index)
    assert list(view.index) == sorted(view.index)
    assert all(0 <= i < len(text) for i in view.index)
