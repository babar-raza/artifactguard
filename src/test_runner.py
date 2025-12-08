"""Test runner for validating fixes.

Runs tests after fixes and rolls back if tests fail. Supports configurable
timeouts, targeted test execution, and failure type detection to distinguish
between test failures, import errors, and syntax errors.

DOCGEN:LLM-FIRST
Purpose: Execute tests to validate code fixes and detect failure types
Usage: runner = TestRunner(config); result = runner.run_tests(file_path)
Context: Critical component of fix validation pipeline preventing broken code
Dependencies: subprocess, pathlib, time, re, typing
Returns: TestResult with success status, output, duration, and failure classification
"""

import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class TestResult:
    """Result of test execution.

    DOCGEN:LLM-FIRST
    Purpose: Encapsulate test execution results with failure type classification
    Usage: result = TestResult(success=True, stdout="...", stderr="")
    Context: Returned by TestRunner methods to communicate test outcomes
    Dependencies: dataclasses
    Returns: TestResult dataclass instance with test execution details
    """
    success: bool
    stdout: str
    stderr: str
    duration: float
    failed_tests: List[str] = field(default_factory=list)
    failure_type: Optional[str] = None  # 'test_failure', 'import_error', 'syntax_error', None
    exit_code: int = 0


class TestRunner:
    """Runs tests to validate fixes with configurable options.

    DOCGEN:LLM-FIRST
    Purpose: Execute pytest with configurable options and classify failure types
    Usage: runner = TestRunner(config); result = runner.run_tests(Path("src/module.py"))
    Context: Validates that code fixes don't break existing tests; integrates with fix pipeline
    Dependencies: subprocess, pathlib, re for pytest execution and output parsing
    Returns: TestRunner instance configured with project test settings
    """

    def __init__(self, config: Dict):
        """Initialize test runner with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Configure test runner with project-specific test command and timeout settings
        Usage: runner = TestRunner({'test_command': 'pytest', 'test_timeout_seconds': 300})
        Context: Called during fix pipeline initialization to set up test validation
        Dependencies: Dict from config_loader
        Returns: None (initializes instance state)
        """
        self.config = config
        self.test_command = config.get('test_command', 'pytest --maxfail=1 --tb=short')
        self.test_timeout = config.get('test_timeout_seconds', 300)  # 5 minutes default
        self.require_test_validation = config.get('require_test_validation', True)
        self.project_root = Path(config.get('project_root', Path.cwd()))

    def run_tests(self, file_path: Path) -> TestResult:
        """Run all tests related to a file.

        DOCGEN:LLM-FIRST
        Purpose: Execute pytest on test file corresponding to source file
        Usage: result = runner.run_tests(Path("src/utils.py"))
        Context: Main entry point for test validation after applying fixes
        Dependencies: _get_test_file, _execute_pytest, parse_test_output
        Returns: TestResult with success status, output, and failure classification
        """
        if not self.require_test_validation:
            return TestResult(
                success=True,
                stdout="Test validation disabled",
                stderr="",
                duration=0.0
            )

        # Determine test file path
        test_file = self._get_test_file(file_path)

        if not test_file or not test_file.exists():
            print(f"  [!]  No test file found for: {file_path.name}")
            return TestResult(
                success=True,  # Pass if no tests exist
                stdout="No tests found",
                stderr="",
                duration=0.0
            )

        print(f"  [8] Running tests: {test_file.name}")
        return self._execute_pytest([str(test_file)])

    def run_targeted_tests(self, file_path: Path) -> TestResult:
        """Run only tests for specific file (not full test suite).

        DOCGEN:LLM-FIRST
        Purpose: Execute minimal set of tests relevant to modified file for faster feedback
        Usage: result = runner.run_targeted_tests(Path("src/utils.py"))
        Context: Optimize test execution time by running only affected tests
        Dependencies: _get_test_file, _execute_pytest
        Returns: TestResult with targeted test execution results
        """
        test_file = self._get_test_file(file_path)

        if not test_file or not test_file.exists():
            return TestResult(
                success=True,
                stdout="No targeted tests found",
                stderr="",
                duration=0.0
            )

        print(f"  [target] Running targeted tests: {test_file.name}")
        return self._execute_pytest([str(test_file)])

    def parse_test_output(self, stdout: str, stderr: str) -> Tuple[List[str], Optional[str]]:
        """Extract failed test names and failure type from pytest output.

        DOCGEN:LLM-FIRST
        Purpose: Parse pytest output to extract list of failed tests and classify failure type
        Usage: failed_tests, failure_type = runner.parse_test_output(stdout, stderr)
        Context: Enables detailed failure reporting and appropriate error handling
        Dependencies: re for regex parsing of pytest output format
        Returns: Tuple of (failed_tests list, failure_type string or None)
        """
        failed_tests = []
        failure_type = self.detect_failure_type(stdout, stderr)

        # Parse failed test names from pytest output
        # Pattern: FAILED tests/test_module.py::test_function_name
        failed_pattern = r'FAILED ([\w/\\.-]+)::([\w_]+)'
        matches = re.findall(failed_pattern, stdout)

        for file_path, test_name in matches:
            failed_tests.append(f"{file_path}::{test_name}")

        return failed_tests, failure_type

    def detect_failure_type(self, stdout: str, stderr: str) -> Optional[str]:
        """Distinguish between test failures, import errors, and syntax errors.

        DOCGEN:LLM-FIRST
        Purpose: Classify test execution failure to determine appropriate recovery action (WF-2)
        Usage: failure_type = runner.detect_failure_type(stdout, stderr)
        Context: Enables intelligent error handling - syntax errors need different fixes than test failures
        Dependencies: re for pattern matching in pytest output
        Returns: String 'syntax_error', 'import_error', 'test_failure', or None if all passed
        """
        combined_output = stdout + "\n" + stderr

        # Check for syntax errors (highest priority - prevents execution)
        syntax_patterns = [
            r'SyntaxError:',
            r'IndentationError:',
            r'TabError:',
            r'invalid syntax',
            r'unexpected EOF'
        ]
        for pattern in syntax_patterns:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return 'syntax_error'

        # Check for import errors (prevents test discovery)
        import_patterns = [
            r'ImportError:',
            r'ModuleNotFoundError:',
            r'cannot import name',
            r'No module named',
            r'ERROR collecting'
        ]
        for pattern in import_patterns:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return 'import_error'

        # Check for test failures (tests ran but assertions failed)
        test_failure_patterns = [
            r'FAILED.*::',
            r'AssertionError:',
            r'\d+ failed',
            r'assert .* == .*'
        ]
        for pattern in test_failure_patterns:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return 'test_failure'

        # No failure detected
        return None

    def _build_pytest_command(self, test_paths: List[str]) -> List[str]:
        """Construct pytest command with options.

        DOCGEN:LLM-FIRST
        Purpose: Build pytest command line with configured options and test paths
        Usage: cmd = runner._build_pytest_command(["tests/test_utils.py"])
        Context: Centralizes pytest command construction for consistency
        Dependencies: test_command config setting
        Returns: List of command arguments for subprocess.run
        """
        # Parse base command (e.g., "pytest --maxfail=1 --tb=short")
        base_cmd = self.test_command.split()

        # Add test paths
        cmd = base_cmd + test_paths

        return cmd

    def _execute_pytest(self, test_paths: List[str]) -> TestResult:
        """Execute pytest and return parsed results.

        DOCGEN:LLM-FIRST
        Purpose: Run pytest subprocess with timeout and error handling
        Usage: result = runner._execute_pytest(["tests/test_module.py"])
        Context: Core test execution logic with timeout and exception handling
        Dependencies: subprocess, time for process execution and timing
        Returns: TestResult with success status, output, duration, and failure details
        """
        cmd = self._build_pytest_command(test_paths)

        start_time = time.time()

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.test_timeout,
                cwd=str(self.project_root)
            )

            duration = time.time() - start_time
            success = result.returncode == 0

            # Parse output for detailed failure information
            failed_tests, failure_type = self.parse_test_output(result.stdout, result.stderr)

            if success:
                print(f"  [+] Tests passed ({duration:.1f}s)")
            else:
                print(f"  [-] Tests failed ({duration:.1f}s)")
                if failure_type:
                    print(f"     Failure type: {failure_type}")
                if failed_tests:
                    print(f"     Failed: {', '.join(failed_tests[:3])}")  # Show first 3

            return TestResult(
                success=success,
                stdout=result.stdout,
                stderr=result.stderr,
                duration=duration,
                failed_tests=failed_tests,
                failure_type=failure_type,
                exit_code=result.returncode
            )

        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            print(f"  ⏱️  Tests timed out after {duration:.1f}s")
            return TestResult(
                success=False,
                stdout="",
                stderr=f"Timeout after {self.test_timeout}s",
                duration=duration,
                failed_tests=[],
                failure_type='timeout',
                exit_code=-1
            )

        except Exception as e:
            duration = time.time() - start_time
            print(f"  [-] Test execution failed: {e}")
            return TestResult(
                success=False,
                stdout="",
                stderr=str(e),
                duration=duration,
                failed_tests=[],
                failure_type='execution_error',
                exit_code=-1
            )

    def _get_test_file(self, file_path: Path) -> Optional[Path]:
        """Find corresponding test file for a source file.

        DOCGEN:LLM-FIRST
        Purpose: Locate test file using common Python test naming conventions
        Usage: test_file = runner._get_test_file(Path("src/utils.py"))
        Context: Maps source files to test files for targeted test execution
        Dependencies: pathlib for file path manipulation
        Returns: Path to test file or None if not found
        """
        # Try to find project root and tests directory
        tests_dir = self.project_root / "tests"

        # Standard pattern: src/module.py → tests/test_module.py
        patterns = [
            tests_dir / f"test_{file_path.stem}.py",
            tests_dir / "unit" / f"test_{file_path.stem}.py",
            tests_dir / "integration" / f"test_{file_path.stem}.py",
            file_path.parent / f"test_{file_path.stem}.py",  # Same directory
            file_path.parent / f"{file_path.stem}_test.py"   # Alternative pattern
        ]

        for pattern in patterns:
            if pattern.exists():
                return pattern

        # Return None if no test file found
        return None
