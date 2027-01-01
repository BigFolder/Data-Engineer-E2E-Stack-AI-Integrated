"""Compares searching the reviews by meaning with searching for the same words. This is free.

python -m flows.tools.evaluate_search

Each search is worded differently from how most customers say it. A result counts as right if it
contains a word that customers do use for it. That is a rough check: "not itchy at all" counts as
right for an itchy fabric, and a review that says it in yet another way counts as wrong.
"""

import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from flows.classes.review_search import SEARCH_RESULTS, ReviewSearch
from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings
from flows.classes.sql_chatbot import CHATBOT_PREFIX


@dataclass(frozen=True)
class Case:
    """What to search for, its meaningful words, and a pattern that the right reviews contain."""

    text: str
    keywords: tuple[str, ...]
    pattern: str


CASES = (
    Case(
        "the fabric irritates my skin",
        ("fabric", "irritates", "skin"),
        r"\b(itch|scratch|irritat)",
    ),
    Case(
        "you can see my underwear through it",
        ("see", "underwear", "through"),
        r"see.?through|see right through|\bsheer|transparent",
    ),
    Case("got smaller after doing the laundry", ("smaller", "laundry"), r"\bshr[iau]nk"),
    Case(
        "I paid someone to adjust the length",
        ("paid", "adjust", "length"),
        r"\b(tailor|hemmed|seamstress|altered|alteration)",
    ),
    Case(
        "makes me look like I am expecting a baby",
        ("look", "expecting", "baby"),
        r"pregnan|maternity",
    ),
    Case(
        "damaged after wearing it once",
        ("damaged", "wearing", "once"),
        r"\b(holes?|unravel\w*|ripped|torn?|tore|fell apart|came apart|falling apart)\b",
    ),
    Case(
        "people say nice things when I wear it",
        ("people", "nice", "things"),
        r"compl[ie]ment",
    ),
    Case(
        "costs far too much for what you get",
        ("costs", "much", "get"),
        r"overpriced|expensive|pricey|not worth|price",
    ),
)


def keyword_search(connection: SnowflakeConnection, words: Sequence[str]) -> list[dict[str, Any]]:
    """Return the reviews with the most of the words, without regard for their meaning."""
    matches = " + ".join(["iff(search((review_title, review_text), %s), 1, 0)"] * len(words))
    return connection.query(
        "select review_id, review_title, review_text from fct_clothing_reviews "
        f"where has_review_text order by {matches} desc, review_id limit {SEARCH_RESULTS}",
        list(words),
    )


def count_right(rows: Sequence[dict[str, Any]], pattern: str) -> int:
    texts = (f"{row['REVIEW_TITLE'] or ''} {row['REVIEW_TEXT']}" for row in rows)
    return sum(bool(re.search(pattern, text, re.IGNORECASE)) for text in texts)


def main() -> None:
    # Windows terminals cannot print every character
    sys.stdout.reconfigure(errors="replace")
    print(f"Right results out of {SEARCH_RESULTS}\n\nmeaning  keywords")
    totals = [0, 0]
    with SnowflakeConnection(SnowflakeSettings.load(CHATBOT_PREFIX)) as connection:
        search = ReviewSearch(connection)
        for case in CASES:
            _, by_meaning = search.find(case.text)
            by_keywords = keyword_search(connection, case.keywords)
            scores = [count_right(rows, case.pattern) for rows in (by_meaning, by_keywords)]
            totals = [total + score for total, score in zip(totals, scores, strict=True)]
            print(f"{scores[0]:>7}  {scores[1]:>8}  {case.text}")
    print(f"{totals[0]:>7}  {totals[1]:>8}  total of {len(CASES) * SEARCH_RESULTS}")


if __name__ == "__main__":
    main()
