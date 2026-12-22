"""T01 open #7: every public domain class has an entry in docs/glossary.md."""

import importlib
import pkgutil
import re
from pathlib import Path

from finance_app import domain

GLOSSARY = Path(__file__).resolve().parents[3] / "docs" / "glossary.md"


def _public_classes() -> set[str]:
    names = [m.name for m in pkgutil.walk_packages(domain.__path__, "finance_app.domain.")]
    return {
        name
        for module in map(importlib.import_module, names)
        for name, value in vars(module).items()
        if isinstance(value, type)
        and value.__module__ == module.__name__
        and not name.startswith("_")
    }


def test_every_public_domain_class_is_in_the_glossary() -> None:
    classes = _public_classes()
    assert {"Money", "CategoryActual", "TaxYearTable", "TransactionSource"} <= classes
    in_code = set(re.findall(r"`(\w+)", GLOSSARY.read_text(encoding="utf-8")))
    assert sorted(classes - in_code) == []
