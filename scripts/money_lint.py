"""Money lint: ADR-0003 as a deterministic check instead of a review rule (ADR-0007).

Every rule names a way code can lose or misround cents. There is no inline "ignore" marker on
purpose: a false positive is fixed in this script, with a test, not waved through in the code.

All rules apply to domain and services. Global rules (MONEY009) apply to all of src/finance_app,
since adapters may see outside floats (Plaid) but must never parse TOML tax tables into floats.

Usage: uv run python scripts/money_lint.py [--global-only] [PATH ...]
"""

import ast
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src/finance_app"
ALL_RULE_TARGETS = [SRC / "domain", SRC / "services"]
GLOBAL_CODES = frozenset({"MONEY009"})

FIX = {
    "MONEY001": "float literal. Write Decimal('0.11') for rates; amounts are Money.",
    "MONEY002": "float type. Amounts are Money (integer cents); rates are Decimal. "
    "Adapters convert outside floats with Decimal(str(value)).",
    "MONEY003": "round() rounds half to even. Use Money.from_decimal / scale / monthly "
    "(ROUND_HALF_UP).",
    "MONEY004": "rounding without ROUND_HALF_UP; quantize/to_integral default to the context "
    "(half even). Pass ROUND_HALF_UP, or use Money.from_decimal / scale.",
    "MONEY005": "int() truncates toward zero. Use Money.from_decimal / scale / monthly to get "
    "cents; int() is allowed only on a literal.",
    "MONEY006": "changes the decimal context's rounding away from ROUND_HALF_UP.",
    "MONEY007": "/, //, % or divmod on cents gives a float or floors. Use Money.scale / "
    "monthly / allocate.",
    "MONEY008": "math.floor/ceil/trunc do not round half up. Use Money methods.",
    "MONEY009": "TOML floats. Use tomllib.load/loads(..., parse_float=Decimal) so tax numbers "
    "stay exact.",
}

# Rounding methods -> index of their positional `rounding` argument.
_ROUNDING_METHODS = {
    "quantize": 1,
    "to_integral": 0,
    "to_integral_value": 0,
    "to_integral_exact": 0,
}
_CONTEXT_FACTORIES = {"Context", "localcontext"}
_MATH_ROUNDERS = {"floor", "ceil", "trunc"}
_TOML_LOADERS = {"load", "loads"}
_CENTS_DIVISIONS = (ast.Div, ast.FloorDiv, ast.Mod)


def _name_of(node: ast.expr) -> str | None:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _is_cents(node: ast.expr) -> bool:
    return isinstance(node, ast.Attribute) and node.attr == "cents"


def _mentions_float(expression: str) -> bool:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        return False
    return any(isinstance(n, ast.Name) and n.id == "float" for n in ast.walk(tree))


class _Visitor(ast.NodeVisitor):
    def __init__(self, global_only: bool) -> None:
        self.global_only = global_only
        self.found: list[tuple[int, int, str]] = []
        self._allowed_float_names: set[int] = set()
        self._checked_loader_calls: set[int] = set()
        # Import aliases, so `import math as m` / `from tomllib import loads as l` are seen.
        self._modules: dict[str, str] = {}  # local name -> module
        self._imported: dict[str, tuple[str, str]] = {}  # local name -> (module, name)

    # --- name resolution ---------------------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.asname:
                self._modules[alias.asname] = alias.name
            else:
                top = alias.name.split(".")[0]
                self._modules[top] = top
            self._imported.pop(alias.asname or alias.name.split(".")[0], None)

    def _module_of(self, node: ast.expr) -> str | None:
        """The module a bare name refers to; a name never imported counts as itself."""
        if not isinstance(node, ast.Name) or node.id in self._imported:
            return None
        return self._modules.get(node.id, node.id)

    def _qualified(self, node: ast.expr) -> tuple[str, str] | None:
        """(module, name) for `module.name`, or for a name from `from module import name`."""
        if isinstance(node, ast.Attribute):
            module = self._module_of(node.value)
            return (module, node.attr) if module else None
        if isinstance(node, ast.Name):
            return self._imported.get(node.id)
        return None

    def _is_toml_loader(self, node: ast.expr) -> bool:
        qualified = self._qualified(node)
        return qualified is not None and qualified[0] == "tomllib" and qualified[1] in _TOML_LOADERS

    def _is_half_up(self, node: ast.expr | None) -> bool:
        """decimal.ROUND_HALF_UP however it is spelled: bare, `decimal.`, or imported `as` X."""
        if node is None:
            return False
        if isinstance(node, ast.Name) and node.id not in self._imported:
            return node.id == "ROUND_HALF_UP"
        return self._qualified(node) == ("decimal", "ROUND_HALF_UP")

    def _is_decimal_type(self, node: ast.expr | None) -> bool:
        if node is None:
            return False
        if isinstance(node, ast.Name) and node.id == "Decimal" and node.id not in self._imported:
            return True
        return self._qualified(node) == ("decimal", "Decimal")

    def _add(self, node: ast.expr | ast.stmt, code: str) -> None:
        if self.global_only and code not in GLOBAL_CODES:
            return
        self.found.append((node.lineno, node.col_offset + 1, code))

    # --- MONEY001 / MONEY002 -----------------------------------------------------------

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, float):
            self._add(node, "MONEY001")

    def visit_Name(self, node: ast.Name) -> None:
        if node.id == "float" and id(node) not in self._allowed_float_names:
            self._add(node, "MONEY002")
        imported = self._imported.get(node.id)
        resolved = imported[1] if imported else node.id
        if resolved == "round" and isinstance(node.ctx, ast.Load):
            # round passed around uncalled (map(round, xs), r = round) still rounds half even
            self._add(node, "MONEY003")
        self._check_uncalled_loader(node)

    def _check_uncalled_loader(self, node: ast.expr) -> None:
        # A loader passed around (parse = tomllib.loads) can't have its parse_float checked.
        if self._is_toml_loader(node) and id(node) not in self._checked_loader_calls:
            self._add(node, "MONEY009")

    def _check_annotation(self, annotation: ast.expr | None) -> None:
        if annotation is None:
            return
        for node in ast.walk(annotation):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and _mentions_float(node.value)
            ):
                self._add(node, "MONEY002")

    def visit_arg(self, node: ast.arg) -> None:
        self._check_annotation(node.annotation)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_annotation(node.returns)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_annotation(node.returns)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._check_annotation(node.annotation)
        self._check_rounding_assignment([node.target], node.value)
        self.generic_visit(node)

    # --- MONEY006 assignments ------------------------------------------------------------

    def _check_rounding_assignment(
        self, targets: Iterable[ast.expr], value: ast.expr | None
    ) -> None:
        for target in targets:
            if (
                isinstance(target, ast.Attribute)
                and target.attr == "rounding"
                and not self._is_half_up(value)
            ):
                self._add(target, "MONEY006")

    def visit_Assign(self, node: ast.Assign) -> None:
        self._check_rounding_assignment(node.targets, node.value)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._check_rounding_assignment([node.target], None)
        if isinstance(node.op, _CENTS_DIVISIONS) and (
            _is_cents(node.target) or _is_cents(node.value)
        ):
            self._add(node, "MONEY007")
        self.generic_visit(node)

    # --- MONEY007 / MONEY008 -------------------------------------------------------------

    def visit_BinOp(self, node: ast.BinOp) -> None:
        is_formatting = isinstance(node.op, ast.Mod) and (
            isinstance(node.left, ast.JoinedStr)
            or (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str))
        )
        if (
            isinstance(node.op, _CENTS_DIVISIONS)
            and not is_formatting
            and (_is_cents(node.left) or _is_cents(node.right))
        ):
            self._add(node, "MONEY007")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        qualified = self._qualified(node)
        if qualified is not None and qualified[0] == "math" and qualified[1] in _MATH_ROUNDERS:
            self._add(node, "MONEY008")
        if qualified == ("builtins", "float"):
            self._add(node, "MONEY002")
        if (
            node.attr == "round"
            and isinstance(node.value, ast.Name)
            and node.value.id in self._modules
            and node.value.id not in self._imported
        ):
            # np.round / builtins.round, called or not: module-level rounding is half even
            self._add(node, "MONEY003")
        self._check_uncalled_loader(node)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        names = {alias.name for alias in node.names}
        if node.module == "math" and names & _MATH_ROUNDERS:
            self._add(node, "MONEY008")
        if node.module == "builtins" and "float" in names:
            self._add(node, "MONEY002")
        for alias in node.names:
            local = alias.asname or alias.name
            self._modules.pop(local, None)
            if node.module:
                self._imported[local] = (node.module, alias.name)

    # --- calls: MONEY002 isinstance, 003, 004, 005, 006, 009 -------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        name = _name_of(func)
        qualified = self._qualified(func)
        if isinstance(func, ast.Name) and qualified is not None:
            name = qualified[1]  # `from m import x as y; y()` is a call to x
        is_builtin_call = (
            isinstance(func, ast.Name) and (qualified is None or qualified[0] == "builtins")
        ) or (isinstance(func, ast.Attribute) and self._module_of(func.value) == "builtins")

        if name == "isinstance" and is_builtin_call and len(node.args) == 2:
            # A guard that *rejects* floats is fine: isinstance(v, float).
            for sub in ast.walk(node.args[1]):
                if isinstance(sub, ast.Name) and sub.id == "float":
                    self._allowed_float_names.add(id(sub))

        if name == "round" and (is_builtin_call or isinstance(func, ast.Name)):
            self._add(node, "MONEY003")

        if isinstance(func, ast.Attribute) and func.attr in _ROUNDING_METHODS:
            position = _ROUNDING_METHODS[func.attr]
            rounding = _keyword(node, "rounding")
            if rounding is None and len(node.args) > position:
                rounding = node.args[position]
            if not self._is_half_up(rounding):
                self._add(node, "MONEY004")

        if (
            name == "int"
            and is_builtin_call
            and node.args
            and not isinstance(node.args[0], ast.Constant)
        ):
            self._add(node, "MONEY005")

        if name in _CONTEXT_FACTORIES:
            rounding = _keyword(node, "rounding")
            if rounding is not None and not self._is_half_up(rounding):
                self._add(node, "MONEY006")

        if name == "divmod" and is_builtin_call and any(_is_cents(arg) for arg in node.args):
            self._add(node, "MONEY007")

        if self._is_toml_loader(func):
            self._checked_loader_calls.add(id(func))
            if not self._is_decimal_type(_keyword(node, "parse_float")):
                self._add(node, "MONEY009")

        self.generic_visit(node)


def lint_file(path: Path, *, global_only: bool = False) -> list[str]:
    visitor = _Visitor(global_only)
    visitor.visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
    return [
        f"{path}:{line}:{col}: {code} {FIX[code]} (ADR-0003)"
        for line, col, code in sorted(set(visitor.found))
    ]


def _python_files(targets: Iterable[Path]) -> list[Path]:
    return sorted(
        file
        for target in targets
        for file in ([target] if target.is_file() else target.rglob("*.py"))
    )


def _label(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def main(argv: list[str]) -> int:
    global_only = "--global-only" in argv
    paths = [Path(arg) for arg in argv if arg != "--global-only"]

    if paths:
        files = _python_files(paths)
        problems = [p for f in files for p in lint_file(f, global_only=global_only)]
        rules = "global rules" if global_only else "all rules"
        summary = f"{rules} on {len(files)} files ({', '.join(map(_label, paths))})"
    else:
        all_rule_files = _python_files(ALL_RULE_TARGETS)
        global_files = [f for f in _python_files([SRC]) if f not in set(all_rule_files)]
        problems = [p for f in all_rule_files for p in lint_file(f)]
        problems += [p for f in global_files for p in lint_file(f, global_only=True)]
        summary = (
            f"all rules on {len(all_rule_files)} files "
            f"({', '.join(map(_label, ALL_RULE_TARGETS))}); "
            f"global rules on {len(global_files)} more files in {_label(SRC)}"
        )

    for problem in problems:
        print(problem)
    print(f"{len(problems)} money problem(s): {summary}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
