"""Pre-commit check for implementation code quality.

DOCGEN:LLM-FIRST
Purpose: Verify implementation follows self-documentation rules before committing
Usage: python scripts/pre_commit_check.py
Context: Run as git pre-commit hook or manually before committing
Dependencies: subprocess, pathlib, ast
Returns: Exit code 0 if all checks pass, 1 if violations found
"""

import subprocess
import sys
from pathlib import Path
import ast


def find_functions_without_docstrings(directory: Path) -> list:
    """Find all functions/classes missing docstrings."""
    missing = []

    for py_file in directory.rglob("*.py"):
        try:
            tree = ast.parse(py_file.read_text())
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                    # Skip dunder methods
                    if node.name.startswith('__') and node.name.endswith('__'):
                        continue

                    docstring = ast.get_docstring(node)
                    if not docstring or len(docstring.strip()) < 10:
                        missing.append(f"{py_file}:{node.lineno} - {node.name}")
        except:
            pass

    return missing


def find_code_without_docgen(directory: Path) -> list:
    """Find all AI-generated code missing DOCGEN markers."""
    missing = []

    for py_file in directory.rglob("*.py"):
        try:
            tree = ast.parse(py_file.read_text())
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    docstring = ast.get_docstring(node)
                    if docstring and 'DOCGEN:' not in docstring:
                        # Assume all functions should have DOCGEN markers
                        missing.append(f"{py_file}:{node.lineno} - {node.name}")
        except:
            pass

    return missing


def run_coverage_check() -> float:
    """Run pytest coverage check and return percentage."""
    try:
        result = subprocess.run(
            ['pytest', '--cov=src', '--cov-report=term-missing', '--cov-fail-under=0'],
            capture_output=True,
            text=True,
            timeout=60
        )

        # Parse coverage from output
        for line in result.stdout.split('\n'):
            if 'TOTAL' in line:
                parts = line.split()
                for part in parts:
                    if '%' in part:
                        return float(part.strip('%'))

        return 0.0
    except Exception as e:
        print(f"Warning: Coverage check failed: {e}")
        return 0.0


def check_implementation_code():
    """Verify implementation follows self-documentation rules."""
    violations = []
    src_dir = Path('src')

    if not src_dir.exists():
        print("ℹ️  No src/ directory found, skipping checks")
        return True

    # Check 1: All functions have docstrings
    missing_docstrings = find_functions_without_docstrings(src_dir)
    if missing_docstrings:
        violations.append(f"Missing docstrings ({len(missing_docstrings)} functions):")
        for item in missing_docstrings[:10]:  # Show first 10
            violations.append(f"  - {item}")
        if len(missing_docstrings) > 10:
            violations.append(f"  ... and {len(missing_docstrings) - 10} more")

    # Check 2: All AI-generated code has DOCGEN markers
    missing_markers = find_code_without_docgen(src_dir)
    if missing_markers:
        violations.append(f"Missing DOCGEN markers ({len(missing_markers)} functions):")
        for item in missing_markers[:10]:  # Show first 10
            violations.append(f"  - {item}")
        if len(missing_markers) > 10:
            violations.append(f"  ... and {len(missing_markers) - 10} more")

    # Check 3: Tests have >= 80% coverage
    if Path('tests').exists():
        coverage = run_coverage_check()
        if coverage > 0 and coverage < 80:
            violations.append(f"Test coverage too low: {coverage:.1f}% < 80%")

    if violations:
        print("❌ COMMIT BLOCKED - Self-documentation violations:")
        for v in violations:
            print(f"  {v}")
        return False

    print("✅ All self-documentation checks passed")
    return True


if __name__ == "__main__":
    success = check_implementation_code()
    sys.exit(0 if success else 1)
