"""Правила уровня файла: SLOC, импорты, докстринги, try/cast/parents, дубли, константы."""

from __future__ import annotations

import ast
import tokenize
from collections import Counter
from io import StringIO
from pathlib import Path

from structure.limits import Limits
from structure.rules_class import is_named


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


def docstring_issue(path: Path, node: ast.AST, max_lines: int) -> str | None:
    if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    doc = ast.get_docstring(node, clean=False)
    lines = [] if doc is None else [line for line in doc.splitlines() if line.strip()]
    if len(lines) <= max_lines:
        return None
    name = getattr(node, "name", "<module>")
    line_no = getattr(node, "lineno", 1)
    return f"{path}:{line_no}: docstring {name} ({len(lines)} > {max_lines} строк)"


def check_docstrings(path: Path, tree: ast.AST, max_lines: int) -> list[str]:
    found = (docstring_issue(path, node, max_lines) for node in ast.walk(tree))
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


def check_path_parents(path: Path, tree: ast.AST, allowed: frozenset[str]) -> list[str]:
    if path.name in allowed:
        return []
    return [
        f"{path}:{node.lineno}: запрещён хардкод Path(__file__).parents — бери путь из конфига"
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and is_path_file_parents(node)
    ][:1]


def check_exception_and_cast_budget(path: Path, tree: ast.AST, limits: Limits) -> list[str]:
    tries = [n for n in ast.walk(tree) if isinstance(n, (ast.Try, ast.TryStar))]
    issues: list[str] = []
    if len(tries) > limits.max_try_per_file:
        issues.append(f"{path}:{tries[0].lineno}: {len(tries)} try > {limits.max_try_per_file}")
    issues.extend(
        f"{path}:{node.lineno}: {len(node.handlers)} except > {limits.max_except_handlers}"
        for node in tries
        if len(node.handlers) > limits.max_except_handlers
    )
    casts = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and is_named(n.func, "cast")]
    if len(casts) > limits.max_casts_per_file:
        issues.append(f"{path}:{casts[0].lineno}: {len(casts)} cast > {limits.max_casts_per_file}")
    return issues


def node_windows(node: ast.AST, min_stmts: int) -> list[tuple[tuple[str, ...], int]]:
    body = None if isinstance(node, (ast.ClassDef, ast.Module)) else getattr(node, "body", None)
    if not isinstance(body, list) or len(body) < min_stmts:
        return []
    dumps = [ast.dump(stmt, include_attributes=False) for stmt in body]
    return [
        (tuple(dumps[i : i + min_stmts]), getattr(body[i], "lineno", 1))
        for i in range(len(body) - min_stmts + 1)
    ]


def block_windows(tree: ast.AST, min_stmts: int) -> list[tuple[tuple[str, ...], int]]:
    return [win for node in ast.walk(tree) for win in node_windows(node, min_stmts)]


def check_duplicate_blocks(path: Path, tree: ast.AST, min_stmts: int) -> list[str]:
    if min_stmts <= 0:
        return []
    seen: dict[tuple[str, ...], int] = {}
    reported: set[tuple[str, ...]] = set()
    issues: list[str] = []
    for window, line_no in block_windows(tree, min_stmts):
        if window not in seen:
            seen[window] = line_no
        elif window not in reported:
            reported.add(window)
            issues.append(
                f"{path}:{line_no}: дубль блока из {min_stmts} операторов "
                f"(совпадает со строкой {seen[window]})"
            )
    return issues


def is_constant_value(value: ast.expr) -> bool:
    if isinstance(value, (ast.Constant, ast.Tuple, ast.List)):
        return True
    return (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Attribute)
        and value.func.attr == "compile"
        and isinstance(value.func.value, ast.Name)
        and value.func.value.id == "re"
    )


def is_all_assign(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Assign)
        and isinstance(node.value, (ast.List, ast.Tuple))
        and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
    )


def str_elements(value: ast.expr) -> set[str]:
    if not isinstance(value, (ast.List, ast.Tuple)):
        return set()
    return {e.value for e in value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}


def exported_names(tree: ast.Module) -> set[str]:
    for node in tree.body:
        if isinstance(node, ast.Assign) and is_all_assign(node):
            return str_elements(node.value)
    return set()


def constant_name(node: ast.stmt, exports: set[str]) -> str | None:
    if not isinstance(node, ast.Assign) or len(node.targets) != 1:
        return None
    target = node.targets[0]
    if not isinstance(target, ast.Name) or target.id in exports or not target.id.isupper():
        return None
    if target.id in {"__all__", "SCHEMA", "VERSION"} or not is_constant_value(node.value):
        return None
    return target.id


def check_module_constants(
    path: Path, tree: ast.AST, enabled: bool, imported_elsewhere: set[str]
) -> list[str]:
    if not enabled or not isinstance(tree, ast.Module):
        return []
    exports = exported_names(tree) | imported_elsewhere
    loads = Counter(
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    )
    issues: list[str] = []
    for node in tree.body:
        name = constant_name(node, exports)
        if name is not None and loads[name] <= 1:
            issues.append(
                f"{path}:{node.lineno}: одноразовая константа {name} в корне "
                "— вынеси в конфиг или используй по месту"
            )
    return issues
