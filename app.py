"""
Minimal Flask application used to demonstrate a Kubernetes CrashLoopBackOff.

The application intentionally requires an environment variable named ``APP_PORT``
at startup. The Kubernetes Deployment (see ``k8s/deployment.yaml``) intentionally
supplies the *wrong* environment variable name (``APPLICATION_PORT``), so
``APP_PORT`` is never set inside the container.

Because ``APP_PORT`` is missing, ``int(None)`` raises a ``TypeError`` during
startup, the container exits with a non-zero status code, and Kubernetes keeps
restarting it -- producing the classic ``CrashLoopBackOff`` state.

Fixing the bug is as simple as renaming the env var in the Deployment back to
``APP_PORT`` (documented in ``docs/root-cause-analysis.md``).
"""

import os

from flask import Flask

app = Flask(__name__)


def get_port() -> int:
    """Read the listening port from the ``APP_PORT`` environment variable.

    The value is read at import/startup time on purpose. If ``APP_PORT`` is not
    present in the environment, ``os.environ.get`` returns ``None`` and the
    ``int(...)`` conversion raises a ``TypeError``, crashing the process.

    This mirrors a very common real-world mistake: an application that hard
    requires a configuration value that the deployment manifest fails to
    provide (or provides under the wrong key).
    """
    # NOTE: We deliberately do NOT provide a default here. A missing APP_PORT
    # must fail loudly so the crash is easy to reproduce and observe.
    raw_port = os.environ.get("APP_PORT")
    return int(raw_port)


@app.route("/")
def index() -> str:
    """Root endpoint. Returns a simple, human-readable greeting."""
    return "Hello from Kubernetes"


@app.route("/healthz")
def healthz() -> tuple[str, int]:
    """Lightweight health endpoint used by Kubernetes probes."""
    return "ok", 200


# Resolve the port at module load time so the crash happens immediately on
# startup (this is what makes the CrashLoopBackOff fast and obvious).
PORT = get_port()


if __name__ == "__main__":
    # Binding to 0.0.0.0 is required so the process is reachable from outside
    # the container (via the Kubernetes Service).
    app.run(host="0.0.0.0", port=PORT)
