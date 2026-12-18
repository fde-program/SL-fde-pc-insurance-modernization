import copy
from typing import Any

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from app.env_file import load_env_file

# Only these loggers are raised to INFO. Each line carries claim number, model or search
# mode, cost and whether or why a fallback was used, and nothing else (app/modernization/).
INFO_LOGGERS = ("app.claim_summary", "app.claim_question", "app.claim_search")


def log_config() -> dict[str, Any]:
    """Uvicorn's own log config plus the claim summary and question loggers."""
    config = copy.deepcopy(LOGGING_CONFIG)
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
