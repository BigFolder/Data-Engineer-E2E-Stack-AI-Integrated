from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from snowflake.connector.errors import ProgrammingError

from flows.classes import sql_chatbot as module
from flows.classes.review_search import FILTERS
from flows.classes.sql_chatbot import (
    COLUMNS_SQL,
    DEFAULT_MODEL,
    MAX_QUERIES,
    MAX_ROWS,
    Answer,
    ChatbotError,
    QueryRun,
    SqlChatbot,
    describe_tables,
    format_rows,
)
from flows.tools.chat import format_answer, web_command

COLUMNS = [
    {
        "TABLE_NAME": "REVIEWS",
        "TABLE_COMMENT": "One row\nper review.",
        "COLUMN_NAME": name,
        "DATA_TYPE": "NUMBER",
        "COLUMN_COMMENT": comment,
    }
    for name, comment in (("RATING", "Stars from 1 to 5."), ("AGE", None))
]
USAGE = SimpleNamespace(
    input_tokens=1000,
    cache_creation_input_tokens=None,
    cache_read_input_tokens=10_000,
    output_tokens=100,
)
# At Opus prices
RESPONSE_COST = 0.004 + 0.002 + 0.002


def reply(text="Done.", stop_reason="end_turn"):
    block = SimpleNamespace(type="text", text=text)
    return SimpleNamespace(stop_reason=stop_reason, content=[block], usage=USAGE)


def tool_call(*statements, stop_reason="tool_use"):
    blocks = [
        SimpleNamespace(type="tool_use", id=f"call-{i}", name="run_sql", input={"sql": sql})
        for i, sql in enumerate(statements)
    ]
    return SimpleNamespace(stop_reason=stop_reason, content=blocks, usage=USAGE)


def search_call(**inputs):
    block = SimpleNamespace(type="tool_use", id="call-0", name="search_reviews", input=inputs)
    return SimpleNamespace(stop_reason="tool_use", content=[block], usage=USAGE)


class FakeClaude:
    """Plays back responses, and keeps a copy of the messages in each request."""

    def __init__(self, *responses):
        self.requests = []
        self._responses = list(responses)
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        return self._responses.pop(0)


def make_chatbot(*responses, rows=(), **options):
    connection = MagicMock()

    def query(sql, max_rows=None):
        if sql == COLUMNS_SQL:
            return COLUMNS
        if "broken" in sql:
            raise ProgrammingError("invalid identifier 'BROKEN'")
        return list(rows)

    connection.query.side_effect = query
    claude = FakeClaude(*responses)
    options = {"model": "claude-opus-5-6", **options}
    return SqlChatbot(connection, claude, **options), claude, connection


def test_answer_comes_with_its_sql_and_cost():
    rows = [{"AVERAGE": Decimal("4.2")}]
    chatbot, claude, connection = make_chatbot(
        tool_call("select avg(rating) as average from reviews"), reply("It is 4.2."), rows=rows
    )

    answer = chatbot.ask("What is the average rating?")

    assert answer.text == "It is 4.2."
    assert answer.queries == [QueryRun("select avg(rating) as average from reviews", rows)]
    assert answer.cost == pytest.approx(2 * RESPONSE_COST)
    connection.query.assert_called_with(answer.queries[0].sql, max_rows=MAX_ROWS + 1)
    result = claude.requests[1]["messages"][-1]["content"][0]
    assert (result["tool_use_id"], result["is_error"]) == ("call-0", False)
    assert result["content"] == '["AVERAGE"]\n[4.2]'
    assert "RATING (NUMBER): Stars from 1 to 5." in claude.requests[0]["system"]


def test_rejected_sql_goes_back_to_claude_to_correct():
    chatbot, claude, _ = make_chatbot(
        tool_call("select broken from reviews"), tool_call("select 1"), reply()
    )

    answer = chatbot.ask("?")

    assert [query.error is None for query in answer.queries] == [False, True]
    result = claude.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "invalid identifier" in result["content"]


def test_sql_that_changes_data_never_reaches_snowflake():
    chatbot, _, connection = make_chatbot(tool_call("drop table reviews"), reply())

    answer = chatbot.ask("Delete the reviews")

    assert "read-only" in answer.queries[0].error
    connection.query.assert_called_once_with(COLUMNS_SQL)


def test_search_results_go_to_claude_and_the_user():
    rows = [{"REVIEW_ID": 7, "REVIEW_TEXT": "So scratchy"}]
    search = MagicMock()
    search.find.return_value = ("select found", rows)
    chatbot, claude, _ = make_chatbot(
        search_call(text="itchy", max_rating=2), reply("Scratchy, says review 7."), search=search
    )

    answer = chatbot.ask("Is anything itchy?")

    search.find.assert_called_once_with("itchy", max_rating=2)
    assert answer.queries == [QueryRun("select found", rows, search="itchy")]
    assert "So scratchy" in claude.requests[1]["messages"][-1]["content"][0]["content"]
    assert '--- Search for "itchy"\nselect found' in format_answer(answer)


def test_failed_search_goes_back_to_claude():
    search = MagicMock()
    search.find.side_effect = ProgrammingError("no such table")
    chatbot, claude, _ = make_chatbot(search_call(text="itchy"), reply(), search=search)
    answer = chatbot.ask("?")
    assert claude.requests[1]["messages"][-1]["content"][0]["is_error"]
    assert "(failed)\n" in format_answer(answer) and "no such table" in format_answer(answer)


def test_search_tool_offers_exactly_the_filters_that_exist():
    offered = set(module.SEARCH_REVIEWS_TOOL["input_schema"]["properties"])
    assert offered == {"text", *FILTERS}


def test_queries_after_the_limit_do_not_run():
    statements = [f"select {i}" for i in range(MAX_QUERIES + 2)]
    chatbot, claude, _ = make_chatbot(tool_call(*statements), reply())

    answer = chatbot.ask("?")

    assert len(answer.queries) == MAX_QUERIES
    results = claude.requests[1]["messages"][-1]["content"]
    # Claude requires a result for every query it asked for
    assert len(results) == len(statements)
    assert "limit" in results[-1]["content"]


def test_gives_up_if_claude_keeps_querying():
    chatbot, claude, _ = make_chatbot(*[tool_call("select 1")] * 20)
    with pytest.raises(ChatbotError, match="simpler"):
        chatbot.ask("?")
    assert len(claude.requests) == MAX_QUERIES + 2


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_unfinished_responses_run_nothing_and_leave_the_history_clean(stop_reason):
    chatbot, claude, connection = make_chatbot(
        tool_call("select 1", stop_reason=stop_reason), reply()
    )

    with pytest.raises(ChatbotError, match=stop_reason):
        chatbot.ask("First")
    connection.query.assert_called_once_with(COLUMNS_SQL)

    chatbot.ask("Second")
    assert claude.requests[1]["messages"] == [{"role": "user", "content": "Second"}]


def test_later_questions_include_the_conversation_and_the_same_instructions():
    chatbot, claude, _ = make_chatbot(reply("One."), reply("Two."))
    chatbot.ask("First")
    chatbot.ask("Second")

    first, second = claude.requests
    assert [message["role"] for message in second["messages"]] == ["user", "assistant", "user"]
    # A difference here would stop the cache from working
    assert all(first[name] == second[name] for name in ("system", "tools", "model"))


def test_cost_limit_stops_before_the_next_request():
    chatbot, claude, _ = make_chatbot(tool_call("select 1"), reply(), max_cost=RESPONSE_COST)
    with pytest.raises(ChatbotError, match="limit"):
        chatbot.ask("?")
    assert len(claude.requests) == 1
    assert chatbot.total_cost == pytest.approx(RESPONSE_COST)


def test_model_without_known_prices_is_refused():
    with pytest.raises(ValueError, match="prices"):
        make_chatbot(model="claude-unknown")


def test_tables_are_described_once_and_need_to_exist():
    text = describe_tables(COLUMNS)
    assert text.count("REVIEWS: One row per review.") == 1
    assert "- AGE (NUMBER): no description" in text
    with pytest.raises(ChatbotError, match="dbt"):
        describe_tables([])


def test_long_results_are_cut_with_a_note(monkeypatch):
    assert format_rows([]) == "The query returned no rows."
    assert "there are more" not in format_rows([{"A": 1}] * MAX_ROWS)
    assert f"first {MAX_ROWS} rows" in format_rows([{"A": 1}] * (MAX_ROWS + 1))
    monkeypatch.setattr(module, "MAX_RESULT_CHARACTERS", 8)
    assert "first 2 rows" in format_rows([{"A": 1}] * 5)


def test_printed_answer_shows_all_sql():
    answer = Answer("**Yes.**", [QueryRun("select x", error="no x"), QueryRun("select 1")], 0.0123)
    text = format_answer(answer)
    assert text.startswith("Yes.") and text.endswith("($0.0123)")
    assert text.index("failed") < text.index("select x") < text.index("select 1")


def test_default_model_has_prices():
    assert DEFAULT_MODEL in module.PRICES


def test_web_page_is_only_open_to_this_computer():
    assert "--server.address=localhost" in web_command("claude-haiku-5-5", 0.1)
