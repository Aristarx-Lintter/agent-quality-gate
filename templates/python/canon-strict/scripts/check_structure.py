"""CLI-вход проверки структуры и читаемости по config/structure.yaml."""

from __future__ import annotations

import sys
from pathlib import Path

from structure.config import Limits, load_limits
from structure.runner import check_tree

__all__ = ["Limits", "check_tree", "load_limits", "main"]


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write("usage: check_structure.py <path> [config/structure.yaml]\n")
        return 2
    target = Path(argv[0])
    cfg = Path(argv[1]) if len(argv) > 1 else Path("config/structure.yaml")
    issues = check_tree(target, load_limits(cfg))
    for issue in issues:
        sys.stdout.write(issue + "\n")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
