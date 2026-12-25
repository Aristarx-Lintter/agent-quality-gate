"""Динамическая загрузка правил из YAML и обход дерева проекта."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
from typing import cast

from structure.config import Limits
from structure.rules import FileContext, Rule


def resolve_rule(dotted_path: str) -> Rule:
    module_name, _, attr = dotted_path.rpartition(".")
    target = getattr(importlib.import_module(module_name), attr)
    return cast(Rule, target)


def imported_names_in_file(py_file: Path) -> set[str]:
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Attribute) and node.attr.isupper():
            names.add(node.attr)
    return names


def collect_imported_names(root: Path) -> set[str]:
    search_root = root.parent if root.is_file() else root
    names: set[str] = set()
    for py_file in search_root.rglob("*.py"):
        if "__pycache__" not in py_file.parts:
            names |= imported_names_in_file(py_file)
    return names


def check_file(
    path: Path, limits: Limits, rules: tuple[Rule, ...], imported: set[str] | None = None
) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    ctx = FileContext(path, text, ast.parse(text, filename=str(path)), limits, imported or set())
    return [issue for rule in rules for issue in rule(ctx)]


def context_roots(root: Path) -> list[Path]:
    if root.name == "src" and root.is_dir():
        return [child for child in sorted(root.iterdir()) if child.is_dir()]
    src_dirs = sorted(p for p in root.rglob("src") if p.is_dir())
    if not src_dirs:
        return [root]
    return [child for src in src_dirs for child in sorted(src.iterdir()) if child.is_dir()]


def check_directory(
    directory: Path, ctx: Path, limits: Limits, rules: tuple[Rule, ...], imported: set[str]
) -> list[str]:
    issues: list[str] = []
    depth = len(directory.relative_to(ctx).parts)
    if limits.max_dir_depth > 0 and depth > limits.max_dir_depth:
        issues.append(f"{directory}: глубина папок {depth} > {limits.max_dir_depth}")
    py_files = [f for f in directory.iterdir() if f.suffix == ".py" and f.name != "__init__.py"]
    if limits.max_files_per_dir > 0 and len(py_files) > limits.max_files_per_dir:
        issues.append(f"{directory}: {len(py_files)} файлов > {limits.max_files_per_dir}")
    for py_file in sorted(py_files):
        issues.extend(check_file(py_file, limits, rules, imported))
    return issues


def check_context(
    ctx: Path, limits: Limits, rules: tuple[Rule, ...], imported: set[str]
) -> list[str]:
    dirs = [ctx, *(p for p in ctx.rglob("*") if p.is_dir() and p.name != "__pycache__")]
    return [
        issue
        for directory in sorted(dirs)
        for issue in check_directory(directory, ctx, limits, rules, imported)
    ]


def check_tree(root: Path, limits: Limits) -> list[str]:
    rules = tuple(resolve_rule(path) for path in limits.rules)
    imported = collect_imported_names(root)
    if root.is_file():
        return check_file(root, limits, rules, imported)
    issues: list[str] = []
    if root.name == "src" and root.is_dir():
        top_py = [f for f in root.iterdir() if f.suffix == ".py" and f.name != "__init__.py"]
        for py_file in sorted(top_py):
            issues.extend(check_file(py_file, limits, rules, imported))
    for ctx in context_roots(root):
        issues.extend(check_context(ctx, limits, rules, imported))
    return issues
