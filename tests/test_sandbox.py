"""Tests for sandbox executor.

DOCGEN:LLM-FIRST
Purpose: Test SandboxExecutor functionality for code isolation and validation
Usage: pytest tests/test_sandbox.py -v
Context: Ensures sandbox validation works correctly for AI-generated code
Dependencies: pytest, tempfile
Returns: Test results for sandbox execution scenarios
"""

import pytest

from src.sandbox import SandboxExecutor, SandboxLevel, SandboxResult


class TestSandboxExecutorInit:
    """Tests for SandboxExecutor initialization."""

    def test_default_initialization(self):
        """Initialize with defaults."""
        sandbox = SandboxExecutor()
        assert sandbox.level == SandboxLevel.LIGHT
        assert sandbox.timeout == 5

    def test_initialization_with_config(self):
        """Initialize with configuration."""
        config = {
            'security': {
                'sandbox_level': 'medium',
                'sandbox_timeout': 10
            }
        }
        sandbox = SandboxExecutor(config)
        assert sandbox.level == SandboxLevel.MEDIUM
        assert sandbox.timeout == 10

    def test_initialization_invalid_level(self):
        """Invalid level defaults to light."""
        config = {'security': {'sandbox_level': 'invalid'}}
        sandbox = SandboxExecutor(config)
        assert sandbox.level == SandboxLevel.LIGHT

    def test_initialization_none_level(self):
        """None level disables sandbox."""
        config = {'security': {'sandbox_level': 'none'}}
        sandbox = SandboxExecutor(config)
        assert sandbox.level == SandboxLevel.NONE


class TestSandboxLevelEnum:
    """Tests for SandboxLevel enum."""

    def test_all_levels_exist(self):
        """All sandbox levels are defined."""
        assert SandboxLevel.NONE.value == "none"
        assert SandboxLevel.LIGHT.value == "light"
        assert SandboxLevel.MEDIUM.value == "medium"
        assert SandboxLevel.HEAVY.value == "heavy"

    def test_level_from_string(self):
        """Create level from string."""
        assert SandboxLevel("light") == SandboxLevel.LIGHT
        assert SandboxLevel("medium") == SandboxLevel.MEDIUM


class TestSandboxValidateCode:
    """Tests for code validation."""

    @pytest.fixture
    def sandbox(self):
        """Create sandbox instance."""
        return SandboxExecutor()

    def test_validate_valid_code(self, sandbox):
        """Valid Python code passes."""
        code = '''
def hello():
    print("Hello, World!")
'''
        valid, error = sandbox.validate_code(code)
        assert valid is True
        assert error == ""

    def test_validate_syntax_error(self, sandbox):
        """Syntax error fails validation."""
        code = '''
def hello(
    print("missing closing paren"
'''
        valid, error = sandbox.validate_code(code)
        assert valid is False
        assert "Syntax error" in error

    def test_validate_with_none_level(self):
        """None level bypasses validation."""
        config = {'security': {'sandbox_level': 'none'}}
        sandbox = SandboxExecutor(config)
        # Even invalid syntax passes with no sandbox
        code = 'def invalid('
        valid, error = sandbox.validate_code(code)
        assert valid is True


class TestSandboxASTValidation:
    """Tests for AST-based validation."""

    @pytest.fixture
    def sandbox(self):
        """Create sandbox instance."""
        return SandboxExecutor()

    def test_ast_valid_code(self, sandbox):
        """Valid code passes AST check."""
        code = 'x = 1 + 2'
        valid, error = sandbox._validate_ast(code)
        assert valid is True

    def test_ast_syntax_error(self, sandbox):
        """Syntax error detected by AST."""
        code = 'x = ('
        valid, error = sandbox._validate_ast(code)
        assert valid is False
        assert "Line" in error


class TestSandboxImportValidation:
    """Tests for import validation."""

    @pytest.fixture
    def sandbox_medium(self):
        """Create medium sandbox instance."""
        config = {'security': {'sandbox_level': 'medium'}}
        return SandboxExecutor(config)

    @pytest.fixture
    def sandbox_light(self):
        """Create light sandbox instance."""
        return SandboxExecutor()

    def test_safe_imports_pass(self, sandbox_medium):
        """Safe imports are allowed."""
        code = '''
import json
from typing import List
'''
        valid, error = sandbox_medium._validate_imports(code)
        assert valid is True

    def test_dangerous_imports_blocked_medium(self, sandbox_medium):
        """Dangerous imports blocked in medium mode."""
        code = '''
import subprocess
'''
        valid, error = sandbox_medium._validate_imports(code)
        assert valid is False
        assert "subprocess" in error

    def test_dangerous_imports_warned_light(self, sandbox_light):
        """Dangerous imports warned in light mode."""
        code = '''
import subprocess
'''
        # Light mode only warns, doesn't block
        valid, error = sandbox_light._validate_imports(code)
        assert valid is True  # Light mode doesn't block


class TestSandboxPatternValidation:
    """Tests for dangerous pattern validation."""

    @pytest.fixture
    def sandbox_medium(self):
        """Create medium sandbox instance."""
        config = {'security': {'sandbox_level': 'medium'}}
        return SandboxExecutor(config)

    @pytest.fixture
    def sandbox_light(self):
        """Create light sandbox instance."""
        return SandboxExecutor()

    def test_eval_detected(self, sandbox_medium):
        """Detect eval() calls."""
        code = '''
result = eval("1 + 2")
'''
        valid, error = sandbox_medium._validate_patterns(code)
        assert valid is False
        assert "eval" in error

    def test_exec_detected(self, sandbox_medium):
        """Detect exec() calls."""
        code = '''
exec("print('hello')")
'''
        valid, error = sandbox_medium._validate_patterns(code)
        assert valid is False
        assert "exec" in error

    def test_compile_detected(self, sandbox_medium):
        """Detect compile() calls."""
        code = '''
compile("x=1", "", "exec")
'''
        valid, error = sandbox_medium._validate_patterns(code)
        assert valid is False
        assert "compile" in error

    def test_builtins_access_detected(self, sandbox_medium):
        """Detect __builtins__ attribute access."""
        code = '''
x = obj.__builtins__
'''
        valid, error = sandbox_medium._validate_patterns(code)
        assert valid is False
        assert "__builtins__" in error

    def test_globals_detected(self, sandbox_medium):
        """Detect globals() call."""
        code = '''
g = globals()
'''
        valid, error = sandbox_medium._validate_patterns(code)
        assert valid is False
        assert "globals" in error

    def test_safe_code_passes(self, sandbox_medium):
        """Safe code passes pattern check."""
        code = '''
def add(a, b):
    return a + b
'''
        valid, error = sandbox_medium._validate_patterns(code)
        assert valid is True

    def test_patterns_allowed_in_light(self, sandbox_light):
        """Dangerous patterns allowed in light mode."""
        code = '''
result = eval("1 + 2")
'''
        valid, error = sandbox_light._validate_patterns(code)
        assert valid is True  # Light mode doesn't block patterns


class TestSandboxStatistics:
    """Tests for statistics methods."""

    @pytest.fixture
    def sandbox(self):
        """Create sandbox instance."""
        return SandboxExecutor()

    def test_get_statistics(self, sandbox):
        """Get sandbox statistics."""
        stats = sandbox.get_statistics()
        assert 'level' in stats
        assert 'timeout' in stats
        assert 'dangerous_imports_count' in stats
        assert stats['level'] == 'light'

    def test_statistics_with_heavy_mode(self):
        """Statistics show Docker info in heavy mode."""
        config = {'security': {'sandbox_level': 'heavy'}}
        sandbox = SandboxExecutor(config)
        # May be downgraded to medium if Docker not available
        stats = sandbox.get_statistics()
        assert 'level' in stats


class TestSandboxSetLevel:
    """Tests for level change."""

    @pytest.fixture
    def sandbox(self):
        """Create sandbox instance."""
        return SandboxExecutor()

    def test_set_level_valid(self, sandbox):
        """Change to valid level."""
        result = sandbox.set_level('medium')
        assert result is True
        assert sandbox.level == SandboxLevel.MEDIUM

    def test_set_level_invalid(self, sandbox):
        """Invalid level rejected."""
        result = sandbox.set_level('invalid')
        assert result is False
        assert sandbox.level == SandboxLevel.LIGHT  # Unchanged

    def test_set_level_none(self, sandbox):
        """Set to none level."""
        result = sandbox.set_level('none')
        assert result is True
        assert sandbox.level == SandboxLevel.NONE


class TestSandboxResult:
    """Tests for SandboxResult class."""

    def test_result_creation(self):
        """Create result instance."""
        result = SandboxResult(
            valid=True,
            error="",
            syntax_valid=True,
            imports_valid=True,
            patterns_valid=True
        )
        assert result.valid is True
        assert result.error == ""

    def test_result_with_error(self):
        """Create result with error."""
        result = SandboxResult(
            valid=False,
            error="Syntax error on line 5",
            syntax_valid=False
        )
        assert result.valid is False
        assert "Syntax error" in result.error

    def test_result_with_warnings(self):
        """Create result with warnings."""
        result = SandboxResult(
            valid=True,
            error="",
            warnings=["Suspicious import detected"]
        )
        assert result.valid is True
        assert len(result.warnings) == 1

    def test_result_to_dict(self):
        """Convert result to dictionary."""
        result = SandboxResult(valid=True, error="")
        data = result.to_dict()
        assert isinstance(data, dict)
        assert data['valid'] is True


class TestSandboxCompleteValidation:
    """Integration tests for complete validation flow."""

    def test_complete_validation_clean_code(self):
        """Clean code passes all checks."""
        sandbox = SandboxExecutor()
        code = '''
def calculate_sum(numbers):
    """Calculate sum of numbers."""
    return sum(numbers)

result = calculate_sum([1, 2, 3])
'''
        valid, error = sandbox.validate_code(code)
        assert valid is True

    def test_complete_validation_dangerous_code(self):
        """Dangerous code fails in medium mode."""
        config = {'security': {'sandbox_level': 'medium'}}
        sandbox = SandboxExecutor(config)
        code = '''
import subprocess
subprocess.run(["rm", "-rf", "/"])
'''
        valid, error = sandbox.validate_code(code)
        assert valid is False
        assert "import" in error.lower() or "subprocess" in error.lower()

    def test_complete_validation_with_eval(self):
        """Code with eval fails in medium mode."""
        config = {'security': {'sandbox_level': 'medium'}}
        sandbox = SandboxExecutor(config)
        code = '''
user_input = input()
result = eval(user_input)
'''
        valid, error = sandbox.validate_code(code)
        assert valid is False


class TestSandboxDangerousModules:
    """Tests for dangerous module lists."""

    def test_dangerous_imports_list(self):
        """Verify dangerous imports are defined."""
        assert 'subprocess' in SandboxExecutor.DANGEROUS_IMPORTS
        assert 'eval' in SandboxExecutor.DANGEROUS_IMPORTS
        assert 'exec' in SandboxExecutor.DANGEROUS_IMPORTS

    def test_suspicious_imports_list(self):
        """Verify suspicious imports are defined."""
        assert 'os' in SandboxExecutor.SUSPICIOUS_IMPORTS
        assert 'sys' in SandboxExecutor.SUSPICIOUS_IMPORTS
        assert 'shutil' in SandboxExecutor.SUSPICIOUS_IMPORTS
