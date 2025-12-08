# TASKCARD-011: No Emoji Policy and Auto-Fix System

## Status: COMPLETED

## Priority: HIGH

## Estimated Effort: 2 hours

---

## Overview

Implement a strict no-emoji policy in the codebase to ensure Windows compatibility (cp1252 encoding) and add an automated system to detect and fix emoji violations.

## Problem Statement

Unicode emojis cause `UnicodeEncodeError: 'charmap' codec can't encode character` on Windows systems using cp1252 encoding. This breaks:
- Console output
- Logging
- File operations

## Requirements

### 1. No-Emoji Policy Rules

- **NEVER use emojis in Python source code**
- Use ASCII alternatives for status indicators:
  - `[+]` - Success/completed
  - `[-]` - Failure/error
  - `[*]` - Info/processing
  - `[!]` - Warning
  - `[>]` - Routing/direction
  - `[W]` - Caution
  - `[X]` - Critical error
  - `[lock]` - Lock acquired
  - `[unlock]` - Lock released
  - `[STOP]` - Stop/halt
  - `[queue]` - Queued for review
  - `[target]` - Targeted operation

### 2. Emoji Detection System

Add pre-commit hook or validation script to detect emojis:

```python
# scripts/validate_no_emoji.py
import re
import sys
from pathlib import Path

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F700-\U0001F77F"  # alchemical symbols
    "\U0001F780-\U0001F7FF"  # geometric shapes
    "\U0001F800-\U0001F8FF"  # supplemental arrows
    "\U0001F900-\U0001F9FF"  # supplemental symbols
    "\U0001FA00-\U0001FA6F"  # chess symbols
    "\U0001FA70-\U0001FAFF"  # symbols & pictographs ext
    "\U00002600-\U000027BF"  # misc symbols
    "]+",
    re.UNICODE
)

def check_file(path: Path) -> list:
    violations = []
    try:
        content = path.read_text(encoding='utf-8')
        for i, line in enumerate(content.splitlines(), 1):
            if EMOJI_PATTERN.search(line):
                violations.append(f"{path}:{i}: {line.strip()[:80]}")
    except Exception:
        pass
    return violations

def main():
    src_dir = Path('src')
    all_violations = []

    for py_file in src_dir.rglob('*.py'):
        all_violations.extend(check_file(py_file))

    if all_violations:
        print("ERROR: Emoji found in source code!")
        for v in all_violations:
            print(f"  {v}")
        sys.exit(1)

    print("OK: No emojis found in source code")
    sys.exit(0)

if __name__ == '__main__':
    main()
```

### 3. Auto-Fix Integration (Future)

When emojis are detected in the repository, the auto-fix system should:
1. Detect emoji violations via severity classifier (SEV-1)
2. Apply automatic replacement using direct fixer
3. Use the ASCII alternatives mapping defined above

## Emoji Replacement Reference

| Emoji | ASCII Alternative | Context |
|-------|------------------|---------|
| :white_check_mark: | `[+]` | Success |
| :x: | `[-]` | Failure |
| :gear: | `[*]` | Processing |
| :warning: | `[!]` | Warning |
| :arrow_right: | `[>]` | Routing |
| :lock: | `[lock]` | Lock acquired |
| :unlock: | `[unlock]` | Lock released |
| :stop_sign: | `[STOP]` | Stop operation |
| :clipboard: | `[queue]` | Queued |
| :dart: | `[target]` | Targeted |
| :hammer: | `[fix]` | Fixing |
| :package: | `[pkg]` | Package |
| :rocket: | `[run]` | Running |
| :hourglass: | `[wait]` | Waiting |

## Files Modified

All source files in `src/` had emojis replaced:
- `src/fix_pipeline.py`
- `src/smart_router.py`
- `src/direct_fixes.py`
- `src/event_queue.py`
- `src/fix_applicator.py`
- `src/test_runner.py`
- `src/context_extractor.py`
- `src/watcher.py`
- `src/core/file_lock.py`

## Testing

```bash
# Run emoji validation
python scripts/validate_no_emoji.py

# Or use grep pattern (PowerShell)
Get-ChildItem -Recurse src/*.py | Select-String -Pattern '[\U0001F000-\U0001F9FF\u2600-\u27BF]'
```

## Acceptance Criteria

- [x] All emojis removed from source code
- [x] ASCII alternatives documented
- [x] Validation script created (scripts/validate_no_emoji.py)
- [x] Emoji fix function added to DirectFixer (src/direct_fixes.py)
- [x] Emoji violations classified as SEV-1 (src/severity_classifier.py)
- [x] SmartRouter handles emoji violations (src/smart_router.py)
- [ ] Pre-commit hook added (optional)
- [ ] CI/CD check added (optional)

## Notes

- This policy ensures cross-platform compatibility
- Windows cp1252 encoding cannot handle Unicode emojis
- ASCII alternatives maintain readability while ensuring compatibility
