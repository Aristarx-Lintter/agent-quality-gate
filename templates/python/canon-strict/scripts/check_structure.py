# /// script
# requires-python = ">=3.11"
# dependencies = ["omegaconf>=2.3", "fire>=0.7"]
# ///
"""CLI-вход проверки структуры и читаемости по config/structure.yaml."""

from __future__ import annotations

import sys
from pathlib import Path

import fire  # type: ignore[import-untyped]
from structure.config import Limits, load_limits
from structure.runner import check_tree

__all__ = ["Limits", "check", "check_tree", "load_limits"]


def check(target: str | Path, config: str | Path = "config/structure.yaml") -> None:
    issues = check_tree(Path(target), load_limits(Path(config)))
    for issue in issues:
        sys.stdout.write(issue + "\n")
    if issues:
        raise SystemExit(1)


if __name__ == "__main__":
    fire.Fire(check)
