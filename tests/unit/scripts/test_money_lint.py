"""The money lint turns ADR-0003 from prose into a deterministic check."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "money_lint.py"


def _lint(*paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, paths)],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
    )


@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("rate = 0.11\n", "MONEY001"),
        ("x = 1e3\n", "MONEY001"),
        ("def f(x: float) -> None: ...\n", "MONEY002"),
        ("y = float('1.5')\n", "MONEY002"),
        ("z = round(7 / 2)\n", "MONEY003"),
        (
            "from decimal import Decimal\nq = Decimal('1.005').quantize(Decimal('0.01'))\n",
            "MONEY004",
        ),
        (
            "from decimal import ROUND_HALF_EVEN, Decimal\n"
            "q = Decimal('1').quantize(Decimal('1'), rounding=ROUND_HALF_EVEN)\n",
            "MONEY004",
        ),
    ],
)
def test_each_rule_fails_with_a_fix_hint(tmp_path: Path, source: str, code: str) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(source, encoding="utf-8")
    result = _lint(bad)
    assert result.returncode == 1
    assert "bad.py:" in result.stdout
    assert code in result.stdout
    assert "ADR-0003" in result.stdout


def test_clean_code_passes(tmp_path: Path) -> None:
    good = tmp_path / "good.py"
    good.write_text(
        "from decimal import ROUND_HALF_UP, Decimal\n"
        "import decimal\n"
        "rate = Decimal('0.11')\n"
        "a = Decimal('1.005').quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)\n"
        "b = Decimal('1.005').quantize(Decimal('0.01'), rounding=decimal.ROUND_HALF_UP)\n"
        "cents = 7 // 2\n",
        encoding="utf-8",
    )
    result = _lint(good)
    assert result.returncode == 0, result.stdout


def test_directories_are_scanned_recursively(tmp_path: Path) -> None:
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "pkg" / "sub" / "deep.py").write_text("x = 0.5\n", encoding="utf-8")
    result = _lint(tmp_path / "pkg")
    assert result.returncode == 1
    assert "deep.py:1:" in result.stdout


def test_default_targets_are_domain_and_services_and_they_are_clean() -> None:
    result = _lint()
    assert result.returncode == 0, result.stdout
    assert "domain" in result.stdout
    assert "services" in result.stdout
