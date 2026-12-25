"""Обход дерева проекта и запуск всех правил [structure]."""

from __future__ import annotations

import ast
from pathlib import Path

from structure.limits import Limits
from structure.rules_class import check_classes
from structure.rules_file import (
    check_docstrings,
    check_duplicate_blocks,
    check_exception_and_cast_budget,
    check_module_constants,
    check_path_parents,
    count_code_and_comments,
    count_imports,
)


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
    path: Path, limits: Limits, imported_elsewhere: set[str] | None = None
) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    tree = ast.parse(text, filename=str(path))
    sloc, comments = count_code_and_comments(text)
    issues: list[str] = []
    if sloc > limits.max_file_sloc:
        issues.append(f"{path}: {sloc} SLOC > {limits.max_file_sloc}")
    imports = count_imports(tree)
    if imports > limits.max_file_imports:
        issues.append(f"{path}: {imports} импортов > {limits.max_file_imports}")
    if sloc >= 20 and comments / max(sloc + comments, 1) > limits.max_comment_ratio:
        ratio = comments / (sloc + comments)
        issues.append(f"{path}: доля комментариев {ratio:.0%} > {limits.max_comment_ratio:.0%}")
    issues.extend(check_path_parents(path, tree, limits.allow_parents_files))
    issues.extend(check_docstrings(path, tree, limits.max_docstring_lines))
    issues.extend(check_classes(path, tree, limits))
    issues.extend(check_exception_and_cast_budget(path, tree, limits))
    issues.extend(check_duplicate_blocks(path, tree, limits.min_duplicate_stmts))
    issues.extend(
        check_module_constants(
            path, tree, limits.ban_single_use_constants, imported_elsewhere or set()
        )
    )
    return issues


def context_roots(root: Path) -> list[Path]:
    if root.name == "src" and root.is_dir():
        return [child for child in sorted(root.iterdir()) if child.is_dir()]
    src_dirs = sorted(p for p in root.rglob("src") if p.is_dir())
    if not src_dirs:
        return [root]
    return [child for src in src_dirs for child in sorted(src.iterdir()) if child.is_dir()]


def check_directory(
    directory: Path, ctx: Path, limits: Limits, imported: set[str]
) -> list[str]:
    issues: list[str] = []
    depth = len(directory.relative_to(ctx).parts)
    if depth > limits.max_dir_depth:
        issues.append(f"{directory}: глубина папок {depth} > {limits.max_dir_depth}")
    py_files = [f for f in directory.iterdir() if f.suffix == ".py" and f.name != "__init__.py"]
    if len(py_files) > limits.max_files_per_dir:
        issues.append(f"{directory}: {len(py_files)} файлов > {limits.max_files_per_dir}")
    for py_file in sorted(py_files):
        issues.extend(check_file(py_file, limits, imported))
    return issues


def check_context(ctx: Path, limits: Limits, imported: set[str]) -> list[str]:
    dirs = [ctx, *(p for p in ctx.rglob("*") if p.is_dir() and p.name != "__pycache__")]
    return [
        issue
        for directory in sorted(dirs)
        for issue in check_directory(directory, ctx, limits, imported)
    ]


def check_tree(root: Path, limits: Limits) -> list[str]:
    imported = collect_imported_names(root)
    if root.is_file():
        return check_file(root, limits, imported)
    issues: list[str] = []
    if root.name == "src" and root.is_dir():
        top_py = [f for f in root.iterdir() if f.suffix == ".py" and f.name != "__init__.py"]
        for py_file in sorted(top_py):
            issues.extend(check_file(py_file, limits, imported))
    for ctx in context_roots(root):
        issues.extend(check_context(ctx, limits, imported))
    return issues
