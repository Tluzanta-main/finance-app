"""T00 smoke test: every module imports, so the stubs stay importable as tickets land."""

import importlib
import pkgutil

import finance_app


def test_every_module_imports() -> None:
    names = [m.name for m in pkgutil.walk_packages(finance_app.__path__, "finance_app.")]
    assert names, "no modules found"
    for name in names:
        importlib.import_module(name)
