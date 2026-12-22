"""Stop when a function has a maintainability index below its limit: 70, or 60 for a test, which has many values.

Usage: check_complexity.py FOLDER...
"""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

from radon.metrics import mi_visit

LIMIT, TEST_LIMIT = 70, 60


def functions(source: str) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return every function of a file."""
    return (node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef))


def low_functions(path: Path) -> Iterator[str]:
    """Return a message for each function of a file that is below its limit."""
    source = path.read_text(encoding="utf-8")
    limit = TEST_LIMIT if path.parts[0] == "tests" else LIMIT
    for node in functions(source):
        index = mi_visit(ast.get_source_segment(source, node), multi=True)
        if index < limit:
            yield f"{path}:{node.lineno}: {node.name} has {index:.1f}, the minimum is {limit}"


def main(folders: list[str]) -> int:
    """Check every Python file of some folders."""
    files = [path for folder in folders for path in sorted(Path(folder).rglob("*.py"))]
    problems = [text for path in files for text in low_functions(path)]
    print("\n".join(problems) or "complexity: ok")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
