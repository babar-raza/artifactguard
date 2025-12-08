"""Tests for patch_guard.py safety validation layer.

DOCGEN:LLM-FIRST
Purpose: Comprehensive test coverage for PatchGuard validation methods
Usage: Run with pytest tests/test_patch_guard.py
Context: Ensures patch guard correctly validates and rejects dangerous fixes
Dependencies: pytest, sys.path manipulation
Returns: Test results via pytest
"""

import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import pytest
from patch_guard import PatchGuard, ValidationResult


@pytest.fixture
def default_config():
    """Provide default configuration for tests.

    DOCGEN:LLM-FIRST
    Purpose: Create standard test configuration matching global.yaml.example
    Usage: Use as pytest fixture in test functions
    Context: Provides consistent config for PatchGuard instantiation
    Dependencies: None
    Returns: Dict with safety and self_documentation sections
    """
    return {
        'safety': {
            'max_patch_size_percent': 30,
        },
        'self_documentation': {
            'require_docstrings': True,
            'min_docstring_length': 10,
            'require_docgen_markers': True,
            'docgen_required_fields': [
                'Purpose:', 'Usage:', 'Context:', 'Dependencies:', 'Returns:'
            ],
            'enforce_test_updates': True,
            'test_update_mode': 'warning',
            'allow_exceptions': ['__init__', '__str__', '__repr__']
        }
    }


@pytest.fixture
def patch_guard(default_config):
    """Create PatchGuard instance for testing.

    DOCGEN:LLM-FIRST
    Purpose: Instantiate PatchGuard with default config for tests
    Usage: Use as pytest fixture in test functions
    Context: Provides ready-to-use PatchGuard instance
    Dependencies: default_config fixture
    Returns: PatchGuard instance
    """
    return PatchGuard(default_config)


class TestPatchSizeValidation:
    """Test suite for patch size validation.

    DOCGEN:LLM-FIRST
    Purpose: Verify patch size limits are correctly enforced
    Usage: Run via pytest discovery
    Context: Tests _check_patch_size() method
    Dependencies: pytest, patch_guard fixture
    Returns: Test pass/fail via pytest
    """

    def test_small_patch_accepted(self, patch_guard):
        """Test that small patches are accepted.

        DOCGEN:LLM-FIRST
        Purpose: Verify patches within size threshold pass validation
        Usage: pytest runs automatically
        Context: Basic acceptance test for valid patches
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = "line1\nline2\nline3\nline4\nline5\nline6\nline7\nline8\nline9\nline10\n"
        new = "line1\nline2\nline3\nline4\nline5\nline6\nline7\nline8\nline9\nline10\nline11\n"

        result = patch_guard._check_patch_size(old, new)

        assert result.valid is True
        assert result.severity == "safe"

    def test_large_patch_rejected(self, patch_guard):
        """Test that large patches are rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify patches exceeding size threshold are rejected
        Usage: pytest runs automatically
        Context: Ensures protection against overly destructive changes
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = "line1\nline2\nline3\n"
        new = "line1\nline2\nline3\nline4\nline5\nline6\nline7\n"  # 133% increase

        result = patch_guard._check_patch_size(old, new)

        assert result.valid is False
        assert result.severity == "danger"
        assert "Patch too large" in result.reason

    def test_empty_file_handling(self, patch_guard):
        """Test handling of empty original file.

        DOCGEN:LLM-FIRST
        Purpose: Verify patch size calculation handles edge case of empty files
        Usage: pytest runs automatically
        Context: Prevents division by zero errors
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = ""
        new = "line1\nline2\n"

        result = patch_guard._check_patch_size(old, new)

        # Should handle gracefully (100% change is expected for new files)
        assert result.valid is False  # 100% > 30% threshold
        assert result.severity == "danger"


class TestSyntaxValidation:
    """Test suite for Python syntax validation.

    DOCGEN:LLM-FIRST
    Purpose: Verify Python syntax checking correctly identifies valid/invalid code
    Usage: Run via pytest discovery
    Context: Tests _check_python_syntax() method
    Dependencies: pytest, patch_guard fixture
    Returns: Test pass/fail via pytest
    """

    def test_valid_python_accepted(self, patch_guard):
        """Test that valid Python code is accepted.

        DOCGEN:LLM-FIRST
        Purpose: Verify syntactically correct Python passes validation
        Usage: pytest runs automatically
        Context: Basic acceptance test for valid syntax
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        code = """
def hello():
    return "world"

class MyClass:
    def __init__(self):
        self.value = 42
"""
        result = patch_guard._check_python_syntax(code)

        assert result.valid is True
        assert result.severity == "safe"

    def test_invalid_syntax_rejected(self, patch_guard):
        """Test that syntax errors are caught.

        DOCGEN:LLM-FIRST
        Purpose: Verify syntactically incorrect Python is rejected
        Usage: pytest runs automatically
        Context: Ensures fixes with syntax errors are not applied
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        code = """
def hello(
    return "world"  # Missing closing parenthesis
"""
        result = patch_guard._check_python_syntax(code)

        assert result.valid is False
        assert result.severity == "danger"
        assert "Syntax error" in result.reason


class TestImportChecking:
    """Test suite for import validation.

    DOCGEN:LLM-FIRST
    Purpose: Verify import removal detection works correctly
    Usage: Run via pytest discovery
    Context: Tests _check_imports() and _extract_imports() methods
    Dependencies: pytest, patch_guard fixture
    Returns: Test pass/fail via pytest
    """

    def test_imports_preserved(self, patch_guard):
        """Test that preserved imports pass validation.

        DOCGEN:LLM-FIRST
        Purpose: Verify no error when imports remain unchanged
        Usage: pytest runs automatically
        Context: Basic acceptance test for import preservation
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
import os
import sys
from pathlib import Path

def func():
    pass
"""
        new = """
import os
import sys
from pathlib import Path

def func():
    return 42
"""
        result = patch_guard._check_imports(old, new)

        assert result.valid is True
        assert result.severity == "safe"

    def test_import_removal_detected(self, patch_guard):
        """Test that import removal is detected.

        DOCGEN:LLM-FIRST
        Purpose: Verify warning when imports are removed from code
        Usage: pytest runs automatically
        Context: Ensures protection against accidental import deletion
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
import os
import sys
from pathlib import Path

def func():
    pass
"""
        new = """
import os

def func():
    pass
"""
        result = patch_guard._check_imports(old, new)

        assert result.valid is False
        assert result.severity == "warning"
        assert "Imports removed" in result.reason
        assert "sys" in result.details['removed_imports']

    def test_import_addition_allowed(self, patch_guard):
        """Test that adding imports is allowed.

        DOCGEN:LLM-FIRST
        Purpose: Verify new imports don't trigger validation failure
        Usage: pytest runs automatically
        Context: Ensures fixes can add necessary imports
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
import os

def func():
    pass
"""
        new = """
import os
import sys
from pathlib import Path

def func():
    pass
"""
        result = patch_guard._check_imports(old, new)

        assert result.valid is True
        assert result.severity == "safe"


class TestLogicDeletion:
    """Test suite for logic deletion detection.

    DOCGEN:LLM-FIRST
    Purpose: Verify detection of significant function/class deletion
    Usage: Run via pytest discovery
    Context: Tests _check_logic_deletion() method
    Dependencies: pytest, patch_guard fixture
    Returns: Test pass/fail via pytest
    """

    def test_minor_changes_accepted(self, patch_guard):
        """Test that minor logic changes are accepted.

        DOCGEN:LLM-FIRST
        Purpose: Verify small changes to functions don't trigger deletion warning
        Usage: pytest runs automatically
        Context: Allows normal refactoring and fixes
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def func1():
    pass

def func2():
    pass

def func3():
    pass
"""
        new = """
def func1():
    return 42

def func2():
    pass

def func3():
    pass
"""
        result = patch_guard._check_logic_deletion(old, new)

        assert result.valid is True
        assert result.severity == "safe"

    def test_significant_function_deletion_rejected(self, patch_guard):
        """Test that deleting >30% of functions is rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify protection against large-scale function deletion
        Usage: pytest runs automatically
        Context: Prevents destructive changes to codebase
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def func1():
    pass

def func2():
    pass

def func3():
    pass

def func4():
    pass

def func5():
    pass
"""
        new = """
def func1():
    pass

def func2():
    pass
"""
        result = patch_guard._check_logic_deletion(old, new)

        assert result.valid is False
        assert result.severity == "danger"
        assert "function deletion" in result.reason.lower()

    def test_significant_class_deletion_rejected(self, patch_guard):
        """Test that deleting >30% of classes is rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify protection against large-scale class deletion
        Usage: pytest runs automatically
        Context: Prevents destructive changes to class structure
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
class Class1:
    pass

class Class2:
    pass

class Class3:
    pass

class Class4:
    pass
"""
        new = """
class Class1:
    pass
"""
        result = patch_guard._check_logic_deletion(old, new)

        assert result.valid is False
        assert result.severity == "danger"
        assert "class deletion" in result.reason.lower()


class TestDocstringRequirement:
    """Test suite for docstring requirement enforcement.

    DOCGEN:LLM-FIRST
    Purpose: Verify v3.7 docstring requirement is correctly enforced
    Usage: Run via pytest discovery
    Context: Tests _check_docstring_requirement() method
    Dependencies: pytest, patch_guard fixture
    Returns: Test pass/fail via pytest
    """

    def test_new_function_with_docstring_accepted(self, patch_guard):
        """Test that new functions with docstrings are accepted.

        DOCGEN:LLM-FIRST
        Purpose: Verify properly documented new functions pass validation
        Usage: pytest runs automatically
        Context: Ensures self-documentation requirement is satisfiable
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def existing_func():
    pass
"""
        new = '''
def existing_func():
    pass

def new_func():
    """This is a valid docstring."""
    return 42
'''
        result = patch_guard._check_docstring_requirement(old, new)

        assert result.valid is True
        assert result.severity == "safe"

    def test_new_function_without_docstring_rejected(self, patch_guard):
        """Test that new functions without docstrings are rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify undocumented new functions fail validation
        Usage: pytest runs automatically
        Context: Enforces v3.7 self-documentation requirement
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def existing_func():
    pass
"""
        new = """
def existing_func():
    pass

def new_func():
    return 42
"""
        result = patch_guard._check_docstring_requirement(old, new)

        assert result.valid is False
        assert result.severity == "danger"
        assert "Missing docstrings" in result.reason
        assert "new_func" in result.details['missing_docstrings']

    def test_short_docstring_rejected(self, patch_guard):
        """Test that docstrings below minimum length are rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify minimum docstring length requirement is enforced
        Usage: pytest runs automatically
        Context: Prevents trivial/placeholder docstrings
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def existing_func():
    pass
"""
        new = '''
def existing_func():
    pass

def new_func():
    """Short"""
    return 42
'''
        result = patch_guard._check_docstring_requirement(old, new)

        assert result.valid is False
        assert result.severity == "danger"

    def test_exception_functions_allowed(self, patch_guard):
        """Test that exception functions can skip docstring requirement.

        DOCGEN:LLM-FIRST
        Purpose: Verify __init__, __str__, __repr__ can omit docstrings
        Usage: pytest runs automatically
        Context: Allows common Python special methods to skip requirement
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
class MyClass:
    pass
"""
        new = """
class MyClass:
    def __init__(self):
        self.value = 42

    def __str__(self):
        return str(self.value)
"""
        result = patch_guard._check_docstring_requirement(old, new)

        assert result.valid is True
        assert result.severity == "safe"


class TestDocgenMarkerRequirement:
    """Test suite for DOCGEN marker requirement enforcement.

    DOCGEN:LLM-FIRST
    Purpose: Verify v3.7 DOCGEN marker requirement is correctly enforced
    Usage: Run via pytest discovery
    Context: Tests _check_docgen_marker_requirement() method
    Dependencies: pytest, patch_guard fixture
    Returns: Test pass/fail via pytest
    """

    def test_new_function_with_complete_docgen_accepted(self, patch_guard):
        """Test that new functions with complete DOCGEN markers are accepted.

        DOCGEN:LLM-FIRST
        Purpose: Verify properly marked new functions pass validation
        Usage: pytest runs automatically
        Context: Ensures DOCGEN requirement is satisfiable
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def existing_func():
    pass
"""
        new = '''
def existing_func():
    pass

def new_func():
    """Do something useful.

    DOCGEN:LLM-FIRST
    Purpose: Example function
    Usage: Call it directly
    Context: Test context
    Dependencies: None required
    Returns: Integer value
    """
    return 42
'''
        result = patch_guard._check_docgen_marker_requirement(old, new)

        assert result.valid is True
        assert result.severity == "safe"

    def test_new_function_without_docgen_rejected(self, patch_guard):
        """Test that new functions without DOCGEN markers are rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify functions lacking DOCGEN markers fail validation
        Usage: pytest runs automatically
        Context: Enforces v3.7 LLM-first documentation requirement
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def existing_func():
    pass
"""
        new = '''
def existing_func():
    pass

def new_func():
    """This has a docstring but no DOCGEN marker."""
    return 42
'''
        result = patch_guard._check_docgen_marker_requirement(old, new)

        assert result.valid is False
        assert result.severity == "danger"
        assert "Missing DOCGEN markers" in result.reason

    def test_incomplete_docgen_rejected(self, patch_guard):
        """Test that incomplete DOCGEN markers are rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify all required DOCGEN fields must be present
        Usage: pytest runs automatically
        Context: Ensures comprehensive documentation
        Dependencies: patch_guard fixture
        Returns: None (assertion failure indicates test failure)
        """
        old = """
def existing_func():
    pass
"""
        new = '''
def existing_func():
    pass

def new_func():
    """Do something.

    DOCGEN:LLM-FIRST
    Purpose: Example function
    Usage: Call it
    """
    return 42
'''
        result = patch_guard._check_docgen_marker_requirement(old, new)

        assert result.valid is False
        assert result.severity == "danger"
        assert "incomplete" in result.reason.lower() or "Missing DOCGEN markers" in result.reason


class TestTestUpdateRequirement:
    """Test suite for test update requirement enforcement.

    DOCGEN:LLM-FIRST
    Purpose: Verify v3.7 test update detection works correctly
    Usage: Run via pytest discovery
    Context: Tests _check_test_update_requirement() method
    Dependencies: pytest, patch_guard fixture, tmp_path
    Returns: Test pass/fail via pytest
    """

    def test_no_signature_changes_accepted(self, patch_guard, tmp_path):
        """Test that changes without signature modifications pass.

        DOCGEN:LLM-FIRST
        Purpose: Verify implementation changes don't trigger test warnings
        Usage: pytest runs automatically
        Context: Allows refactoring that doesn't change interfaces
        Dependencies: patch_guard fixture, tmp_path
        Returns: None (assertion failure indicates test failure)
        """
        file_path = tmp_path / "example.py"

        old = """
def func(a, b):
    return a + b
"""
        new = """
def func(a, b):
    return a + b + 1
"""
        result = patch_guard._check_test_update_requirement(file_path, old, new)

        assert result.valid is True
        assert result.severity == "safe"

    def test_signature_change_without_test_file_warning(self, patch_guard, tmp_path):
        """Test that signature changes without test file raise warning.

        DOCGEN:LLM-FIRST
        Purpose: Verify warning when signatures change but no test file exists
        Usage: pytest runs automatically
        Context: Flags potential need for test creation
        Dependencies: patch_guard fixture, tmp_path
        Returns: None (assertion failure indicates test failure)
        """
        file_path = tmp_path / "example.py"

        old = """
def func(a, b):
    return a + b
"""
        new = """
def func(a, b, c):
    return a + b + c
"""
        result = patch_guard._check_test_update_requirement(file_path, old, new)

        # In warning mode, should be valid but with warning severity
        assert result.valid is True  # warning mode allows this
        assert "signature" in result.reason.lower() or result.severity == "warning"

    def test_signature_change_with_test_file_accepted(self, patch_guard, tmp_path):
        """Test that signature changes with test file are accepted.

        DOCGEN:LLM-FIRST
        Purpose: Verify test file existence satisfies requirement
        Usage: pytest runs automatically
        Context: Allows signature changes when tests present
        Dependencies: patch_guard fixture, tmp_path
        Returns: None (assertion failure indicates test failure)
        """
        # Create source file and test file
        file_path = tmp_path / "example.py"
        test_path = tmp_path / "test_example.py"
        test_path.write_text("# Test file")

        old = """
def func(a, b):
    return a + b
"""
        new = """
def func(a, b, c):
    return a + b + c
"""
        result = patch_guard._check_test_update_requirement(file_path, old, new)

        # Should pass because test file exists
        assert result.valid is True


class TestFullValidation:
    """Test suite for complete patch validation pipeline.

    DOCGEN:LLM-FIRST
    Purpose: Verify full validate_patch() integrates all checks correctly
    Usage: Run via pytest discovery
    Context: Tests validate_patch() method end-to-end
    Dependencies: pytest, patch_guard fixture, tmp_path
    Returns: Test pass/fail via pytest
    """

    def test_valid_patch_passes_all_checks(self, tmp_path):
        """Test that a fully valid patch passes all checks.

        DOCGEN:LLM-FIRST
        Purpose: Verify properly documented, safe patches are accepted
        Usage: pytest runs automatically
        Context: Integration test for complete validation pipeline
        Dependencies: patch_guard fixture, tmp_path
        Returns: None (assertion failure indicates test failure)
        """
        # Use custom config with higher threshold for this test
        config = {
            'safety': {
                'max_patch_size_percent': 50,  # Higher threshold for this test
            },
            'self_documentation': {
                'require_docstrings': True,
                'min_docstring_length': 10,
                'require_docgen_markers': True,
                'docgen_required_fields': [
                    'Purpose:', 'Usage:', 'Context:', 'Dependencies:', 'Returns:'
                ],
                'enforce_test_updates': True,
                'test_update_mode': 'warning',
                'allow_exceptions': ['__init__', '__str__', '__repr__']
            }
        }
        patch_guard = PatchGuard(config)
        file_path = tmp_path / "example.py"

        old = '''
def existing_func():
    """Existing function."""
    return 1

def another_func():
    """Another function."""
    return 2

def third_func():
    """Third function."""
    return 3

def fourth_func():
    """Fourth function."""
    return 4

def fifth_func():
    """Fifth function."""
    return 5

def sixth_func():
    """Sixth function."""
    return 6

def seventh_func():
    """Seventh function."""
    return 7
'''
        new = '''
def existing_func():
    """Existing function."""
    return 1

def another_func():
    """Another function."""
    return 2

def third_func():
    """Third function."""
    return 3

def fourth_func():
    """Fourth function."""
    return 4

def fifth_func():
    """Fifth function."""
    return 5

def sixth_func():
    """Sixth function."""
    return 6

def seventh_func():
    """Seventh function."""
    return 7

def new_func(a, b):
    """Calculate sum of two numbers.

    DOCGEN:LLM-FIRST
    Purpose: Add two numbers together
    Usage: result = new_func(1, 2)
    Context: Simple arithmetic operation
    Dependencies: None
    Returns: Sum of a and b
    """
    return a + b
'''
        result = patch_guard.validate_patch(file_path, old, new)

        assert result.valid is True
        assert result.severity == "safe"
        assert "All safety checks passed" in result.reason

    def test_invalid_patch_rejected(self, patch_guard, tmp_path):
        """Test that patches failing any check are rejected.

        DOCGEN:LLM-FIRST
        Purpose: Verify validation pipeline rejects unsafe patches
        Usage: pytest runs automatically
        Context: Ensures safety checks are actually enforced
        Dependencies: patch_guard fixture, tmp_path
        Returns: None (assertion failure indicates test failure)
        """
        file_path = tmp_path / "example.py"

        old = """
def func1():
    pass

def func2():
    pass

def func3():
    pass
"""
        new = """
def func1(
    pass  # Syntax error
"""
        result = patch_guard.validate_patch(file_path, old, new)

        assert result.valid is False
        assert result.severity == "danger"

    def test_non_python_file_basic_checks_only(self, patch_guard, tmp_path):
        """Test that non-Python files skip Python-specific checks.

        DOCGEN:LLM-FIRST
        Purpose: Verify only relevant checks run for non-Python files
        Usage: pytest runs automatically
        Context: Ensures system can handle multiple file types
        Dependencies: patch_guard fixture, tmp_path
        Returns: None (assertion failure indicates test failure)
        """
        file_path = tmp_path / "example.txt"

        old = "Hello world\nLine 2\nLine 3\nLine 4\nLine 5\n"
        new = "Hello world\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6\n"

        result = patch_guard.validate_patch(file_path, old, new)

        # Should only check patch size, not Python-specific things
        assert result.valid is True
        assert result.severity == "safe"


class TestConfigurability:
    """Test suite for configuration options.

    DOCGEN:LLM-FIRST
    Purpose: Verify PatchGuard respects configuration settings
    Usage: Run via pytest discovery
    Context: Tests configuration-based behavior changes
    Dependencies: pytest
    Returns: Test pass/fail via pytest
    """

    def test_disabled_docstring_requirement(self):
        """Test that disabling docstring requirement works.

        DOCGEN:LLM-FIRST
        Purpose: Verify docstring checks can be disabled via config
        Usage: pytest runs automatically
        Context: Allows flexibility in enforcement
        Dependencies: None
        Returns: None (assertion failure indicates test failure)
        """
        config = {
            'safety': {},
            'self_documentation': {
                'require_docstrings': False,
            }
        }
        guard = PatchGuard(config)

        old = """
def func1():
    pass
"""
        new = """
def func1():
    pass

def func2():
    pass
"""
        result = guard._check_docstring_requirement(old, new)

        assert result.valid is True
        assert "disabled" in result.reason.lower()

    def test_disabled_docgen_requirement(self):
        """Test that disabling DOCGEN requirement works.

        DOCGEN:LLM-FIRST
        Purpose: Verify DOCGEN checks can be disabled via config
        Usage: pytest runs automatically
        Context: Allows flexibility in enforcement
        Dependencies: None
        Returns: None (assertion failure indicates test failure)
        """
        config = {
            'safety': {},
            'self_documentation': {
                'require_docgen_markers': False,
            }
        }
        guard = PatchGuard(config)

        old = """
def func1():
    pass
"""
        new = '''
def func1():
    pass

def func2():
    """Docstring without DOCGEN."""
    pass
'''
        result = guard._check_docgen_marker_requirement(old, new)

        assert result.valid is True
        assert "disabled" in result.reason.lower()

    def test_custom_max_patch_size(self):
        """Test that custom max patch size is respected.

        DOCGEN:LLM-FIRST
        Purpose: Verify patch size threshold is configurable
        Usage: pytest runs automatically
        Context: Allows tuning safety thresholds per project
        Dependencies: None
        Returns: None (assertion failure indicates test failure)
        """
        config = {
            'safety': {
                'max_patch_size_percent': 50,  # More permissive
            },
            'self_documentation': {}
        }
        guard = PatchGuard(config)

        old = "line1\nline2\nline3\n"
        new = "line1\nline2\nline3\nline4\nline5\n"  # 66% increase

        result = guard._check_patch_size(old, new)

        # Should be rejected (66% > 50%)
        assert result.valid is False
