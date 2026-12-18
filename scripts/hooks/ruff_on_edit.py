"""Claude Code PostToolUse hook: format + autofix the edited .py file with ruff.

Reads the hook JSON on stdin. Never blocks: ruff findings are left for scripts/check.py.
"""

import json
import subprocess
import sys


def main() -> int:
    payload = json.load(sys.stdin)
    path = str(payload.get("tool_input", {}).get("file_path", ""))
    if not path.endswith(".py"):
        return 0
    subprocess.run(["ruff", "format", "--quiet", path], check=False)
    subprocess.run(["ruff", "check", "--fix", "--quiet", path], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
