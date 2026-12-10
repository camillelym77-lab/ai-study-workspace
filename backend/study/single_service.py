"""Run the API and its worker in a single paid container with separate DB roles."""
import os
import signal
import subprocess
import sys
from threading import Event


def main():
    if os.getenv("STUDY_REQUIRE_DEPLOYMENT_CONFIG") == "1" and not os.getenv("STUDY_WORKER_DATABASE_URL"):
        raise RuntimeError("The co-located service requires a distinct worker database credential")
    stop = Event()
    for code in (signal.SIGTERM, signal.SIGINT):
        signal.signal(code, lambda *_: stop.set())
    children = []
    try:
        children.append(subprocess.Popen([sys.executable, "-m", "study.indexing"]))
        children.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "study.api:app",
            "--host", "0.0.0.0", "--port", os.getenv("PORT", "7861")]))
        while not stop.wait(.25):
            if any(child.poll() is not None for child in children):
                return 1
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
