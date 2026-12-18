"""Run every deterministic check. A ticket is done only when this exits 0.

Usage: uv run python scripts/check.py
"""

import os
import subprocess
import sys

CHECKS: list[tuple[str, list[str]]] = [
    ("ruff format", ["ruff", "format", "--check", "."]),
    ("ruff lint", ["ruff", "check", "."]),
    ("pyright (strict)", ["pyright"]),
    ("layer boundaries", ["lint-imports"]),
    ("money rules (ADR-0003)", [sys.executable, "scripts/money_lint.py"]),
    ("tests", ["pytest"]),
]


def child_env() -> dict[str, str]:
    """UTF-8 output for every check, so tools don't crash when stdout isn't a console."""
    return {**os.environ, "PYTHONIOENCODING": "utf-8"}


def main() -> int:
    failed: list[str] = []
    for label, cmd in CHECKS:
        print(f"\n=== {label}: {' '.join(cmd)}", flush=True)
        if subprocess.run(cmd, check=False, env=child_env()).returncode != 0:
            failed.append(label)
    print("\n" + ("FAILED: " + ", ".join(failed) if failed else "ALL CHECKS PASSED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
