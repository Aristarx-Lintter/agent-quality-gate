"""Проверка структуры, читаемости и отсутствия AI-slop по секции [structure] из setup.cfg."""

from __future__ import annotations

import ast
import configparser
import sys
import tokenize
from collections import Counter
from dataclasses import dataclass
from io import StringIO
from itertools import combinations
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


def count_imports(tree: ast.AST) -> int:
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module or ".")
    return len(modules)


def check_docstrings(path: Path, tree: ast.AST, max_lines: int) -> list[str]:
    issues: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        doc = ast.get_docstring(node, clean=False)
        if doc is None:
            continue
        lines = [line for line in doc.splitlines() if line.strip()]
        if len(lines) > max_lines:
            name = getattr(node, "name", "<module>")
            line_no = getattr(node, "lineno", 1)
            issues.append(f"{path}:{line_no}: docstring {name} ({len(lines)} > {max_lines} строк)")
    return issues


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
    if not args:
        return False
    return len(func.body) == len(args) and all(is_trivial_assign(s, args) for s in func.body)


def is_constant_property(func: ast.FunctionDef) -> bool:
    has_prop = any(
        (isinstance(d, ast.Name) and d.id == "property")
        or (isinstance(d, ast.Attribute) and d.attr == "property")
        for d in func.decorator_list
    )
    if not has_prop or len(func.body) != 1:
        return False
    stmt = func.body[0]
    return isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant)


def check_method_hygiene(
    path: Path, node: ast.ClassDef, item: ast.FunctionDef, limits: Limits
) -> list[str]:
    issues: list[str] = []
    if limits.ban_trivial_init and is_trivial_public_init(item):
        issues.append(f"{path}:{item.lineno}: {node.name}.__init__ — используй @dataclass")
    if limits.ban_constant_property and is_constant_property(item):
        issues.append(
            f"{path}:{item.lineno}: {node.name}.{item.name} — "
            "константный @property -> ClassVar"
        )
    return issues


def param_pairs(node: ast.ClassDef) -> Counter[tuple[str, str]]:
    pairs: Counter[tuple[str, str]] = Counter()
    for item in node.body:
        if not isinstance(item, ast.FunctionDef) or item.name == "__init__":
            continue
        names = sorted({a.arg for a in item.args.args[1:] + item.args.kwonlyargs})
        pairs.update(combinations(names, 2))
    return pairs


def check_class_node(path: Path, node: ast.ClassDef, limits: Limits) -> list[str]:
    issues: list[str] = []
    for item in node.body:
        if isinstance(item, ast.FunctionDef):
            issues.extend(check_method_hygiene(path, node, item, limits))
    for pair, count in param_pairs(node).items():
        if count > limits.max_repeated_param_pair:
            issues.append(
                f"{path}:{node.lineno}: {node.name}: пара параметров {pair} "
                f"повторяется в {count} методах (> {limits.max_repeated_param_pair})"
            )
    return issues


def check_class_hygiene(path: Path, tree: ast.AST, limits: Limits) -> list[str]:
    issues: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            issues.extend(check_class_node(path, node, limits))
    return issues


def block_body(node: ast.AST, min_stmts: int) -> list[ast.stmt]:
    if isinstance(node, (ast.ClassDef, ast.Module)):
        return []
    body = getattr(node, "body", None)
    if isinstance(body, list) and len(body) >= min_stmts:
        return body
    return []


def check_duplicate_blocks(path: Path, tree: ast.AST, min_stmts: int) -> list[str]:
    if min_stmts <= 0:
        return []
    seen: dict[tuple[str, ...], int] = {}
    reported: set[tuple[str, ...]] = set()
    issues: list[str] = []
    for node in ast.walk(tree):
        body = block_body(node, min_stmts)
        dumps = [ast.dump(s, include_attributes=False) for s in body]
        for i in range(len(body) - min_stmts + 1):
            window = tuple(dumps[i : i + min_stmts])
            line_no = getattr(body[i], "lineno", 1)
            if window not in seen:
                seen[window] = line_no
            elif window not in reported:
                reported.add(window)
                issues.append(
                    f"{path}:{line_no}: дубль блока из {min_stmts} операторов "
                    f"(совпадает со строкой {seen[window]})"
                )
    return issues


def exported_names(tree: ast.Module) -> set[str]:
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        has_all = any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
        if not has_all or not isinstance(node.value, (ast.List, ast.Tuple)):
            continue
        return {
            e.value
            for e in node.value.elts
            if isinstance(e, ast.Constant) and isinstance(e.value, str)
        }
    return set()


def is_dataclass_decorator(dec: ast.expr) -> bool:
    if isinstance(dec, ast.Call):
        dec = dec.func
    return (isinstance(dec, ast.Name) and dec.id == "dataclass") or (
        isinstance(dec, ast.Attribute) and dec.attr == "dataclass"
    )


def is_classvar(annotation: ast.expr) -> bool:
    if isinstance(annotation, ast.Subscript):
        annotation = annotation.value
    return (isinstance(annotation, ast.Name) and annotation.id == "ClassVar") or (
        isinstance(annotation, ast.Attribute) and annotation.attr == "ClassVar"
    )


def is_generic_base(base: ast.expr) -> bool:
    if not isinstance(base, ast.Subscript):
        return False
    value = base.value
    return (isinstance(value, ast.Name) and value.id == "Generic") or (
        isinstance(value, ast.Attribute) and value.attr == "Generic"
    )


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


def class_attribute_names(node: ast.ClassDef) -> list[str]:
    names: list[str] = []
    for item in node.body:
        if isinstance(item, ast.Assign):
            names.extend(t.id for t in item.targets if isinstance(t, ast.Name))
        elif (
            isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and not is_classvar(item.annotation)
        ):
            names.append(item.target.id)
    return names


def check_class_limits(path: Path, tree: ast.AST, limits: Limits) -> list[str]:
    issues: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if limits.ban_generic_classes and any(is_generic_base(b) for b in node.bases):
            issues.append(
                f"{path}:{node.lineno}: {node.name} наследует Generic[...] — убери параметризацию"
            )
        if any(is_dataclass_decorator(d) for d in node.decorator_list):
            continue
        count = len(class_attribute_names(node))
        if count > limits.max_class_attrs:
            issues.append(
                f"{path}:{node.lineno}: {node.name}: {count} атрибутов > {limits.max_class_attrs}"
            )
    return issues


def check_exception_budget(path: Path, tree: ast.AST, limits: Limits) -> list[str]:
    tries = [n for n in ast.walk(tree) if isinstance(n, (ast.Try, ast.TryStar))]
    issues: list[str] = []
    if len(tries) > limits.max_try_per_file:
        issues.append(
            f"{path}:{tries[0].lineno}: {len(tries)} блоков try > {limits.max_try_per_file}"
        )
    for node in tries:
        if len(node.handlers) > limits.max_except_handlers:
            issues.append(
                f"{path}:{node.lineno}: каскад из {len(node.handlers)} except "
                f"> {limits.max_except_handlers}"
            )
    return issues


def is_cast_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    return (isinstance(node.func, ast.Name) and node.func.id == "cast") or (
        isinstance(node.func, ast.Attribute) and node.func.attr == "cast"
    )


def check_casts(path: Path, tree: ast.AST, limits: Limits) -> list[str]:
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and is_cast_call(n)]
    if len(calls) <= limits.max_casts_per_file:
        return []
    return [
        f"{path}:{calls[0].lineno}: {len(calls)} вызовов cast > {limits.max_casts_per_file}"
    ]


def constant_target(node: ast.Assign, exports: set[str]) -> str | None:
    if len(node.targets) != 1:
        return None
    target = node.targets[0]
    if not isinstance(target, ast.Name) or target.id == "__all__" or target.id in exports:
        return None
    if not target.id.isupper() or target.id in {"SCHEMA", "VERSION"}:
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
        if not isinstance(node, ast.Assign) or not is_constant_value(node.value):
            continue
        name = constant_target(node, exports)
        if name is not None and loads[name] <= 1:
            issues.append(
                f"{path}:{node.lineno}: одноразовая константа {name} в корне "
                "— вынеси в конфиг или используй по месту"
            )
    return issues


def imported_names_in_tree(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Attribute) and node.attr.isupper():
            names.add(node.attr)
    return names


def collect_imported_names(root: Path) -> set[str]:
    names: set[str] = set()
    search_root = root.parent if root.is_file() else root
    for py_file in search_root.rglob("*.py"):
        if "__pycache__" in py_file.parts:
            continue
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        names |= imported_names_in_tree(tree)
    return names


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


def check_file(
    path: Path, limits: Limits, imported_elsewhere: set[str] | None = None
) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    tree = ast.parse(text, filename=str(path))
    sloc, comments = count_code_and_comments(text)
    issues: list[str] = []
    if sloc > limits.max_file_sloc:
        issues.append(f"{path}: {sloc} SLOC > {limits.max_file_sloc}")
    imports = count_imports(tree)
    if imports > limits.max_file_imports:
        issues.append(f"{path}: {imports} импортов > {limits.max_file_imports}")
    if sloc >= 20 and comments / max(sloc + comments, 1) > limits.max_comment_ratio:
        ratio = comments / (sloc + comments)
        issues.append(f"{path}: доля комментариев {ratio:.0%} > {limits.max_comment_ratio:.0%}")
    if path.name not in limits.allow_parents_files and "Path(__file__).parents" in text:
        issues.append(f"{path}: запрещён хардкод Path(__file__).parents — бери путь из конфига")
    issues.extend(check_docstrings(path, tree, limits.max_docstring_lines))
    issues.extend(check_class_hygiene(path, tree, limits))
    issues.extend(check_class_limits(path, tree, limits))
    issues.extend(check_exception_budget(path, tree, limits))
    issues.extend(check_casts(path, tree, limits))
    issues.extend(check_duplicate_blocks(path, tree, limits.min_duplicate_stmts))
    issues.extend(
        check_module_constants(
            path, tree, limits.ban_single_use_constants, imported_elsewhere or set()
        )
    )
    return issues


def context_roots(root: Path) -> list[Path]:
    if root.name == "src" and root.is_dir():
        return [child for child in sorted(root.iterdir()) if child.is_dir()]
    src_dirs = sorted(p for p in root.rglob("src") if p.is_dir())
    if not src_dirs:
        return [root]
    return [child for src in src_dirs for child in sorted(src.iterdir()) if child.is_dir()]


def check_directory(
    directory: Path, ctx: Path, limits: Limits, imported: set[str]
) -> list[str]:
    issues: list[str] = []
    depth = len(directory.relative_to(ctx).parts)
    if depth > limits.max_dir_depth:
        issues.append(f"{directory}: глубина папок {depth} > {limits.max_dir_depth}")
    py_files = [f for f in directory.iterdir() if f.suffix == ".py" and f.name != "__init__.py"]
    if len(py_files) > limits.max_files_per_dir:
        issues.append(f"{directory}: {len(py_files)} файлов > {limits.max_files_per_dir}")
    for py_file in sorted(py_files):
        issues.extend(check_file(py_file, limits, imported))
    return issues


def check_tree(root: Path, limits: Limits) -> list[str]:
    imported = collect_imported_names(root)
    if root.is_file():
        return check_file(root, limits, imported)
    issues: list[str] = []
    if root.name == "src" and root.is_dir():
        top_py = [f for f in root.iterdir() if f.suffix == ".py" and f.name != "__init__.py"]
        for py_file in sorted(top_py):
            issues.extend(check_file(py_file, limits, imported))
    for ctx in context_roots(root):
        directories = [ctx, *(p for p in ctx.rglob("*") if p.is_dir())]
        for directory in sorted(directories):
            if directory.name == "__pycache__":
                continue
            issues.extend(check_directory(directory, ctx, limits, imported))
    return issues


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write("usage: check_structure.py <path> [setup.cfg]\n")
        return 2
    target = Path(argv[0])
    cfg = Path(argv[1]) if len(argv) > 1 else Path("setup.cfg")
    issues = check_tree(target, load_limits(cfg))
    for issue in issues:
        sys.stdout.write(issue + "\n")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
