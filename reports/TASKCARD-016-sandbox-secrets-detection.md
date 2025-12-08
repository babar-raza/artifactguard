# TASKCARD-016: Sandbox Execution & Secrets Detection

## Status: COMPLETED

## Priority: HIGH

## Estimated Effort: 3 hours

---

## Overview

Implement security components that prevent AI-generated fixes from introducing hardcoded secrets and validate code safety through multi-level sandbox execution.

## Problem Statement

AI-generated fixes could potentially:
- Introduce hardcoded secrets (API keys, passwords, tokens)
- Contain dangerous code patterns (eval, exec, unsafe imports)
- Execute arbitrary code that could harm the system

This creates significant security risks in an autonomous code-fixing system.

## Solution

Implemented two core security components:

1. **SecretsDetector** - Scans code for potential hardcoded secrets
2. **SandboxExecutor** - Validates code safety through multi-level isolation

## Implementation Details

### 1. Secrets Detector (`src/secrets_detector.py`)

Comprehensive secrets detection with 20+ built-in patterns:

```python
@dataclass
class SecretFinding:
    secret_type: str
    match: str
    line_number: int
    column: int
    severity: str  # 'critical', 'high', 'medium', 'low'
    description: str

class SecretsDetector:
    DEFAULT_PATTERNS = {
        'api_key': {...},
        'password': {...},
        'private_key': {...},
        'aws_access_key': {...},
        'jwt': {...},
        'github_token': {...},
        # ... 20+ patterns
    }

    def scan(self, code: str) -> List[SecretFinding]
    def is_safe(self, code: str) -> Tuple[bool, List[str]]
    def validate_diff(self, original: str, fixed: str) -> Tuple[bool, List[str]]
```

Features:
- Detection of API keys, passwords, tokens, private keys
- AWS, GitHub, Slack, Stripe, Google, Azure patterns
- Database URLs with credentials
- JWT tokens and bearer authentication
- Severity classification (critical, high, medium, low)
- Allowlist support for false positives
- Secret masking for safe logging
- Differential validation (detect NEW secrets only)

### 2. Sandbox Executor (`src/sandbox.py`)

Multi-level code isolation and validation:

```python
class SandboxLevel(Enum):
    NONE = "none"      # No validation (fastest)
    LIGHT = "light"    # AST validation only
    MEDIUM = "medium"  # AST + import/pattern blocking
    HEAVY = "heavy"    # Docker container isolation

class SandboxExecutor:
    DANGEROUS_IMPORTS = {'subprocess', 'eval', 'exec', 'os.system', ...}
    SUSPICIOUS_IMPORTS = {'os', 'sys', 'shutil', ...}

    def validate_code(self, code: str) -> Tuple[bool, str]
    def _validate_ast(self, code: str) -> Tuple[bool, str]
    def _validate_imports(self, code: str) -> Tuple[bool, str]
    def _validate_patterns(self, code: str) -> Tuple[bool, str]
    def _validate_in_docker(self, code: str) -> Tuple[bool, str]
```

Sandbox Levels:
- **NONE**: No validation (for trusted environments)
- **LIGHT**: AST parsing + warning only for dangerous patterns
- **MEDIUM**: Block dangerous imports and patterns (default safe mode)
- **HEAVY**: Full Docker container isolation with:
  - Network disabled
  - Memory limited (512MB)
  - CPU limited (1 core)
  - Read-only filesystem
  - Graceful fallback to MEDIUM if Docker unavailable

### 3. PatchGuard Integration (`src/patch_guard.py`)

Integrated both components into the validation pipeline:

```python
class PatchGuard:
    def __init__(self, config):
        # ... existing ...
        self.secrets_detector = SecretsDetector(config)
        self.sandbox = SandboxExecutor(config)

    def validate_patch(self, file_path, old_content, new_content):
        # ... existing checks 1-7 ...
        # Check 8: Secrets detection (v3.8)
        result = self._check_secrets(old_content, new_content)
        # Check 9: Sandbox validation (v3.8)
        result = self._check_sandbox(new_content)
```

Validation sequence now includes:
1. Patch size check
2. Syntax validation
3. Import resolution check
4. Logic deletion check
5. Docstring requirement (v3.7)
6. DOCGEN marker requirement (v3.7)
7. Test update enforcement (v3.7)
8. **Secrets detection (v3.8)** - NEW
9. **Sandbox validation (v3.8)** - NEW

## Configuration

New config options under `security` section:

```yaml
security:
  # Secrets Detection
  secrets_detection: true
  secrets_allowlist:
    - 'known-false-positive'
  custom_secret_patterns:
    my_pattern:
      pattern: 'MY_SECRET_\\w+'
      severity: high
      description: 'Custom secret detected'

  # Sandbox Execution
  sandbox_level: light  # none, light, medium, heavy
  sandbox_timeout: 5
  sandbox_docker_image: python:3.11-slim
```

## Files Created/Modified

### Created:
- `src/secrets_detector.py` - Secrets detection module (457 lines)
- `src/sandbox.py` - Sandbox execution module (496 lines)
- `tests/test_secrets_detector.py` - 29 comprehensive tests
- `tests/test_sandbox.py` - 34 comprehensive tests

### Modified:
- `src/patch_guard.py` - Integrated security components (+100 lines)

## Testing

```bash
# Run all security tests
pytest tests/test_secrets_detector.py tests/test_sandbox.py -v

# Results: 63 tests passed
```

Test Coverage:
- SecretsDetector initialization and configuration
- Pattern detection for all 20+ secret types
- Allowlist functionality
- Differential validation (new secrets only)
- Secret masking
- SandboxExecutor initialization and levels
- AST validation
- Import validation
- Dangerous pattern detection
- Statistics and configuration

## Acceptance Criteria

- [x] Secrets detector scans for 20+ secret patterns
- [x] Secrets detector supports allowlist for false positives
- [x] Differential validation (only detect NEW secrets in fixes)
- [x] Multi-level sandbox execution (none, light, medium, heavy)
- [x] Docker container isolation for heavy mode
- [x] Graceful fallback if Docker unavailable
- [x] Integration with PatchGuard validation pipeline
- [x] Statistics API for reporting
- [x] Unit tests (63 tests)
- [x] DOCGEN markers on all new code

## Usage Examples

### Scanning Code for Secrets

```python
from src.secrets_detector import SecretsDetector

detector = SecretsDetector()

# Check if code is safe
is_safe, reasons = detector.is_safe(code)
if not is_safe:
    print("Secrets found:", reasons)

# Scan and get detailed findings
findings = detector.scan(code)
for finding in findings:
    print(f"{finding.severity}: {finding.description} at line {finding.line_number}")
```

### Validating Code in Sandbox

```python
from src.sandbox import SandboxExecutor

sandbox = SandboxExecutor({'security': {'sandbox_level': 'medium'}})

valid, error = sandbox.validate_code(code)
if not valid:
    print(f"Sandbox validation failed: {error}")
```

### Using with PatchGuard

```python
from src.patch_guard import PatchGuard

guard = PatchGuard(config)
result = guard.validate_patch(file_path, old_content, new_content)

if not result.valid:
    print(f"Validation failed: {result.reason}")
    print(f"Severity: {result.severity}")
    print(f"Details: {result.details}")
```

## Security Patterns Detected

| Category | Patterns |
|----------|----------|
| API Keys | Generic API key, Google API key |
| Cloud | AWS access key, AWS secret key, Azure connection string |
| Code Hosting | GitHub PAT, GitHub app token |
| Communication | Slack token, Slack webhook, SendGrid key, Twilio key |
| Payment | Stripe live key, Stripe test key |
| Database | Database URLs with credentials |
| Auth | JWT tokens, Bearer tokens, Basic auth headers |
| Keys | RSA/EC/OpenSSH private keys, SSH keys |
| Package | NPM tokens, PyPI tokens |

## Notes

- Secrets detection uses regex patterns with configurable severity
- Sandbox levels provide flexibility between security and performance
- Heavy sandbox requires Docker but gracefully falls back to medium
- Differential validation prevents false positives from existing secrets
- All findings are masked in logs for security
- Statistics available for dashboard integration

## Related Tasks

- TASKCARD-014: Fix Success Learning (uses same integration pattern)
- TASKCARD-017: CI Integration (benefits from security validation)
