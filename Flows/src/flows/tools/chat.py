"""Chat with the data. Claude writes the SQL, and you see it with every answer.

python -m flows.tools.chat --web
python -m flows.tools.chat
python -m flows.tools.chat "Which department has the lowest average rating?"
"""

import argparse
import subprocess
import sys
from pathlib import Path

import anthropic

from flows.classes.snowflake import SnowflakeConnection, SnowflakeSettings
from flows.classes.sql_chatbot import (
    CHATBOT_PREFIX,
    DEFAULT_MAX_COST,
    DEFAULT_MODEL,
    PRICES,
    Answer,
    ChatbotError,
    SqlChatbot,
)

WEB_PAGE = Path(__file__).with_name("chat_page.py")


def web_command(model: str, max_cost: float) -> list[str]:
    """Return the command that starts the web page, with the settings after the "--"."""
    return [
        *(sys.executable, "-m", "streamlit", "run", str(WEB_PAGE)),
        # Only this computer can open the page. By default, others on the network could too, and
        # every question costs money.
        "--server.address=localhost",
        "--browser.gatherUsageStats=false",
        # Hides the buttons and messages for Streamlit developers
        "--client.toolbarMode=viewer",
        # Without this, the first start waits for an email address for a newsletter
        "--server.showEmailPrompt=false",
        *("--", model, str(max_cost)),
    ]


def format_answer(answer: Answer) -> str:
    """Put the answer, every query behind it and the cost into one text."""
    # Claude sometimes uses bold although it is told not to, and a terminal shows the asterisks
    parts = [answer.text.replace("**", "")]
    for query in answer.queries:
        title = "SQL" if query.error is None else "SQL that failed, and was corrected or dropped"
        parts.append(f"--- {title}\n{query.sql.strip()}")
    parts.append(f"(${answer.cost:.4f})")
    return "\n\n".join(parts)


def chat(chatbot: SqlChatbot) -> None:
    """Answer questions until the user leaves."""
    print("Ask about the clothing reviews. Press Enter on an empty line to stop.")
    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question:
            break
        try:
            print(f"\n{format_answer(chatbot.ask(question))}")
        except (ChatbotError, anthropic.APIError) as error:
            print(f"\n{error}")
    print(f"\nTotal: ${chatbot.total_cost:.4f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask questions about the data in plain English")
    parser.add_argument("question", nargs="?", help="leave out to start a conversation")
    parser.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL)
    parser.add_argument(
        "--max-cost",
        type=float,
        default=DEFAULT_MAX_COST,
        help=f"US dollars for the conversation (default: {DEFAULT_MAX_COST:.2f})",
    )
    parser.add_argument("--web", action="store_true", help="open a web page instead")
    args = parser.parse_args()
    if args.web and args.question:
        parser.error("with --web, ask the question on the page")
    if args.web:
        try:
            sys.exit(subprocess.run(web_command(args.model, args.max_cost)).returncode)
        except KeyboardInterrupt:
            return

    # Windows terminals cannot print every character
    sys.stdout.reconfigure(errors="replace")
    # The chatbot's own login, which can only read
    with SnowflakeConnection(SnowflakeSettings.load(CHATBOT_PREFIX)) as connection:
        chatbot = SqlChatbot(connection, model=args.model, max_cost=args.max_cost)
        if not args.question:
            chat(chatbot)
            return
        try:
            print(format_answer(chatbot.ask(args.question)))
        except ChatbotError as error:
            sys.exit(str(error))


if __name__ == "__main__":
    main()
