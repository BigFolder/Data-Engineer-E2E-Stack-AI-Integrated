from decimal import Decimal

import pytest

from flows.classes.sql_chatbot import Answer, QueryRun
from flows.tools.evaluate_chatbot import (
    CASES,
    is_right,
    names_a_found_review,
    quotes_are_real,
)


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


def test_search_answers_must_name_a_review_that_was_found():
    queries = [QueryRun("select 1", [{"REVIEW_ID": 1234}], search="itchy")]
    assert names_a_found_review(Answer("Itchy, says review 1234.", queries, 0))
    assert not names_a_found_review(Answer("Itchy, says review 99.", queries, 0))
    assert not names_a_found_review(Answer("Review 1234.", [QueryRun("select 1")], 0))


@pytest.mark.parametrize(
    ("text", "real"),
    [
        ('Review 7 says "the wool is too itchy, and rough."', True),
        ('Review 7 says "the wool is too itchy... need a layer underneath".', True),
        ('Review 7 says "I love how soft this is".', False),
        ("Review 7 finds it itchy.", True),
    ],
)
def test_quotes_must_be_in_the_reviews(text, real):
    review = "The wool is too itchy and rough. will need a layer underneath"
    queries = [QueryRun("select 1", [{"REVIEW_TEXT": review}], search="itchy")]
    assert quotes_are_real(Answer(text, queries, 0)) is real
