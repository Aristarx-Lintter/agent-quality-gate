"""Дублирующая проверка структуры и архитектурных инвариантов в pytest (canon-strict)."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path


def root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_structure_rules_clean() -> None:
    scripts = str(root() / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    checker = importlib.import_module("check_structure")
    limits = checker.load_limits(root() / "config" / "structure.yaml")
    assert checker.check_tree(root() / "src", limits) == []
    assert checker.check_tree(root() / "scripts", limits) == []


def test_src_has_no_print() -> None:
    calls = [
        f"{p.relative_to(root())}:{n.lineno}"
        for p in sorted((root() / "src").rglob("*.py"))
        if "__pycache__" not in p.parts
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"
    ]
    assert calls == []
