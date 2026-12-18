"""Money lint: ADR-0003 as a deterministic check instead of a review rule.

Scans domain and services (or the paths given) and fails on code that can lose cents:
  MONEY001  float literal          MONEY002  the `float` type
  MONEY003  builtin round()        MONEY004  Decimal.quantize without rounding=ROUND_HALF_UP

Usage: uv run python scripts/money_lint.py [PATH ...]
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TARGETS = [ROOT / "src/finance_app/domain", ROOT / "src/finance_app/services"]

FIX = {
    "MONEY001": "float literal. Write Decimal('0.11') for rates; amounts are Money.",
    "MONEY002": "float type. Amounts are Money (integer cents); rates are Decimal. "
    "Adapters convert outside floats with Decimal(str(value)).",
    "MONEY003": "builtin round() rounds half to even. Use Money.from_decimal / scale / monthly "
    "(ROUND_HALF_UP).",
    "MONEY004": "quantize() defaults to the context rounding (half even). Pass "
    "rounding=ROUND_HALF_UP, or use Money.from_decimal / scale.",
}


def _is_half_up(node: ast.expr) -> bool:
    name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)
    return name == "ROUND_HALF_UP"


class _Visitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.found: list[tuple[int, int, str]] = []

    def _add(self, node: ast.expr, code: str) -> None:
        self.found.append((node.lineno, node.col_offset + 1, code))

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, float):
            self._add(node, "MONEY001")

    def visit_Name(self, node: ast.Name) -> None:
        if node.id == "float":
            self._add(node, "MONEY002")

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Name) and func.id == "round":
            self._add(node, "MONEY003")
        if isinstance(func, ast.Attribute) and func.attr == "quantize":
            rounding = next((kw.value for kw in node.keywords if kw.arg == "rounding"), None)
            if rounding is None or not _is_half_up(rounding):
                self._add(node, "MONEY004")
        self.generic_visit(node)


def lint_file(path: Path) -> list[str]:
    visitor = _Visitor()
    visitor.visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
    return [
        f"{path}:{line}:{col}: {code} {FIX[code]} (ADR-0003)"
        for line, col, code in sorted(visitor.found)
    ]


def main(argv: list[str]) -> int:
    targets = [Path(arg) for arg in argv] or DEFAULT_TARGETS
    files = sorted(
        file
        for target in targets
        for file in ([target] if target.is_file() else target.rglob("*.py"))
    )
    problems = [problem for file in files for problem in lint_file(file)]
    for problem in problems:
        print(problem)
    scanned = ", ".join(str(t.relative_to(ROOT) if t.is_relative_to(ROOT) else t) for t in targets)
    print(f"{len(problems)} money problem(s) in {len(files)} files ({scanned})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
