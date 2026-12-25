"""Загрузка правил из YAML и обход дерева проекта."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
from typing import cast

from structure.config import Limits
from structure.rules import FileContext, Rule


def resolve_rule(path: str) -> Rule:
    mod, _, attr = path.rpartition(".")
    return cast(Rule, getattr(importlib.import_module(mod), attr))


def imported_in_file(py_file: Path) -> set[str]:
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr.isupper()}
    return names | attrs


def collect_imported(root: Path) -> set[str]:
    base = root.parent if root.is_file() else root
    files = (p for p in base.rglob("*.py") if "__pycache__" not in p.parts)
    return set().union(*(imported_in_file(p) for p in files))


def check_file(
    path: Path, limits: Limits, rules: tuple[Rule, ...], imported: set[str]
) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    ctx = FileContext(path, text, ast.parse(text, filename=str(path)), limits, imported)
    return [issue for rule in rules for issue in rule(ctx)]


def context_roots(root: Path) -> list[Path]:
    if root.name == "src" and root.is_dir():
        return [c for c in sorted(root.iterdir()) if c.is_dir()]
    srcs = [p for p in sorted(root.rglob("src")) if p.is_dir()]
    return [c for s in srcs for c in sorted(s.iterdir()) if c.is_dir()] or [root]


def check_dir(
    directory: Path, ctx: Path, limits: Limits, rules: tuple[Rule, ...], imported: set[str]
) -> list[str]:
    issues: list[str] = []
    depth = len(directory.relative_to(ctx).parts)
    if limits.max_dir_depth > 0 and depth > limits.max_dir_depth:
        issues.append(f"{directory}: глубина {depth} > {limits.max_dir_depth}")
    files = sorted(f for f in directory.iterdir() if f.suffix == ".py" and f.name != "__init__.py")
    if limits.max_files_per_dir > 0 and len(files) > limits.max_files_per_dir:
        issues.append(f"{directory}: {len(files)} файлов > {limits.max_files_per_dir}")
    return issues + [i for f in files for i in check_file(f, limits, rules, imported)]


def check_tree(root: Path, limits: Limits) -> list[str]:
    rules = tuple(resolve_rule(p) for p in limits.rules)
    imported = collect_imported(root)
    if root.is_file():
        return check_file(root, limits, rules, imported)
    issues: list[str] = []
    if root.name == "src":
        top = sorted(f for f in root.iterdir() if f.suffix == ".py" and f.name != "__init__.py")
        issues.extend(i for f in top for i in check_file(f, limits, rules, imported))
    for ctx in context_roots(root):
        dirs = sorted(d for d in [ctx, *ctx.rglob("*")] if d.is_dir() and d.name != "__pycache__")
        issues.extend(i for d in dirs for i in check_dir(d, ctx, limits, rules, imported))
    return issues
