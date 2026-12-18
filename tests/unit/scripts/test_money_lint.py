"""The money lint turns ADR-0003 from prose into a deterministic check."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "money_lint.py"


def _lint(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
    )


def _write(tmp_path: Path, source: str, name: str = "bad.py") -> Path:
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("source", "code"),
    [
        # MONEY001 float literal
        ("rate = 0.11\n", "MONEY001"),
        ("x = 1e3\n", "MONEY001"),
        # MONEY002 the float type, including string annotations
        ("def f(x: float) -> None: ...\n", "MONEY002"),
        ("y = float('1.5')\n", "MONEY002"),
        ("def f(x: 'float') -> None: ...\n", "MONEY002"),
        ("def f() -> 'list[float]': ...\n", "MONEY002"),
        ("v: 'float | None' = None\n", "MONEY002"),
        # MONEY003 round(), however it is reached
        ("z = round(7)\n", "MONEY003"),
        ("import builtins\nz = builtins.round(7)\n", "MONEY003"),
        # MONEY004 rounding without ROUND_HALF_UP (keyword or position)
        (
            "from decimal import Decimal\nq = Decimal('1.005').quantize(Decimal('0.01'))\n",
            "MONEY004",
        ),
        (
            "from decimal import ROUND_HALF_EVEN, Decimal\n"
            "q = Decimal('1').quantize(Decimal('1'), rounding=ROUND_HALF_EVEN)\n",
            "MONEY004",
        ),
        (
            "from decimal import ROUND_DOWN, Decimal\n"
            "q = Decimal('1').quantize(Decimal('1'), ROUND_DOWN)\n",
            "MONEY004",
        ),
        ("from decimal import Decimal\nq = Decimal('2.5').to_integral_value()\n", "MONEY004"),
        ("from decimal import Decimal\nq = Decimal('2.5').to_integral()\n", "MONEY004"),
        ("from decimal import Decimal\nq = Decimal('2.5').to_integral_exact()\n", "MONEY004"),
        # MONEY005 int() truncates
        ("from decimal import Decimal\nc = int(Decimal(5) * Decimal('0.11'))\n", "MONEY005"),
        ("def f(d: object) -> int:\n    return int(d)  # type: ignore\n", "MONEY005"),
        # MONEY006 changing the context's rounding away from half up
        (
            "from decimal import ROUND_HALF_EVEN, getcontext\n"
            "getcontext().rounding = ROUND_HALF_EVEN\n",
            "MONEY006",
        ),
        (
            "from decimal import ROUND_DOWN, Context\nctx = Context(rounding=ROUND_DOWN)\n",
            "MONEY006",
        ),
        (
            "from decimal import ROUND_FLOOR, localcontext\n"
            "with localcontext(rounding=ROUND_FLOOR): pass\n",
            "MONEY006",
        ),
        # MONEY007 dividing cents with / (float) or // (floors, not half up)
        ("def f(m: object) -> object:\n    return m.cents / 12  # type: ignore\n", "MONEY007"),
        ("def f(m: object) -> object:\n    return 12 // m.cents  # type: ignore\n", "MONEY007"),
        # MONEY008 math rounding helpers
        ("import math\nx = math.floor(7)\n", "MONEY008"),
        ("import math\nx = math.ceil(7)\n", "MONEY008"),
        ("import math\nx = math.trunc(7)\n", "MONEY008"),
        ("from math import floor\n", "MONEY008"),
        # MONEY009 TOML floats
        ("import tomllib\nt = tomllib.loads('a = 0')\n", "MONEY009"),
        ("import tomllib\nwith open('x', 'rb') as f:\n    t = tomllib.load(f)\n", "MONEY009"),
        ("import tomllib\nt = tomllib.loads('a = 0', parse_float=float)\n", "MONEY009"),
    ],
)
def test_each_rule_fails_with_a_fix_hint(tmp_path: Path, source: str, code: str) -> None:
    result = _lint(_write(tmp_path, source))
    assert result.returncode == 1, result.stdout
    assert "bad.py:" in result.stdout
    assert code in result.stdout, result.stdout
    assert "ADR-0003" in result.stdout


def test_correct_code_passes(tmp_path: Path) -> None:
    good = _write(
        tmp_path,
        "import decimal\n"
        "import tomllib\n"
        "from decimal import ROUND_HALF_UP, Context, Decimal, localcontext\n"
        "rate = Decimal('0.11')\n"
        "a = Decimal('1.005').quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)\n"
        "b = Decimal('1.005').quantize(Decimal('0.01'), rounding=decimal.ROUND_HALF_UP)\n"
        "c = Decimal('1.005').quantize(Decimal('0.01'), ROUND_HALF_UP)\n"
        "d = Decimal('2.5').to_integral_value(rounding=ROUND_HALF_UP)\n"
        "e = Decimal('2.5').to_integral_value(ROUND_HALF_UP)\n"
        "ctx = Context(prec=50, rounding=ROUND_HALF_UP)\n"
        "with localcontext() as local:\n"
        "    local.prec = 50\n"
        "    local.rounding = ROUND_HALF_UP\n"
        "n = int('12')\n"
        "m = int(7)\n"
        "whole = 7 // 2\n"
        "def guard(v: object) -> bool:\n"
        "    return isinstance(v, float) or isinstance(v, (int, float))\n"
        "t = tomllib.loads('a = 0.22', parse_float=Decimal)\n"
        "label = 'float'\n",
        name="good.py",
    )
    result = _lint(good)
    assert result.returncode == 0, result.stdout


def test_directories_are_scanned_recursively(tmp_path: Path) -> None:
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "pkg" / "sub" / "deep.py").write_text("x = 0.5\n", encoding="utf-8")
    result = _lint(tmp_path / "pkg")
    assert result.returncode == 1
    assert "deep.py:1:" in result.stdout


def test_global_only_applies_just_the_rules_that_hold_everywhere(tmp_path: Path) -> None:
    # Adapters may see floats (Plaid), but must never parse TOML tax tables into floats.
    path = _write(tmp_path, "import tomllib\nx = 0.5\nt = tomllib.loads('a = 0')\n")
    result = _lint("--global-only", path)
    assert result.returncode == 1
    assert "MONEY009" in result.stdout
    assert "MONEY001" not in result.stdout


def test_default_run_covers_domain_services_and_the_rest_of_src_and_is_clean() -> None:
    result = _lint()
    assert result.returncode == 0, result.stdout
    for part in ("domain", "services", "global rules"):
        assert part in result.stdout, result.stdout


def test_lint_imports_survives_output_to_the_null_device() -> None:
    # check.py's child processes once crashed (UnicodeEncodeError) when stdout was not a console.
    code = (
        "import subprocess, sys; sys.path.insert(0, 'scripts'); import check; "
        "sys.exit(subprocess.run(['lint-imports'], env=check.child_env(), "
        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode)"
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, check=False)
    assert result.returncode == 0
