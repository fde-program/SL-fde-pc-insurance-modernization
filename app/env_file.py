"""Load the git-ignored ``.env`` file into the environment, standard library only.

Only ``run.py`` and ``scripts/embed_claims.py`` call this, when they are run. Importing
them or the app never does, so tests never load ``.env``. Values are
never returned, printed, logged or put in an error.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from app.config import PROJECT_ROOT

ENV_FILE = PROJECT_ROOT / ".env"
_LINE_RE = re.compile(
    r"^\s*(?:export\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>.*?)\s*$"
)


def load_env_file(path: Path = ENV_FILE) -> None:
    """Set each ``NAME=value`` line that the environment doesn't already set.

    A missing file is fine: the app then runs on the labeled local fallback.
    """
    try:
        # utf-8-sig: Windows editors may start the file with a byte order mark.
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return
    except UnicodeDecodeError:
        # "from None": the original error carries the file's bytes.
        raise ValueError(f"{path.name} is not UTF-8 text") from None
    for line in text.splitlines():
        match = _LINE_RE.match(line)
        if match is None:
            continue
        value = match["value"]
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0]
        if not os.environ.get(match["name"]):
            os.environ[match["name"]] = value
