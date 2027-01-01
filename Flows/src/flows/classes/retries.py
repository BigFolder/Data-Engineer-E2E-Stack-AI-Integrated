"""Retry settings shared by the pipelines' tasks.

Prefect calls is_worth_retrying after a task fails, and tries again if it returns True.
"""

from typing import Any

import anthropic
from snowflake.connector.errors import ProgrammingError

# Waits between attempts, in seconds. Use these only on tasks that are safe to repeat.
RETRY_DELAYS = [10, 30, 60]

# Trying again does not help with these
PERMANENT_ERRORS = (
    # A bad file, a wrong path, or SQL or data that Snowflake rejects
    ValueError,
    FileNotFoundError,
    ProgrammingError,
    # A request that Claude rejects, such as one with a wrong key or without credit
    anthropic.BadRequestError,
    anthropic.AuthenticationError,
    anthropic.PermissionDeniedError,
    anthropic.NotFoundError,
)


def is_worth_retrying(task: Any, task_run: Any, state: Any) -> bool:
    """Retry outages and timeouts, but not errors that would fail the same way again."""
    try:
        # Raises the error that made the task fail
        state.result()
    except PERMANENT_ERRORS:
        return False
    except Exception:
        return True
    return False
