"""Анти-бойлерплейт: бюджет try/except и cast, дубли блоков, одноразовые константы."""

from __future__ import annotations

import ast
from collections import Counter

from structure.rules import FileContext, is_named


def check_exceptions_and_casts(ctx: FileContext) -> list[str]:
    lim = ctx.limits
    tries = [n for n in ast.walk(ctx.tree) if isinstance(n, (ast.Try, ast.TryStar))]
    casts = [n for n in ast.walk(ctx.tree) if isinstance(n, ast.Call) and is_named(n.func, "cast")]
    issues = [
        f"{ctx.path}:{n.lineno}: {len(n.handlers)} except > {lim.max_except_handlers}"
        for n in tries
        if lim.max_except_handlers > 0 and len(n.handlers) > lim.max_except_handlers
    ]
    if lim.max_try_per_file > 0 and len(tries) > lim.max_try_per_file:
        issues.append(f"{ctx.path}:{tries[0].lineno}: {len(tries)} try > {lim.max_try_per_file}")
    if lim.max_casts_per_file > 0 and len(casts) > lim.max_casts_per_file:
        issues.append(f"{ctx.path}:{casts[0].lineno}: {len(casts)} cast > {lim.max_casts_per_file}")
    return issues


def node_windows(node: ast.AST, size: int) -> list[tuple[tuple[str, ...], int]]:
    body = None if isinstance(node, (ast.ClassDef, ast.Module)) else getattr(node, "body", None)
    if not isinstance(body, list) or len(body) < size:
        return []
    dumps = [ast.dump(s, include_attributes=False) for s in body]
    return [
        (tuple(dumps[i : i + size]), getattr(body[i], "lineno", 1))
        for i in range(len(body) - size + 1)
    ]


def check_duplicate_blocks(ctx: FileContext) -> list[str]:
    size = ctx.limits.min_duplicate_stmts
    if size <= 0:
        return []
    seen: dict[tuple[str, ...], int] = {}
    reported: set[tuple[str, ...]] = set()
    issues: list[str] = []
    for win, line in (w for n in ast.walk(ctx.tree) for w in node_windows(n, size)):
        if win not in seen:
            seen[win] = line
        elif win not in reported:
            reported.add(win)
            issues.append(f"{ctx.path}:{line}: дубль {size} операторов (строка {seen[win]})")
    return issues


def is_const_expr(val: ast.expr) -> bool:
    return isinstance(val, (ast.Constant, ast.Tuple, ast.List)) or (
        isinstance(val, ast.Call)
        and isinstance(val.func, ast.Attribute)
        and val.func.attr == "compile"
        and is_named(val.func.value, "re")
    )


def str_values(val: ast.expr) -> set[str]:
    if not isinstance(val, (ast.List, ast.Tuple)):
        return set()
    return {e.value for e in val.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}


def exported_names(tree: ast.Module) -> set[str]:
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(is_named(t, "__all__") for t in n.targets):
            return str_values(n.value)
    return set()


def check_module_constants(ctx: FileContext) -> list[str]:
    if not ctx.limits.ban_single_use_constants or not isinstance(ctx.tree, ast.Module):
        return []
    ignored = set(ctx.limits.ignore_constants) | {"__all__"}
    skipped = exported_names(ctx.tree) | ctx.imported | ignored
    loads = Counter(
        n.id for n in ast.walk(ctx.tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    )
    return [
        f"{ctx.path}:{n.lineno}: одноразовая константа {n.targets[0].id} в корне"
        for n in ctx.tree.body
        if isinstance(n, ast.Assign)
        and len(n.targets) == 1
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id.isupper()
        and n.targets[0].id not in skipped
        and is_const_expr(n.value)
        and loads[n.targets[0].id] <= 1
    ]
