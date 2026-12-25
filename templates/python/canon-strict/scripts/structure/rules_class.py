"""Правила гигиены классов: @dataclass, ClassVar, Data Clumps, Generic, число атрибутов."""

from __future__ import annotations

import ast
from collections import Counter
from itertools import combinations
from pathlib import Path

from structure.limits import Limits


def is_named(expr: ast.expr, name: str) -> bool:
    return (isinstance(expr, ast.Name) and expr.id == name) or (
        isinstance(expr, ast.Attribute) and expr.attr == name
    )


def is_trivial_assign(stmt: ast.stmt, args: list[str]) -> bool:
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
        return False
    target, value = stmt.targets[0], stmt.value
    return (
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id == "self"
        and not target.attr.startswith("_")
        and isinstance(value, ast.Name)
        and value.id == target.attr
        and value.id in args
    )


def is_trivial_public_init(func: ast.FunctionDef) -> bool:
    if func.name != "__init__" or not func.body:
        return False
    args = [a.arg for a in func.args.args[1:]]
    return bool(args) and len(func.body) == len(args) and all(
        is_trivial_assign(stmt, args) for stmt in func.body
    )


def is_constant_property(func: ast.FunctionDef) -> bool:
    if not any(is_named(dec, "property") for dec in func.decorator_list) or len(func.body) != 1:
        return False
    stmt = func.body[0]
    return isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant)


def is_dataclass_class(node: ast.ClassDef) -> bool:
    return any(
        is_named(dec.func if isinstance(dec, ast.Call) else dec, "dataclass")
        for dec in node.decorator_list
    )


def attr_names_of(item: ast.stmt) -> list[str]:
    if isinstance(item, ast.Assign):
        return [t.id for t in item.targets if isinstance(t, ast.Name)]
    if not (isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)):
        return []
    ann = item.annotation.value if isinstance(item.annotation, ast.Subscript) else item.annotation
    return [] if is_named(ann, "ClassVar") else [item.target.id]


def param_pairs(node: ast.ClassDef) -> Counter[tuple[str, str]]:
    pairs: Counter[tuple[str, str]] = Counter()
    for item in node.body:
        if isinstance(item, ast.FunctionDef) and item.name != "__init__":
            names = sorted({a.arg for a in item.args.args[1:] + item.args.kwonlyargs})
            pairs.update(combinations(names, 2))
    return pairs


def check_method_hygiene(
    path: Path, node: ast.ClassDef, item: ast.FunctionDef, limits: Limits
) -> list[str]:
    issues: list[str] = []
    if limits.ban_trivial_init and is_trivial_public_init(item):
        issues.append(f"{path}:{item.lineno}: {node.name}.__init__ — используй @dataclass")
    if limits.ban_constant_property and is_constant_property(item):
        issues.append(
            f"{path}:{item.lineno}: {node.name}.{item.name} — константный @property -> ClassVar"
        )
    return issues


def check_class_shape(path: Path, node: ast.ClassDef, limits: Limits) -> list[str]:
    issues: list[str] = []
    has_generic = any(
        isinstance(b, ast.Subscript) and is_named(b.value, "Generic") for b in node.bases
    )
    if limits.ban_generic_classes and has_generic:
        issues.append(f"{path}:{node.lineno}: {node.name} наследует Generic[...] — убери")
    if is_dataclass_class(node):
        return issues
    count = sum(len(attr_names_of(item)) for item in node.body)
    if count > limits.max_class_attrs:
        issues.append(
            f"{path}:{node.lineno}: {node.name}: {count} атрибутов > {limits.max_class_attrs}"
        )
    return issues


def check_class_node(path: Path, node: ast.ClassDef, limits: Limits) -> list[str]:
    issues = [
        issue
        for item in node.body
        if isinstance(item, ast.FunctionDef)
        for issue in check_method_hygiene(path, node, item, limits)
    ]
    issues.extend(
        f"{path}:{node.lineno}: {node.name}: пара {pair} в {count} методах "
        f"(> {limits.max_repeated_param_pair})"
        for pair, count in param_pairs(node).items()
        if count > limits.max_repeated_param_pair
    )
    issues.extend(check_class_shape(path, node, limits))
    return issues


def check_classes(path: Path, tree: ast.AST, limits: Limits) -> list[str]:
    return [
        issue
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for issue in check_class_node(path, node, limits)
    ]
