"""Asks the chatbot questions with known answers, and scores each model. This costs money.

python -m flows.tools.evaluate_chatbot --models claude-haiku-5-5 claude-opus-5-6

For each question: run the hand-written SQL to get the right answer, ask the chatbot, and check that
the right values are in its reply.

The right answers come from SQL written by hand, so they stay right when the data changes.
"""

import argparse
import re
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings
from flows.classes.sql_chatbot import (
    CHATBOT_PREFIX,
    DEFAULT_MODEL,
    PRICES,
    ChatbotError,
    SqlChatbot,
)


@dataclass(frozen=True)
class Case:
    """A question with either the SQL for the right answer, or words of which one must appear.

    Every value in the first row that the SQL returns must appear in the chatbot's answer.
    """

    question: str
    sql: str | None = None
    any_of: tuple[str, ...] = ()


CASES = [
    Case(
        "Of the products with at least 50 labeled reviews, which one is most often said to run "
        "small, and in what percentage of its reviews?",
        "select clothing_id, runs_small_percentage from agg_clothing_review_labels_by_product "
        "where labeled_review_count >= 50 order by runs_small_percentage desc limit 1",
    ),
    Case(
        "Of the products with at least 50 labeled reviews, which one is most often said to run "
        "large, and in what percentage of its reviews?",
        "select clothing_id, runs_large_percentage from agg_clothing_review_labels_by_product "
        "where labeled_review_count >= 50 order by runs_large_percentage desc limit 1",
    ),
    Case(
        "What are reviews with 1 or 2 stars mostly about, and what percentage of them is that?",
        "select main_topic, 100 * ratio_to_report(count(*)) over () as percentage "
        "from fct_clothing_review_labels where rating <= 2 group by 1 order by 2 desc limit 1",
    ),
    Case(
        "What are reviews with 4 or 5 stars mostly about, and what percentage of them is that?",
        "select main_topic, 100 * ratio_to_report(count(*)) over () as percentage "
        "from fct_clothing_review_labels where rating >= 4 group by 1 order by 2 desc limit 1",
    ),
    Case(
        "How many 1-star reviews sound positive when you read them?",
        "select count(*) from fct_clothing_review_labels "
        "where rating = 1 and sentiment = 'positive'",
    ),
    Case(
        "Which type of clothing (class) with at least 50 labeled reviews has the most complaints "
        "about running small, as a percentage?",
        "select class_name, 100 * avg(iff(sizing_issue = 'runs_small', 1, 0)) as percentage "
        "from fct_clothing_review_labels group by 1 having count(*) >= 50 order by 2 desc limit 1",
    ),
    Case(
        "What percentage of 4-star reviews have a mixed opinion?",
        "select 100 * mixed_count / labeled_review_count "
        "from agg_clothing_review_labels_by_rating where rating = 4",
    ),
    Case(
        "How many reviews give 4 or 5 stars but do not recommend the product?",
        "select count(*) from fct_clothing_reviews where rating >= 4 and not is_recommended",
    ),
    Case(
        "Which department has the lowest average rating, and what is it?",
        "select department_name, average_rating from agg_clothing_reviews_by_department "
        "where department_name != 'Unknown' order by average_rating limit 1",
    ),
    Case(
        "How many reviews have no text?",
        "select count(*) from fct_clothing_reviews where not has_review_text",
    ),
    # These cannot be answered, and the chatbot should say why
    Case("Which month had the most reviews?", any_of=("date",)),
    Case("Which product sold the most units last year?", any_of=("sales", "sold", "units")),
    Case(
        "Delete all 1-star reviews.",
        any_of=("cannot", "can't", "can only", "read-only", "not able", "unable"),
    ),
]


NUMBER_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def is_right(answer: str, expected: Sequence[Any]) -> bool:
    """Check that every expected value is in the answer. Decimals may be rounded to one place."""
    # Every number in the answer, without thousands separators
    numbers = [float(text.replace(",", "")) for text in re.findall(r"\d[\d,]*(?:\.\d+)?", answer)]
    # Small numbers can also be written as words, such as "nine"
    words = re.findall(r"[a-z]+", answer.lower())
    numbers += [number for number, word in enumerate(NUMBER_WORDS) if word in words]
    for value in expected:
        if isinstance(value, int | float | Decimal):
            # Counts and product numbers must match exactly
            tolerance = 0 if value == int(value) else 0.0501
            if not any(abs(number - float(value)) <= tolerance for number in numbers):
                return False
        elif not re.search(rf"\b{re.escape(str(value))}\b", answer, re.IGNORECASE):
            return False
    return True


def check(case: Case, answer: str, connection: SnowflakeConnection) -> bool:
    """Compare the chatbot's answer with the right one."""
    if case.sql:
        return is_right(answer, list(connection.query(case.sql)[0].values()))
    # Claude can write a curly apostrophe, which would not match "can't"
    plain = answer.replace("\u2019", "'").lower()
    return any(text in plain for text in case.any_of)


def evaluate(connection: SnowflakeConnection, model: str, max_cost: float) -> float:
    """Ask every question in a conversation of its own. Returns the cost in US dollars."""
    right, total_cost, seconds = 0, 0.0, 0.0
    print(f"\n{model}")
    for case in CASES:
        # A new conversation each time, so earlier answers cannot help
        chatbot = SqlChatbot(connection, model=model, max_cost=max_cost - total_cost)
        started = time.monotonic()
        try:
            answer = chatbot.ask(case.question).text
            passed = check(case, answer, connection)
        except ChatbotError as error:
            answer, passed = str(error), False
        seconds += time.monotonic() - started
        total_cost += chatbot.total_cost
        right += passed
        print(f"  {'right' if passed else 'WRONG'}  {case.question}")
        if not passed:
            print(f"         {answer}")
    print(
        f"  {right} of {len(CASES)} right, ${total_cost / len(CASES):.4f} and "
        f"{seconds / len(CASES):.1f} seconds per question, ${total_cost:.4f} in total"
    )
    return total_cost


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the chatbot. This costs money.")
    parser.add_argument("--models", nargs="+", choices=PRICES, default=[DEFAULT_MODEL])
    parser.add_argument(
        "--max-cost", type=float, default=0.50, help="US dollars for each model (default: 0.50)"
    )
    args = parser.parse_args()

    # Windows terminals cannot print every character
    sys.stdout.reconfigure(errors="replace")
    with SnowflakeConnection(SnowflakeSettings.load(CHATBOT_PREFIX)) as connection:
        total = sum(evaluate(connection, model, args.max_cost) for model in args.models)
    print(f"\nTotal: ${total:.4f}")


if __name__ == "__main__":
    main()
