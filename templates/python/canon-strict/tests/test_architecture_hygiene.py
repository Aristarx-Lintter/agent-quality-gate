"""Дублирующая проверка структуры и архитектурных инвариантов в pytest (профиль canon-strict)."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path
from types import ModuleType


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_checker() -> ModuleType:
    scripts_dir = str(repo_root() / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    return importlib.import_module("check_structure")


def test_structure_rules_clean() -> None:
    root = repo_root()
    checker = load_checker()
    limits = checker.load_limits(root / "config" / "structure.yaml")
    assert checker.check_tree(root / "src", limits) == []
    assert checker.check_tree(root / "scripts", limits) == []


def test_src_has_no_print() -> None:
    root = repo_root()
    calls = [
        f"{path.relative_to(root)}:{node.lineno}"
        for path in sorted((root / "src").rglob("*.py"))
        if "__pycache__" not in path.parts
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "print"
    ]
    assert calls == []
