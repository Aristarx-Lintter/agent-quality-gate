"""Контекст проверяемого файла и общие AST-помощники."""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from structure.config import Limits


@dataclass(frozen=True, slots=True)
class FileContext:
    path: Path
    text: str
    tree: ast.AST
    limits: Limits
    imported: set[str]


Rule = Callable[[FileContext], list[str]]


def is_named(expr: ast.expr, name: str) -> bool:
    return (isinstance(expr, ast.Name) and expr.id == name) or (
        isinstance(expr, ast.Attribute) and expr.attr == name
    )
