import copy
import logging
from typing import Any

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from app.env_file import load_env_file

# Only these loggers are raised to INFO. Each line carries claim number, model or search
# mode, cost and whether or why a fallback was used, and nothing else (app/modernization/).
INFO_LOGGERS = ("app.claim_summary", "app.claim_question", "app.claim_search")


class PathWithoutQuery(logging.Filter):
    """The access log shows each request's path without its query string.

    The retrieval API takes the question as ``?q=``, and a question may name a
    policyholder or give an address, which never go to a log (CLAUDE.md).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn's access record: (client, method, path, HTTP version, status).
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, path, version, status = record.args
            record.args = (client, method, str(path).split("?", 1)[0], version, status)
        return True


def log_config() -> dict[str, Any]:
    """Uvicorn's own log config plus the claim summary and question loggers.

    Access log lines carry no query string (``PathWithoutQuery``).
    """
    config = copy.deepcopy(LOGGING_CONFIG)
    config.setdefault("filters", {})["path_without_query"] = {"()": PathWithoutQuery}
    config["handlers"]["access"].setdefault("filters", []).append("path_without_query")
    for name in INFO_LOGGERS:
        config["loggers"][name] = {
            "handlers": ["default"],
            "level": "INFO",
            "propagate": False,
        }
    return config


def main() -> None:
    # Before uvicorn imports app.main, which reads the settings as it is imported.
    load_env_file()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8765, reload=False, log_config=log_config())


if __name__ == "__main__":
    main()
