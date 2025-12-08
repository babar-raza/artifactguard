"""Tests for test runner integration.

Comprehensive test suite for TestRunner class covering successful execution,
failure detection, timeout handling, targeted test selection, and failure
type classification.

DOCGEN:LLM-FIRST
Purpose: Validate test runner functionality including failure type detection
Usage: pytest tests/test_test_runner.py
Context: Ensures test runner correctly validates fixes and classifies failures
Dependencies: pytest, tempfile, pathlib, unittest.mock
Returns: Test execution results via pytest
"""

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from src.test_runner import TestResult, TestRunner


class TestTestResult:
    """Tests for TestResult dataclass.

    DOCGEN:LLM-FIRST
    Purpose: Validate TestResult dataclass initialization and field defaults
    Usage: pytest tests/test_test_runner.py::TestTestResult
    Context: Ensures TestResult properly encapsulates test execution results
    Dependencies: pytest, TestResult
    Returns: Test pass/fail status
    """

    def test_test_result_initialization(self):
        """Test TestResult can be initialized with required fields.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestResult accepts all required parameters
        Usage: Called by pytest during test execution
        Context: Validates basic dataclass functionality
        Dependencies: TestResult
        Returns: None (assertion-based test)
        """
        result = TestResult(
            success=True,
            stdout="All tests passed",
            stderr="",
            duration=1.5
        )

        assert result.success is True
        assert result.stdout == "All tests passed"
        assert result.stderr == ""
        assert result.duration == 1.5
        assert result.failed_tests == []
        assert result.failure_type is None
        assert result.exit_code == 0

    def test_test_result_with_failures(self):
        """Test TestResult handles failure information.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestResult correctly stores failure details
        Usage: Called by pytest during test execution
        Context: Validates failure tracking functionality
        Dependencies: TestResult
        Returns: None (assertion-based test)
        """
        result = TestResult(
            success=False,
            stdout="FAILED tests/test_utils.py::test_parse",
            stderr="AssertionError: expected 5 got 3",
            duration=2.3,
            failed_tests=["tests/test_utils.py::test_parse"],
            failure_type="test_failure",
            exit_code=1
        )

        assert result.success is False
        assert len(result.failed_tests) == 1
        assert result.failure_type == "test_failure"
        assert result.exit_code == 1


class TestTestRunner:
    """Tests for TestRunner class.

    DOCGEN:LLM-FIRST
    Purpose: Comprehensive validation of TestRunner methods and integration
    Usage: pytest tests/test_test_runner.py::TestTestRunner
    Context: Main test suite for test runner functionality
    Dependencies: pytest, unittest.mock, tempfile
    Returns: Test pass/fail status
    """

    def test_initialization(self):
        """Test TestRunner initializes with default config.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner accepts configuration and sets defaults
        Usage: Called by pytest during test execution
        Context: Validates constructor and configuration loading
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {
            'test_command': 'pytest --maxfail=1',
            'test_timeout_seconds': 300,
            'require_test_validation': True,
            'project_root': Path.cwd()
        }

        runner = TestRunner(config)

        assert runner.test_command == 'pytest --maxfail=1'
        assert runner.test_timeout == 300
        assert runner.require_test_validation is True
        assert runner.project_root == Path.cwd()

    def test_initialization_with_defaults(self):
        """Test TestRunner uses defaults when config incomplete.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner provides sensible defaults for missing config
        Usage: Called by pytest during test execution
        Context: Ensures robustness when config is minimal
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {}
        runner = TestRunner(config)

        assert runner.test_command == 'pytest --maxfail=1 --tb=short'
        assert runner.test_timeout == 300
        assert runner.require_test_validation is True

    @patch('src.test_runner.subprocess.run')
    def test_successful_test_execution(self, mock_run):
        """Test successful pytest execution.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner correctly handles successful test runs
        Usage: Called by pytest with subprocess.run mocked
        Context: Tests happy path where all tests pass
        Dependencies: unittest.mock, subprocess
        Returns: None (assertion-based test)
        """
        # Mock successful pytest execution
        mock_run.return_value = Mock(
            returncode=0,
            stdout="===== 5 passed in 2.3s =====",
            stderr=""
        )

        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "tests" / "test_module.py"
            test_file.parent.mkdir(parents=True, exist_ok=True)
            test_file.write_text("def test_example(): pass")

            result = runner._execute_pytest([str(test_file)])

            assert result.success is True
            assert result.exit_code == 0
            assert "passed" in result.stdout
            assert result.failure_type is None

    @patch('src.test_runner.subprocess.run')
    def test_failed_test_detection(self, mock_run):
        """Test detection of failed tests.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner detects and parses test failures
        Usage: Called by pytest with subprocess.run mocked
        Context: Tests failure detection and parsing
        Dependencies: unittest.mock, subprocess
        Returns: None (assertion-based test)
        """
        # Mock failed pytest execution
        mock_run.return_value = Mock(
            returncode=1,
            stdout="FAILED tests/test_utils.py::test_parse - AssertionError",
            stderr=""
        )

        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        result = runner._execute_pytest(["tests/test_utils.py"])

        assert result.success is False
        assert result.exit_code == 1
        assert len(result.failed_tests) == 1
        assert result.failed_tests[0] == "tests/test_utils.py::test_parse"
        assert result.failure_type == "test_failure"

    @patch('src.test_runner.subprocess.run')
    def test_timeout_handling(self, mock_run):
        """Test handling of test timeouts.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner properly handles subprocess timeout
        Usage: Called by pytest with subprocess.run raising TimeoutExpired
        Context: Tests timeout error handling
        Dependencies: unittest.mock, subprocess
        Returns: None (assertion-based test)
        """
        # Mock timeout
        import subprocess
        mock_run.side_effect = subprocess.TimeoutExpired(cmd='pytest', timeout=300)

        config = {'test_timeout_seconds': 300, 'project_root': Path.cwd()}
        runner = TestRunner(config)

        result = runner._execute_pytest(["tests/test_slow.py"])

        assert result.success is False
        assert result.failure_type == 'timeout'
        assert "Timeout" in result.stderr

    def test_targeted_test_selection(self):
        """Test targeted test execution for specific file.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner finds and runs only relevant tests
        Usage: Called by pytest during test execution
        Context: Tests targeted test discovery and execution
        Dependencies: tempfile, Path
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            project_root = Path(tmpdir)
            tests_dir = project_root / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)

            # Create test file
            test_file = tests_dir / "test_utils.py"
            test_file.write_text("def test_example(): pass")

            # Create source file
            src_file = project_root / "src" / "utils.py"
            src_file.parent.mkdir(parents=True, exist_ok=True)
            src_file.write_text("def example(): pass")

            config = {'project_root': project_root, 'require_test_validation': True}
            runner = TestRunner(config)

            # Find test file
            found_test = runner._get_test_file(src_file)
            assert found_test == test_file

    def test_failure_type_classification_syntax_error(self):
        """Test detection of syntax errors.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner correctly classifies syntax errors (WF-2)
        Usage: Called by pytest during test execution
        Context: Tests failure type detection for syntax errors
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        stdout = ""
        stderr = "SyntaxError: invalid syntax (utils.py, line 10)"

        failure_type = runner.detect_failure_type(stdout, stderr)
        assert failure_type == 'syntax_error'

    def test_failure_type_classification_import_error(self):
        """Test detection of import errors.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner correctly classifies import errors (WF-2)
        Usage: Called by pytest during test execution
        Context: Tests failure type detection for import errors
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        stdout = "ERROR collecting tests/test_utils.py"
        stderr = "ModuleNotFoundError: No module named 'requests'"

        failure_type = runner.detect_failure_type(stdout, stderr)
        assert failure_type == 'import_error'

    def test_failure_type_classification_test_failure(self):
        """Test detection of test assertion failures.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner correctly classifies test failures (WF-2)
        Usage: Called by pytest during test execution
        Context: Tests failure type detection for assertion failures
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        stdout = "FAILED tests/test_utils.py::test_parse - AssertionError: assert 3 == 5"
        stderr = ""

        failure_type = runner.detect_failure_type(stdout, stderr)
        assert failure_type == 'test_failure'

    def test_parse_test_output_multiple_failures(self):
        """Test parsing multiple failed tests from output.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner extracts all failed test names
        Usage: Called by pytest during test execution
        Context: Tests parsing of pytest output with multiple failures
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        stdout = """
FAILED tests/test_utils.py::test_parse - AssertionError
FAILED tests/test_utils.py::test_format - TypeError
FAILED tests/test_api.py::test_request - ConnectionError
===== 3 failed, 2 passed in 5.2s =====
        """
        stderr = ""

        failed_tests, failure_type = runner.parse_test_output(stdout, stderr)

        assert len(failed_tests) == 3
        assert "tests/test_utils.py::test_parse" in failed_tests
        assert "tests/test_utils.py::test_format" in failed_tests
        assert "tests/test_api.py::test_request" in failed_tests
        assert failure_type == 'test_failure'

    def test_build_pytest_command(self):
        """Test pytest command construction.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner builds correct pytest command line
        Usage: Called by pytest during test execution
        Context: Tests command building logic
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {
            'test_command': 'pytest --maxfail=1 --tb=short',
            'project_root': Path.cwd()
        }
        runner = TestRunner(config)

        cmd = runner._build_pytest_command(["tests/test_utils.py"])

        assert cmd == ['pytest', '--maxfail=1', '--tb=short', 'tests/test_utils.py']

    def test_run_tests_with_validation_disabled(self):
        """Test TestRunner skips tests when validation disabled.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner respects require_test_validation config
        Usage: Called by pytest during test execution
        Context: Tests configuration-based test skipping
        Dependencies: TestRunner
        Returns: None (assertion-based test)
        """
        config = {
            'require_test_validation': False,
            'project_root': Path.cwd()
        }
        runner = TestRunner(config)

        result = runner.run_tests(Path("src/any_file.py"))

        assert result.success is True
        assert "disabled" in result.stdout.lower()

    def test_no_test_file_found(self):
        """Test handling when no test file exists.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner gracefully handles missing test files
        Usage: Called by pytest during test execution
        Context: Tests behavior when test file doesn't exist
        Dependencies: tempfile, TestRunner
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            project_root = Path(tmpdir)
            src_file = project_root / "src" / "new_module.py"
            src_file.parent.mkdir(parents=True, exist_ok=True)
            src_file.write_text("def new_function(): pass")

            config = {'project_root': project_root}
            runner = TestRunner(config)

            result = runner.run_tests(src_file)

            assert result.success is True
            assert "No tests found" in result.stdout

    @patch('src.test_runner.subprocess.run')
    def test_indentation_error_detection(self, mock_run):
        """Test detection of indentation errors.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner classifies IndentationError as syntax_error
        Usage: Called by pytest with subprocess.run mocked
        Context: Tests specific syntax error type detection
        Dependencies: unittest.mock, TestRunner
        Returns: None (assertion-based test)
        """
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="IndentationError: unexpected indent"
        )

        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        result = runner._execute_pytest(["tests/test_bad_indent.py"])

        assert result.success is False
        assert result.failure_type == 'syntax_error'

    def test_get_test_file_alternative_patterns(self):
        """Test finding test files with various naming patterns.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner finds test files using multiple conventions
        Usage: Called by pytest during test execution
        Context: Tests test file discovery with different project structures
        Dependencies: tempfile, TestRunner
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            project_root = Path(tmpdir)

            # Test pattern: tests/unit/test_module.py
            tests_unit_dir = project_root / "tests" / "unit"
            tests_unit_dir.mkdir(parents=True, exist_ok=True)
            test_file = tests_unit_dir / "test_utils.py"
            test_file.write_text("def test_example(): pass")

            src_file = project_root / "src" / "utils.py"
            src_file.parent.mkdir(parents=True, exist_ok=True)
            src_file.write_text("def example(): pass")

            config = {'project_root': project_root}
            runner = TestRunner(config)

            found_test = runner._get_test_file(src_file)
            assert found_test == test_file

    @patch('src.test_runner.subprocess.run')
    def test_execution_error_handling(self, mock_run):
        """Test handling of unexpected execution errors.

        DOCGEN:LLM-FIRST
        Purpose: Verify TestRunner handles subprocess exceptions gracefully
        Usage: Called by pytest with subprocess.run raising exception
        Context: Tests error handling for unexpected failures
        Dependencies: unittest.mock, TestRunner
        Returns: None (assertion-based test)
        """
        mock_run.side_effect = Exception("Unexpected error")

        config = {'project_root': Path.cwd()}
        runner = TestRunner(config)

        result = runner._execute_pytest(["tests/test_module.py"])

        assert result.success is False
        assert result.failure_type == 'execution_error'
        assert "Unexpected error" in result.stderr
