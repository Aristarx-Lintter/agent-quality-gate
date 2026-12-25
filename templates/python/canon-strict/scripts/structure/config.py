"""YAML-конфигурация структурного линтера через OmegaConf.structured."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from omegaconf import OmegaConf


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
    allow_parents_files: tuple[str, ...] = ("config_schema.py",)
    ignore_constants: tuple[str, ...] = ("SCHEMA", "VERSION")
    rules: tuple[str, ...] = field(default_factory=tuple)


def load_limits(config_path: Path) -> Limits:
    merged = OmegaConf.merge(OmegaConf.structured(Limits), OmegaConf.load(config_path))
    return cast(Limits, OmegaConf.to_object(merged))
