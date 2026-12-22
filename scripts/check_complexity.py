"""Stop when a function has a maintainability index below 70.

Usage: check_complexity.py FOLDER...
"""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

from radon.metrics import mi_visit

LIMIT = 70


def low_functions(path: Path) -> Iterator[str]:
    """Return a message for each function of a file that is below the limit."""
    source = path.read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            index = mi_visit(ast.get_source_segment(source, node), multi=True)
            if index < LIMIT:
                yield f"{path}:{node.lineno}: {node.name} has {index:.1f}, the minimum is {LIMIT}"


def main(folders: list[str]) -> int:
    """Check every Python file of some folders."""
    files = [path for folder in folders for path in sorted(Path(folder).rglob("*.py"))]
    problems = [text for path in files for text in low_functions(path)]
    print("\n".join(problems) or "complexity: ok")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
