"""Лимиты секции [structure] из setup.cfg."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Limits:
    max_file_sloc: int = 200
    max_file_imports: int = 15
    max_files_per_dir: int = 7
    max_dir_depth: int = 3
    max_docstring_lines: int = 3
    max_comment_ratio: float = 0.20
    max_repeated_param_pair: int = 2
    min_duplicate_stmts: int = 3
    ban_trivial_init: bool = True
    ban_constant_property: bool = True
    ban_single_use_constants: bool = True
    max_class_attrs: int = 9
    max_except_handlers: int = 2
    max_try_per_file: int = 3
    max_casts_per_file: int = 2
    ban_generic_classes: bool = True
    allow_parents_files: frozenset[str] = frozenset({"config_schema.py"})


def load_limits(config_path: Path) -> Limits:
    parser = configparser.ConfigParser()
    parser.read(config_path, encoding="utf-8")
    if "structure" not in parser:
        return Limits()
    sec = parser["structure"]
    raw_allow = sec.get("allow-parents-files", "config_schema.py")
    allowed = frozenset(item.strip() for item in raw_allow.split(",") if item.strip())
    return Limits(
        max_file_sloc=sec.getint("max-file-sloc", 200),
        max_file_imports=sec.getint("max-file-imports", 15),
        max_files_per_dir=sec.getint("max-files-per-dir", 7),
        max_dir_depth=sec.getint("max-dir-depth", 3),
        max_docstring_lines=sec.getint("max-docstring-lines", 3),
        max_comment_ratio=sec.getfloat("max-comment-ratio", 0.20),
        max_repeated_param_pair=sec.getint("max-repeated-param-pair", 2),
        min_duplicate_stmts=sec.getint("min-duplicate-stmts", 3),
        ban_trivial_init=sec.getboolean("ban-trivial-init", True),
        ban_constant_property=sec.getboolean("ban-constant-property", True),
        ban_single_use_constants=sec.getboolean("ban-single-use-constants", True),
        max_class_attrs=sec.getint("max-class-attrs", 9),
        max_except_handlers=sec.getint("max-except-handlers", 2),
        max_try_per_file=sec.getint("max-try-per-file", 3),
        max_casts_per_file=sec.getint("max-casts-per-file", 2),
        ban_generic_classes=sec.getboolean("ban-generic-classes", True),
        allow_parents_files=allowed,
    )
