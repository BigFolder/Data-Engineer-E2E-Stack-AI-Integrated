from decimal import Decimal

import pytest

from flows.tools.evaluate_chatbot import CASES, is_right


@pytest.mark.parametrize(
    ("answer", "expected", "right"),
    [
        ("Product 1030, in 30.4% of reviews.", [1030, Decimal("30.43")], True),
        ("Product 1030, in 30.6% of reviews.", [1030, Decimal("30.43")], False),
        ("Product 1030.", [1030, Decimal("30.43")], False),
        ("There are 1,187 reviews.", [1187], True),
        ("There are 1,187 reviews.", [187], False),
        ("Nine of the 821 reviews.", [9], True),
        ("None of the 821 reviews.", [1], False),
        ("Mostly fit: 52.9%.", ["fit", 52.94], True),
        ("Mostly outfits: 52.9%.", ["fit", 52.94], False),
    ],
)
def test_every_expected_value_must_be_in_the_answer(answer, expected, right):
    assert is_right(answer, expected) is right


def test_every_case_can_be_scored():
    assert all(bool(case.sql) != bool(case.any_of) for case in CASES)
