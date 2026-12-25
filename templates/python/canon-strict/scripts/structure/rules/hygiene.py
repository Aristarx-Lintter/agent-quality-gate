"""Правила анти-бойлерплейта: бюджет try/except и cast, дубли блоков, одноразовые константы."""

from __future__ import annotations

import ast
from collections import Counter

from structure.rules import FileContext, is_named


def check_exceptions_and_casts(ctx: FileContext) -> list[str]:
    tries = [n for n in ast.walk(ctx.tree) if isinstance(n, (ast.Try, ast.TryStar))]
    issues: list[str] = []
    max_try, max_exc = ctx.limits.max_try_per_file, ctx.limits.max_except_handlers
    if max_try > 0 and len(tries) > max_try:
        issues.append(f"{ctx.path}:{tries[0].lineno}: {len(tries)} try > {max_try}")
    if max_exc > 0:
        issues.extend(
            f"{ctx.path}:{node.lineno}: {len(node.handlers)} except > {max_exc}"
            for node in tries
            if len(node.handlers) > max_exc
        )
    casts = [n for n in ast.walk(ctx.tree) if isinstance(n, ast.Call) and is_named(n.func, "cast")]
    if ctx.limits.max_casts_per_file > 0 and len(casts) > ctx.limits.max_casts_per_file:
        issues.append(
            f"{ctx.path}:{casts[0].lineno}: {len(casts)} cast > {ctx.limits.max_casts_per_file}"
        )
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


def check_duplicate_blocks(ctx: FileContext) -> list[str]:
    min_stmts = ctx.limits.min_duplicate_stmts
    if min_stmts <= 0:
        return []
    windows = [w for node in ast.walk(ctx.tree) for w in node_windows(node, min_stmts)]
    seen: dict[tuple[str, ...], int] = {}
    reported: set[tuple[str, ...]] = set()
    issues: list[str] = []
    for window, line_no in windows:
        if window not in seen:
            seen[window] = line_no
        elif window not in reported:
            reported.add(window)
            issues.append(
                f"{ctx.path}:{line_no}: дубль блока из {min_stmts} операторов "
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


def str_elements(value: ast.expr) -> set[str]:
    if not isinstance(value, (ast.List, ast.Tuple)):
        return set()
    return {e.value for e in value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}


def exported_names(tree: ast.Module) -> set[str]:
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
        ):
            return str_elements(node.value)
    return set()


def constant_name(node: ast.stmt, skipped: set[str]) -> str | None:
    if not isinstance(node, ast.Assign) or len(node.targets) != 1:
        return None
    target = node.targets[0]
    if not isinstance(target, ast.Name) or target.id in skipped or not target.id.isupper():
        return None
    return target.id if is_constant_value(node.value) else None


def check_module_constants(ctx: FileContext) -> list[str]:
    if not ctx.limits.ban_single_use_constants or not isinstance(ctx.tree, ast.Module):
        return []
    ignored = set(ctx.limits.ignore_constants) | {"__all__"}
    skipped = exported_names(ctx.tree) | ctx.imported | ignored
    loads = Counter(
        n.id for n in ast.walk(ctx.tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    )
    return [
        f"{ctx.path}:{node.lineno}: одноразовая константа {name} в корне "
        "— вынеси в конфиг или используй по месту"
        for node in ctx.tree.body
        if (name := constant_name(node, skipped)) is not None and loads[name] <= 1
    ]
