import copy
from typing import Any

import uvicorn
from uvicorn.config import LOGGING_CONFIG

# Only this logger is raised to INFO; it carries claim number, model, cost and
# whether the fallback was used, and nothing else (see app/modernization/claim_summary.py).
SUMMARY_LOGGER = "app.claim_summary"


def log_config() -> dict[str, Any]:
    """Uvicorn's own log config plus the claim summary logger on its console handler."""
    config = copy.deepcopy(LOGGING_CONFIG)
    config["loggers"][SUMMARY_LOGGER] = {
        "handlers": ["default"],
        "level": "INFO",
        "propagate": False,
    }
    return config


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8765, reload=False, log_config=log_config())
