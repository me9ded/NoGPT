"""Syntax-aware (structural) analysis.

For Python we parse the code with the standard-library :mod:`ast` module and
reduce it to a sequence of node-type names in depth-first order. Identifier
names, literal values, comments and formatting are not part of that sequence,
so two programs with the same shape but different naming produce the same
sequence.
"""

import ast
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class StructureProfile:
    parsed: bool
    node_types: list[str] = field(default_factory=list)
    features: dict[str, int] = field(default_factory=dict)
    error: str | None = None


# Expression contexts add no information and would inflate similarity.
_SKIPPED_NODES = (ast.Load, ast.Store, ast.Del)

_FEATURES = {
    "functions": (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda),
    "classes": (ast.ClassDef,),
    "loops": (ast.For, ast.AsyncFor, ast.While),
    "comprehensions": (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp),
    "conditionals": (ast.If, ast.IfExp, ast.Match),
    "calls": (ast.Call,),
    "returns": (ast.Return,),
    "exception_handlers": (ast.Try, ast.ExceptHandler),
}


def _walk(node: ast.AST, out: list[str]) -> None:
    if isinstance(node, _SKIPPED_NODES):
        return
    out.append(type(node).__name__)
    for child in ast.iter_child_nodes(node):
        _walk(child, out)


def _is_recursive(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == func.name:
            return True
    return False


def python_structure(code: str) -> StructureProfile:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as exc:
        # ValueError: source contains null bytes.
        location = f" (line {exc.lineno})" if getattr(exc, "lineno", None) else ""
        return StructureProfile(parsed=False, error=f"{type(exc).__name__}: {exc.msg if hasattr(exc, 'msg') else exc}{location}")

    node_types: list[str] = []
    for stmt in tree.body:
        _walk(stmt, node_types)

    counts = Counter()
    for node in ast.walk(tree):
        for feature, types in _FEATURES.items():
            if isinstance(node, types):
                counts[feature] += 1
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_recursive(node):
            counts["recursive_functions"] += 1

    features = {name: counts.get(name, 0) for name in [*_FEATURES, "recursive_functions"]}
    return StructureProfile(parsed=True, node_types=node_types, features=features)
