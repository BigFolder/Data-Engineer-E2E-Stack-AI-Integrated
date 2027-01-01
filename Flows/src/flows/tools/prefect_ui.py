"""Starts everything needed to run the flows from the Prefect UI, with one command.

python -m flows.tools.prefect_ui

1. Start the server, which has the UI and remembers all runs. Uses the one that is running, if any.
2. Create the work pool, if it does not exist yet. Flow runs wait in it until a worker takes them.
3. Deploy the flows in prefect.yaml, so that the UI knows them.
4. Start a worker, which runs the flows, and open the UI in the browser.

Keep the terminal open while you use it. Ctrl+C stops the worker, and the server if this started it.
Starting a flow is up to you: this only makes them available.
"""

import os
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

UI_URL = "http://127.0.0.1:4200"
API_URL = f"{UI_URL}/api"
WORK_POOL = "local"
# The folder with prefect.yaml
FLOWS_DIR = Path(__file__).parents[3]

# The first start can take a while, because Prefect creates its database
SERVER_START_SECONDS = 120
STOP_SECONDS = 15


def prefect_command(*arguments: str) -> list[str]:
    """Return a prefect command that runs with the same Python as this tool."""
    return [sys.executable, "-m", "prefect", *arguments]


def prefect_environment() -> dict[str, str]:
    """Point Prefect at the local server, whatever the user's own Prefect profile says."""
    return {
        **os.environ,
        "PREFECT_API_URL": API_URL,
        # Windows terminals cannot print every character that Prefect uses
        "PYTHONIOENCODING": "utf-8",
    }


def start(*arguments: str) -> subprocess.Popen:
    """Start a prefect command that keeps running."""
    return subprocess.Popen(prefect_command(*arguments), cwd=FLOWS_DIR, env=prefect_environment())


def run(*arguments: str) -> None:
    """Run a prefect command and wait for it. Stops this tool if the command fails."""
    result = subprocess.run(prefect_command(*arguments), cwd=FLOWS_DIR, env=prefect_environment())
    if result.returncode:
        raise SystemExit(f"Failed: prefect {' '.join(arguments)}")


def answers(path: str) -> bool:
    """Check whether the server has something at this path."""
    try:
        with urlopen(f"{API_URL}{path}", timeout=5) as response:
            return response.status == 200
    except (URLError, TimeoutError, ConnectionError):
        return False


def wait_for_server(server: subprocess.Popen) -> None:
    deadline = time.monotonic() + SERVER_START_SECONDS
    while not answers("/health"):
        if server.poll() is not None:
            raise SystemExit("The Prefect server stopped while starting. See the messages above.")
        if time.monotonic() > deadline:
            raise SystemExit(f"The Prefect server did not start in {SERVER_START_SECONDS} seconds.")
        time.sleep(1)


def stop(process: subprocess.Popen) -> None:
    """Wait for a process that already got the Ctrl+C, and end it if it does not stop."""
    try:
        process.wait(STOP_SECONDS)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        process.kill()
        process.wait()


def main() -> None:
    started: list[subprocess.Popen] = []
    interrupted = False
    # On Windows, the worker passes on a Ctrl+C as Ctrl+Break, which would end this tool too early
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)
    try:
        if answers("/health"):
            print(f"Using the Prefect server that is already running at {UI_URL}")
        else:
            print("Starting the Prefect server...")
            started.append(start("server", "start"))
            wait_for_server(started[0])
        if not answers(f"/work_pools/{WORK_POOL}"):
            run("work-pool", "create", WORK_POOL, "--type", "process")
        run("--no-prompt", "deploy", "--all")
        worker = start("worker", "start", "--pool", WORK_POOL)
        started.append(worker)
        webbrowser.open(f"{UI_URL}/deployments")
        print(f"\nReady: {UI_URL}/deployments\nPress Ctrl+C here to stop.\n")
        worker.wait()
    except KeyboardInterrupt:
        interrupted = True
        print("\nStopping...")
    finally:
        # The worker first, so that it can still tell the server that it stopped
        for process in reversed(started):
            # Ctrl+C reaches every program in the terminal, but after an error nothing told them
            if not interrupted:
                process.terminate()
            stop(process)
    if interrupted:
        print("Stopped.")


if __name__ == "__main__":
    main()
