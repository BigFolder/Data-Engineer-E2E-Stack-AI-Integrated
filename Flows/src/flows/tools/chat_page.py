"""The chatbot as a web page on this computer. Start it with: python -m flows.tools.chat --web

Streamlit runs this whole file again after every click or question. Anything that outlives a rerun
is kept in st.session_state (the messages on screen) or st.cache_resource (the open conversation).
"""

import sys

import anthropic
import snowflake.connector
import streamlit as st

from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings
from flows.classes.sql_chatbot import (
    CHATBOT_PREFIX,
    DEFAULT_MAX_COST,
    DEFAULT_MODEL,
    MARKDOWN,
    Answer,
    ChatbotError,
    SqlChatbot,
)

EXAMPLES = (
    "Which jeans should get a note that they run small or large?",
    "What are unhappy customers mostly complaining about?",
    "What do customers say about itchy sweaters?",
)


class Conversation:
    """A chatbot with its own Snowflake connection, which stays open between questions."""

    def __init__(self, model: str, max_cost: float) -> None:
        self._connection = SnowflakeConnection(SnowflakeSettings.load(CHATBOT_PREFIX))
        self._connection.__enter__()
        try:
            self.chatbot = SqlChatbot(
                self._connection, model=model, max_cost=max_cost, answer_format=MARKDOWN
            )
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._connection.__exit__(None, None, None)


# One for each browser tab. Closed when the tab is, or when a new conversation starts
@st.cache_resource(
    scope="session", on_release=Conversation.close, show_spinner="Connecting to Snowflake..."
)
def open_conversation(model: str, max_cost: float) -> Conversation:
    return Conversation(model, max_cost)


def safe_markdown(text: str) -> str:
    """Show dollar signs as they are instead of as math, and load no images from the internet."""
    return text.replace("$", r"\$").replace("![", "[")


def show_answer(answer: Answer) -> None:
    """Show the answer, and the SQL and rows behind it in a section that opens on a click."""
    st.markdown(safe_markdown(answer.text))
    for query in answer.queries:
        with st.expander(safe_markdown(query.title)):
            if query.sql:
                st.code(query.sql.strip(), language="sql", wrap_lines=True)
            if query.error:
                st.error(safe_markdown(query.error))
            elif query.rows:
                st.dataframe(query.rows, hide_index=True)
    st.caption(f"Cost: \\${answer.cost:.4f}")


def main() -> None:
    # chat.py passes these on
    model = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
    max_cost = float(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_MAX_COST

    st.set_page_config(page_title="Ask the reviews", page_icon=":material/forum:")
    st.title("Ask the clothing reviews")
    st.caption("Claude writes SQL or searches the reviews by meaning, and you see what it ran.")
    history = st.session_state.setdefault("history", [])

    with st.sidebar:
        st.markdown("**Try one of these**")
        # A list, so that every button is drawn and not only those up to the clicked one
        clicked = [text for text in EXAMPLES if st.button(text, width="stretch")]
        st.divider()
        if st.button("New conversation", icon=":material/refresh:", width="stretch"):
            history.clear()
            open_conversation.clear()
        st.caption(f"Model: {model}. Limit: \\${max_cost:.2f} per conversation.")

    # Draw the conversation so far
    for question, answer in history:
        st.chat_message("user").markdown(safe_markdown(question))
        with st.chat_message("assistant"):
            show_answer(answer)

    question = st.chat_input("Ask a question about the reviews") or next(iter(clicked), None)
    if not question:
        return
    st.chat_message("user").markdown(safe_markdown(question))
    with st.chat_message("assistant"):
        try:
            chatbot = open_conversation(model, max_cost).chatbot
            with st.spinner("Looking it up..."):
                answer = chatbot.ask(question)
        except (ChatbotError, anthropic.APIError) as error:
            st.error(safe_markdown(str(error)))
        except snowflake.connector.Error as error:
            st.error(safe_markdown(f"Snowflake: {error}. Starting a new conversation may help."))
        else:
            history.append((question, answer))
            show_answer(answer)


if __name__ == "__main__":
    main()
