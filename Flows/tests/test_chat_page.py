from unittest.mock import MagicMock

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from flows.classes import snowflake, sql_chatbot
from flows.classes.sql_chatbot import Answer, ChatbotError, QueryRun
from flows.tools.chat import WEB_PAGE


@pytest.fixture
def chatbot(monkeypatch):
    """Replaces the connection and the chatbot, so the page needs no accounts."""
    monkeypatch.setattr("sys.argv", ["chat_page.py", "claude-haiku-5-5", "0.1"])
    st.cache_resource.clear()  # Every test page counts as the same browser tab
    chatbot = MagicMock()
    chatbot.ask.return_value = Answer(
        "It costs $5 ![x](http://example.com)", [QueryRun("select 1", [{"A": 1}])], 0.0012
    )
    monkeypatch.setattr(snowflake, "SnowflakeConnection", MagicMock())
    monkeypatch.setattr(snowflake, "SnowflakeSettings", MagicMock())
    monkeypatch.setattr(sql_chatbot, "SqlChatbot", MagicMock(return_value=chatbot))
    return chatbot


def open_page():
    page = AppTest.from_file(str(WEB_PAGE), default_timeout=30).run()
    assert not page.exception
    return page


def test_answer_stays_on_the_page_with_its_sql(chatbot):
    page = open_page()
    page.chat_input[0].set_value("First?").run()
    page.chat_input[0].set_value("Second?").run()

    assert not page.exception
    assert [call.args for call in chatbot.ask.call_args_list] == [("First?",), ("Second?",)]
    assert [code.value for code in page.code] == ["select 1", "select 1"]
    # No math from dollar signs, and no image that could send data to another website
    assert r"It costs \$5 [x](http://example.com)" in [item.value for item in page.markdown]


def test_example_button_asks_its_question(chatbot):
    page = open_page()
    buttons = len(page.sidebar.button)
    page.sidebar.button[0].click().run()
    assert len(page.sidebar.button) == buttons
    chatbot.ask.assert_called_once_with(page.sidebar.button[0].label)


def test_new_conversation_clears_the_page_and_reconnects(chatbot):
    page = open_page()
    page.chat_input[0].set_value("First?").run()
    page.sidebar.button[-1].click().run()
    assert not page.chat_message
    page.chat_input[0].set_value("Second?").run()
    assert sql_chatbot.SqlChatbot.call_count == 2


def test_problem_is_shown_and_the_page_keeps_working(chatbot):
    chatbot.ask.side_effect = [ChatbotError("Limit reached"), chatbot.ask.return_value]
    page = open_page()
    page.chat_input[0].set_value("First?").run()
    assert page.error[0].value == "Limit reached"
    page.chat_input[0].set_value("Second?").run()
    assert not page.exception and not page.error
