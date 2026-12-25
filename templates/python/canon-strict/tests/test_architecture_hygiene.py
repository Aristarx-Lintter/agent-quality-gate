"""Дублирующая проверка структуры и архитектурных инвариантов в pytest (профиль canon-strict)."""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def load_checker() -> ModuleType:
    path = REPO / "scripts" / "check_structure.py"
    spec = importlib.util.spec_from_file_location("check_structure", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_structure_rules_clean() -> None:
    checker = load_checker()
    limits = checker.load_limits(REPO / "setup.cfg")
    assert checker.check_tree(REPO / "src", limits) == []


def test_src_has_no_print() -> None:
    calls = [
        f"{path.relative_to(REPO)}:{node.lineno}"
        for path in sorted((REPO / "src").rglob("*.py"))
        if "__pycache__" not in path.parts
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "print"
    ]
    assert calls == []
