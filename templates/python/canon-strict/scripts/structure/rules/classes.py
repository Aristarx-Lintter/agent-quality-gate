"""Правила гигиены классов: @dataclass, ClassVar, Data Clumps, Generic, число атрибутов."""

from __future__ import annotations

import ast
from collections import Counter
from itertools import combinations
from pathlib import Path

from structure.config import Limits
from structure.rules import FileContext, is_named


def is_trivial_init(fn: ast.FunctionDef) -> bool:
    args = [a.arg for a in fn.args.args[1:]]
    if fn.name != "__init__" or not args or len(fn.body) != len(args):
        return False
    return all(
        isinstance(s, ast.Assign)
        and len(s.targets) == 1
        and isinstance(s.targets[0], ast.Attribute)
        and is_named(s.targets[0].value, "self")
        and not s.targets[0].attr.startswith("_")
        and is_named(s.value, s.targets[0].attr)
        and s.targets[0].attr in args
        for s in fn.body
    )


def is_const_prop(fn: ast.FunctionDef) -> bool:
    return (
        len(fn.body) == 1
        and any(is_named(d, "property") for d in fn.decorator_list)
        and isinstance(fn.body[0], ast.Return)
        and isinstance(fn.body[0].value, ast.Constant)
    )


def attr_count(item: ast.stmt) -> int:
    if isinstance(item, ast.Assign):
        return sum(isinstance(t, ast.Name) for t in item.targets)
    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
        ann = item.annotation
        ann = ann.value if isinstance(ann, ast.Subscript) else ann
        return 0 if is_named(ann, "ClassVar") else 1
    return 0


def param_pairs(node: ast.ClassDef) -> Counter[tuple[str, str]]:
    pairs: Counter[tuple[str, str]] = Counter()
    for fn in node.body:
        if isinstance(fn, ast.FunctionDef) and fn.name != "__init__":
            names = sorted({a.arg for a in fn.args.args[1:] + fn.args.kwonlyargs})
            pairs.update(combinations(names, 2))
    return pairs


def check_shape(path: Path, node: ast.ClassDef, lim: Limits) -> list[str]:
    issues: list[str] = []
    if lim.ban_generic_classes and any(
        isinstance(b, ast.Subscript) and is_named(b.value, "Generic") for b in node.bases
    ):
        issues.append(f"{path}:{node.lineno}: {node.name} наследует Generic[...] — убери")
    is_dc = any(
        is_named(d.func if isinstance(d, ast.Call) else d, "dataclass")
        for d in node.decorator_list
    )
    count = 0 if is_dc else sum(attr_count(item) for item in node.body)
    if lim.max_class_attrs > 0 and count > lim.max_class_attrs:
        issues.append(f"{path}:{node.lineno}: {node.name}: {count} атр. > {lim.max_class_attrs}")
    return issues


def check_methods(path: Path, node: ast.ClassDef, lim: Limits) -> list[str]:
    issues: list[str] = []
    for fn in (i for i in node.body if isinstance(i, ast.FunctionDef)):
        if lim.ban_trivial_init and is_trivial_init(fn):
            issues.append(f"{path}:{fn.lineno}: {node.name}.__init__ — используй @dataclass")
        if lim.ban_constant_property and is_const_prop(fn):
            issues.append(f"{path}:{fn.lineno}: {node.name}.{fn.name} — @property -> ClassVar")
    return issues


def check_classes(ctx: FileContext) -> list[str]:
    lim, issues = ctx.limits, []
    for node in (n for n in ast.walk(ctx.tree) if isinstance(n, ast.ClassDef)):
        issues.extend(check_methods(ctx.path, node, lim))
        issues.extend(check_shape(ctx.path, node, lim))
        if lim.max_repeated_param_pair > 0:
            issues.extend(
                f"{ctx.path}:{node.lineno}: {node.name}: пара {p} в {c} методах"
                for p, c in param_pairs(node).items()
                if c > lim.max_repeated_param_pair
            )
    return issues
