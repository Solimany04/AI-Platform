"""
Where the worker keeps its identity: ~/.aiplatform/worker.json.

The token in this file is the worker's password. The file is readable
by your user account only.
"""

import json
import os
from pathlib import Path

DEFAULT_PATH = Path.home() / ".aiplatform" / "worker.json"


def save(data: dict, path: Path | None = None) -> None:
    path = path or DEFAULT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # Create the file with owner-only permissions before writing the secret.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)


def load(path: Path | None = None) -> dict | None:
    path = path or DEFAULT_PATH
    if not path.exists():
        return None
    return json.loads(path.read_text())
