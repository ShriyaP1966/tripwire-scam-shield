import time

import pytest

from tests.conftest import run

ADVERSARIAL = [
    "a" * 8000,
    " " * 3999 + "x",
    "share " * 1300,
    "otp " * 2000,
    "http://" + "a." * 3900,
    "1" * 8000,
    "न " * 3900,
    "xn--" * 1990,
    "a@" * 3990,
    "rs " * 2600,
    ("Your account will be blocked " * 300)[:8000],
    "-" * 8000,
    "." * 8000,
    "https://" + "a-" * 3990,
    "​" * 8000,
]


@pytest.mark.parametrize("text", ADVERSARIAL, ids=range(len(ADVERSARIAL)))
def test_adversarial_input_finishes_fast(text):
    start = time.perf_counter()
    run(text)
    assert time.perf_counter() - start < 1.5
