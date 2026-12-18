"""run.py's log config shows the claim summary and question lines at INFO, and only those.

Runs in a subprocess so applying the log config cannot disturb pytest's caplog.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import logging, logging.config
import run
from app.modernization.claim_question import ClaimAnswer, log_answer
from app.modernization.claim_search import log_search
from app.modernization.claim_summary import log_summary
from app.modernization.contracts import ClaimSummary, SearchOutcome

logging.config.dictConfig(run.log_config())
logging.getLogger("app.other").info("other app logger stays quiet")
log_summary(ClaimSummary(
    claim_number="JVM-CL-000001", about=(), coverage=(), gaps=(),
    model="extractive-v1", estimated_cost_usd=0.0, fallback_used=True, fallback_reason="no_key",
))
log_answer(ClaimAnswer(
    claim_number="JVM-CL-000001", lines=(), matches=(),
    model="keyword-retriever", estimated_cost_usd=0.0, fallback_used=True, fallback_reason="no_key",
))
log_search("JVM-CL-000001", SearchOutcome((), "words", "no_key"))
"""


def test_run_config_prints_only_the_summary_question_and_search_lines_at_info():
    result = subprocess.run(  # noqa: S603 - fixed interpreter and script
        [sys.executable, "-c", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    output = result.stdout + result.stderr
    lines = [line for line in output.splitlines() if line.strip()]
    assert len(lines) == 3, output
    assert all(line.startswith("INFO:") for line in lines)
    assert lines[0].endswith(
        "claim_summary claim=JVM-CL-000001 model=extractive-v1 cost_usd=0.000000 fallback=True"
        " reason=no_key"
    )
    assert lines[1].endswith(
        "claim_question claim=JVM-CL-000001 model=keyword-retriever cost_usd=0.000000 fallback=True"
        " reason=no_key"
    )
    assert lines[2].endswith(
        "claim_search claim=JVM-CL-000001 mode=words cost_usd=0.00000000 reason=no_key"
    )


ACCESS_SCRIPT = """
import logging, logging.config
import run

logging.config.dictConfig(run.log_config())
logging.getLogger("uvicorn.access").info(
    '%s - "%s %s HTTP/%s" %d',
    "127.0.0.1:5000", "GET",
    "/api/claims/JVM-CL-260014/retrieval?q=Avery%20Holloway%20418%20Lantern%20Pine%20Road",
    "1.1", 200,
)
"""


def test_the_access_log_leaves_out_the_question():
    """A retrieval question is in the query string and may name a policyholder."""
    result = subprocess.run(  # noqa: S603 - fixed interpreter and script
        [sys.executable, "-c", ACCESS_SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    output = result.stdout + result.stderr
    assert "GET /api/claims/JVM-CL-260014/retrieval HTTP/1.1" in output, output
    for leaked in ("?q=", "Avery", "Holloway", "Lantern"):
        assert leaked not in output, output
