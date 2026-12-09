"""Stop hook: block finishing while the working tree is dirty and a check fails."""

from __future__ import annotations

import json
import os
import subprocess
import sys

CHECKS = (
    ["uv", "run", "ruff", "check", "."],
    ["uv", "run", "ruff", "format", "--check", "."],
    ["uv", "run", "pytest"],
    ["uv", "run", "python", "-m", "scripts.check_docs"],
)
TAIL_LINES = 40


def run(command: list[str], cwd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = {}
    if payload.get("stop_hook_active"):
        return 0

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()

    status = run(["git", "status", "--porcelain"], project_dir)
    if status.returncode == 0 and not status.stdout.strip():
        return 0

    for command in CHECKS:
        result = run(command, project_dir)
        if result.returncode != 0:
            output = (result.stdout + result.stderr).splitlines()
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
            print("Checks failed. Fix them before you finish:", file=sys.stderr)
            print("\n".join(output[-TAIL_LINES:]), file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
