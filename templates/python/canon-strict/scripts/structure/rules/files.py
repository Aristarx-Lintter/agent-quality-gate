"""Правила уровня файла: SLOC, импорты, комменты, докстринги, Path(__file__).parents."""

from __future__ import annotations

import ast
import tokenize
from io import StringIO
from pathlib import Path

from structure.rules import FileContext, is_named


def count_imports(tree: ast.AST) -> int:
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module or ".")
    return len(modules)


def count_code_and_comments(text: str) -> tuple[int, int]:
    code_lines: set[int] = set()
    comment_lines: set[int] = set()
    ignored = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}
    for tok in tokenize.generate_tokens(StringIO(text).readline):
        if tok.type == tokenize.COMMENT:
            comment_lines.add(tok.start[0])
        elif tok.type not in ignored:
            code_lines.add(tok.start[0])
    return len(code_lines), len(comment_lines)


def check_size_and_imports(ctx: FileContext) -> list[str]:
    sloc, comments = count_code_and_comments(ctx.text)
    issues: list[str] = []
    if ctx.limits.max_file_sloc > 0 and sloc > ctx.limits.max_file_sloc:
        issues.append(f"{ctx.path}: {sloc} SLOC > {ctx.limits.max_file_sloc}")
    imports = count_imports(ctx.tree)
    if ctx.limits.max_file_imports > 0 and imports > ctx.limits.max_file_imports:
        issues.append(f"{ctx.path}: {imports} импортов > {ctx.limits.max_file_imports}")
    ratio = comments / max(sloc + comments, 1)
    if ctx.limits.max_comment_ratio > 0 and sloc >= 20 and ratio > ctx.limits.max_comment_ratio:
        issues.append(
            f"{ctx.path}: доля комментариев {ratio:.0%} > {ctx.limits.max_comment_ratio:.0%}"
        )
    return issues


def docstring_issue(path: Path, node: ast.AST, max_lines: int) -> str | None:
    if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    doc = ast.get_docstring(node, clean=False)
    lines = [] if doc is None else [line for line in doc.splitlines() if line.strip()]
    if len(lines) <= max_lines:
        return None
    name = getattr(node, "name", "<module>")
    return f"{path}:{getattr(node, 'lineno', 1)}: docstring {name} ({len(lines)} > {max_lines})"


def check_docstrings(ctx: FileContext) -> list[str]:
    max_lines = ctx.limits.max_docstring_lines
    if max_lines <= 0:
        return []
    found = (docstring_issue(ctx.path, node, max_lines) for node in ast.walk(ctx.tree))
    return [issue for issue in found if issue is not None]


def is_path_file_parents(node: ast.AST) -> bool:
    if not (isinstance(node, ast.Attribute) and node.attr == "parents"):
        return False
    call = node.value
    return (
        isinstance(call, ast.Call)
        and is_named(call.func, "Path")
        and len(call.args) == 1
        and isinstance(call.args[0], ast.Name)
        and call.args[0].id == "__file__"
    )


def check_path_parents(ctx: FileContext) -> list[str]:
    if ctx.path.name in ctx.limits.allow_parents_files:
        return []
    return [
        f"{ctx.path}:{node.lineno}: запрещён хардкод Path(__file__).parents — бери путь из конфига"
        for node in ast.walk(ctx.tree)
        if isinstance(node, ast.Attribute) and is_path_file_parents(node)
    ][:1]
