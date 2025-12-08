# TASKCARD-017: Pre-Commit Hook & GitHub Actions Integration

## Status: COMPLETED

## Priority: CRITICAL

## Estimated Effort: 2 hours

---

## Overview

Integrate auto-fix into CI/CD workflows with pre-commit hooks for local validation and GitHub Actions for automated checking on pull requests.

## Problem Statement

Auto-fix should integrate with existing development workflows:
- Developers need validation before committing
- CI/CD should block PRs with violations
- Easy undo mechanism for auto-fix operations

## Requirements

### 1. Pre-Commit Hook

- Local validation on commit
- Optional auto-fix mode
- Fast validation (no AI calls by default)
- Exit code 0 = pass, 1 = violations found

### 2. GitHub Actions Workflow

- Run validation on PRs
- Optional auto-fix with commit back to PR
- Support for CI mode (reduced resources)
- Comment on PR with violations summary

### 3. CLI Module

- `python -m src.cli validate` - Run validation
- `python -m src.cli validate --autofix` - Fix violations
- `python -m src.cli undo` - Undo last auto-fix
- `python -m src.cli undo --file <path>` - Undo specific file
- `python -m src.cli status` - Show queue status

## Implementation

### Pre-Commit Config

```yaml
repos:
  - repo: local
    hooks:
      - id: autofix-validation
        name: Auto-Fix Validation Check
        entry: python -m src.cli validate
        language: system
        pass_filenames: false
        stages: [commit]
```

### GitHub Actions Workflow

```yaml
name: Auto-Fix Validation
on: [pull_request]
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
      - run: pip install -r requirements.txt
      - run: python -m src.cli validate
```

## Files Created

- `.pre-commit-config.yaml`
- `.github/workflows/autofix.yaml`
- `src/cli.py`

## Testing

```bash
# Test CLI
python -m src.cli validate
python -m src.cli status

# Install pre-commit
pre-commit install
pre-commit run --all-files
```

## Acceptance Criteria

- [x] CLI module with validate/undo/status commands
- [x] Pre-commit hook configuration
- [x] GitHub Actions workflow
- [x] CI mode support (--ci flag)
- [x] PR comment integration (comment command with gh CLI)
- [x] Unit tests for CLI (38 tests in test_cli.py)

## Notes

- Pre-commit requires `pre-commit` package installed
- GitHub Actions uses ubuntu-latest for speed
- CI mode skips AI fixes by default for faster runs
