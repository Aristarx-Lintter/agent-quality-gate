"""Правила уровня файла: SLOC, импорты, комменты, докстринги, Path(__file__).parents."""

from __future__ import annotations

import ast
import tokenize
from io import StringIO
from pathlib import Path

from structure.rules import FileContext, is_named


def count_imports(tree: ast.AST) -> int:
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module or "." for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    return len(mods)


def count_code_and_comments(text: str) -> tuple[int, int]:
    skip = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}
    tokens = list(tokenize.generate_tokens(StringIO(text).readline))
    code = {t.start[0] for t in tokens if t.type not in skip and t.type != tokenize.COMMENT}
    comments = {t.start[0] for t in tokens if t.type == tokenize.COMMENT}
    return len(code), len(comments)


def check_size_and_imports(ctx: FileContext) -> list[str]:
    sloc, comments = count_code_and_comments(ctx.text)
    lim, issues = ctx.limits, []
    if lim.max_file_sloc > 0 and sloc > lim.max_file_sloc:
        issues.append(f"{ctx.path}: {sloc} SLOC > {lim.max_file_sloc}")
    imports = count_imports(ctx.tree)
    if lim.max_file_imports > 0 and imports > lim.max_file_imports:
        issues.append(f"{ctx.path}: {imports} импортов > {lim.max_file_imports}")
    ratio = comments / max(sloc + comments, 1)
    if lim.max_comment_ratio > 0 and sloc >= 20 and ratio > lim.max_comment_ratio:
        issues.append(f"{ctx.path}: комменты {ratio:.0%} > {lim.max_comment_ratio:.0%}")
    return issues


def docstring_issue(path: Path, node: ast.AST, max_lines: int) -> str | None:
    if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    doc = ast.get_docstring(node, clean=False)
    count = 0 if doc is None else sum(bool(line.strip()) for line in doc.splitlines())
    if count <= max_lines:
        return None
    name = getattr(node, "name", "<module>")
    return f"{path}:{getattr(node, 'lineno', 1)}: docstring {name} ({count} > {max_lines})"


def check_docstrings(ctx: FileContext) -> list[str]:
    lim = ctx.limits.max_docstring_lines
    if lim <= 0:
        return []
    found = (docstring_issue(ctx.path, n, lim) for n in ast.walk(ctx.tree))
    return [issue for issue in found if issue is not None]


def is_file_parents(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "parents"
        and isinstance(node.value, ast.Call)
        and is_named(node.value.func, "Path")
        and len(node.value.args) == 1
        and is_named(node.value.args[0], "__file__")
    )


def check_path_parents(ctx: FileContext) -> list[str]:
    if ctx.path.name in ctx.limits.allow_parents_files:
        return []
    return [
        f"{ctx.path}:{n.lineno}: хардкод Path(__file__).parents — бери путь из конфига"
        for n in ast.walk(ctx.tree)
        if isinstance(n, ast.Attribute) and is_file_parents(n)
    ][:1]
