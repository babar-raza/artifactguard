"""Validate that no emojis exist in source code.

This script checks all Python files in the src directory for Unicode emojis
that can cause encoding issues on Windows (cp1252).

DOCGEN:LLM-FIRST
Purpose: Detect emoji characters in source code to ensure Windows compatibility
Usage: python scripts/validate_no_emoji.py
Context: Pre-commit hook or CI validation to enforce no-emoji policy
Dependencies: re, sys, pathlib
Returns: Exit code 0 if clean, 1 if emojis found
"""

import re
import sys
from pathlib import Path


# Comprehensive emoji pattern covering most Unicode emoji ranges
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F700-\U0001F77F"  # alchemical symbols
    "\U0001F780-\U0001F7FF"  # geometric shapes extended
    "\U0001F800-\U0001F8FF"  # supplemental arrows-c
    "\U0001F900-\U0001F9FF"  # supplemental symbols & pictographs
    "\U0001FA00-\U0001FA6F"  # chess symbols
    "\U0001FA70-\U0001FAFF"  # symbols & pictographs extended-a
    "\U00002600-\U000027BF"  # misc symbols
    "\U0001F1E0-\U0001F1FF"  # flags
    "]+",
    re.UNICODE
)


def check_file(path: Path) -> list:
    """Check a single file for emoji characters.

    Args:
        path: Path to the Python file to check

    Returns:
        List of violation strings with file:line:content format
    """
    violations = []
    try:
        content = path.read_text(encoding='utf-8')
        for i, line in enumerate(content.splitlines(), 1):
            if EMOJI_PATTERN.search(line):
                # Truncate long lines for readability
                truncated = line.strip()[:80]
                violations.append(f"{path}:{i}: {truncated}")
    except UnicodeDecodeError:
        # Skip binary files or files with encoding issues
        pass
    except Exception as e:
        print(f"Warning: Could not read {path}: {e}")
    return violations


def main():
    """Main entry point for emoji validation."""
    # Find src directory relative to script location
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    src_dir = project_root / 'src'

    if not src_dir.exists():
        print(f"ERROR: Source directory not found: {src_dir}")
        sys.exit(1)

    all_violations = []

    # Check all Python files in src
    for py_file in src_dir.rglob('*.py'):
        violations = check_file(py_file)
        all_violations.extend(violations)

    if all_violations:
        print("ERROR: Emoji characters found in source code!")
        print("=" * 60)
        for v in all_violations:
            print(f"  {v}")
        print("=" * 60)
        print(f"\nTotal violations: {len(all_violations)}")
        print("\nEmojis cause UnicodeEncodeError on Windows (cp1252 encoding).")
        print("Please replace emojis with ASCII alternatives:")
        print("  [+] for success/check")
        print("  [-] for failure/error")
        print("  [*] for info/processing")
        print("  [!] for warning")
        print("  [>] for routing")
        sys.exit(1)

    print("[+] No emojis found in source code")
    sys.exit(0)


if __name__ == '__main__':
    main()
