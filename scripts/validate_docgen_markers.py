"""Validate DOCGEN markers in implementation code.

DOCGEN:LLM-FIRST
Purpose: Ensure implementation code has proper DOCGEN markers
Usage: python scripts/validate_docgen_markers.py src/
Context: Run before committing implementation code
Dependencies: ast, pathlib
Returns: Exit code 0 if valid, 1 if violations found
"""

import ast
import sys
from pathlib import Path
from typing import List, Tuple

REQUIRED_FIELDS = ["Purpose:", "Usage:", "Context:", "Dependencies:", "Returns:"]

def validate_file(file_path: Path) -> List[str]:
    """Check if file has DOCGEN markers with required fields."""
    violations = []
    try:
        tree = ast.parse(file_path.read_text(encoding='utf-8'))
    except SyntaxError as e:
        violations.append(f"{file_path}:{e.lineno} - Syntax error: {e.msg}")
        return violations
    except UnicodeDecodeError as e:
        violations.append(f"{file_path}: Encoding error: {e}")
        return violations

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            docstring = ast.get_docstring(node)
            if not docstring:
                violations.append(f"{file_path}:{node.lineno} - {node.name}: Missing docstring")
                continue

            if 'DOCGEN:' not in docstring:
                violations.append(f"{file_path}:{node.lineno} - {node.name}: Missing DOCGEN marker")
                continue

            missing_fields = [f for f in REQUIRED_FIELDS if f not in docstring]
            if missing_fields:
                violations.append(
                    f"{file_path}:{node.lineno} - {node.name}: "
                    f"DOCGEN marker incomplete (missing: {', '.join(missing_fields)})"
                )

    return violations

def main():
    """Validate all Python files in directory."""
    if len(sys.argv) != 2:
        print("Usage: python validate_docgen_markers.py <directory>")
        sys.exit(1)

    directory = Path(sys.argv[1])
    if not directory.exists():
        print(f"ERROR: Directory not found: {directory}")
        sys.exit(1)

    all_violations = []

    for py_file in directory.rglob("*.py"):
        violations = validate_file(py_file)
        all_violations.extend(violations)

    if all_violations:
        print(f"FAIL: Found {len(all_violations)} DOCGEN violations:")
        for v in all_violations:
            print(f"  {v}")
        sys.exit(1)
    else:
        print("PASS: All files have valid DOCGEN markers")
        sys.exit(0)

if __name__ == "__main__":
    main()
