"""run.py's log config shows the claim summary line at INFO, and only that line.

Runs in a subprocess so applying the log config cannot disturb pytest's caplog.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import logging, logging.config
import run
from app.modernization.claim_summary import log_summary
from app.modernization.contracts import ClaimSummary

logging.config.dictConfig(run.log_config())
logging.getLogger("app.other").info("other app logger stays quiet")
log_summary(ClaimSummary(
    claim_number="JVM-CL-000001", about=(), coverage=(), gaps=(),
    model="extractive-v1", estimated_cost_usd=0.0, fallback_used=True,
))
"""


def test_run_config_prints_only_the_summary_line_at_info():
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
    assert len(lines) == 1, output
    assert lines[0].startswith("INFO:")
    assert lines[0].endswith(
        "claim_summary claim=JVM-CL-000001 model=extractive-v1 cost_usd=0.000000 fallback=True"
    )
