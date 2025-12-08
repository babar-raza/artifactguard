"""Tests for DirectFixer class.

Tests Black formatting, isort imports, trailing whitespace removal,
and Ruff auto-fixes for direct fix implementation.

DOCGEN:LLM-FIRST
Purpose: Validate direct fix methods for formatting and imports
Usage: pytest tests/test_direct_fixes.py -v
Context: Test suite for TASKCARD-007 direct fixer implementation
Dependencies: pytest, unittest.mock, DirectFixer, FixResult
Returns: Test results with coverage of all direct fix methods
"""

from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from src.direct_fixes import DirectFixer
from src.smart_router import FixResult


class TestDirectFixer:
    """Tests for DirectFixer class.

    DOCGEN:LLM-FIRST
    Purpose: Validate direct fixer initialization and tool configuration
    Usage: Run with pytest to test fixer setup
    Context: Tests fixer component configuration
    Dependencies: DirectFixer, pytest
    Returns: Test pass/fail for initialization
    """

    @pytest.fixture
    def config(self):
        """Provide test configuration.

        DOCGEN:LLM-FIRST
        Purpose: Create configuration dict for fixer tests
        Usage: Used as pytest fixture in fixer tests
        Context: Provides consistent config across tests
        Dependencies: None
        Returns: Configuration dictionary
        """
        return {
            'black_command': 'black',
            'isort_command': 'isort',
            'ruff_command': 'ruff',
            'black_line_length': 88
        }

    @pytest.fixture
    def fixer(self, config):
        """Provide DirectFixer instance.

        DOCGEN:LLM-FIRST
        Purpose: Create configured DirectFixer for tests
        Usage: Used as pytest fixture to get fixer instance
        Context: Provides fixer with test configuration
        Dependencies: DirectFixer, config
        Returns: DirectFixer instance
        """
        return DirectFixer(config)

    def test_initialization(self, fixer, config):
        """Test fixer initializes with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Verify fixer stores config and tool commands
        Usage: Tests constructor behavior
        Context: Validates initialization
        Dependencies: fixer fixture
        Returns: Assertions on instance attributes
        """
        assert fixer.config == config
        assert fixer.black_command == 'black'
        assert fixer.isort_command == 'isort'
        assert fixer.ruff_command == 'ruff'
        assert fixer.black_line_length == 88

    def test_apply_direct_fix_formatting(self, fixer):
        """Test apply_direct_fix routes to formatting.

        DOCGEN:LLM-FIRST
        Purpose: Verify main method routes formatting correctly
        Usage: Tests routing logic in apply_direct_fix
        Context: Validates method dispatch
        Dependencies: fixer, mocked fix_formatting
        Returns: Assertion on routing
        """
        with patch.object(fixer, 'fix_formatting') as mock_format:
            mock_format.return_value = FixResult(
                success=True,
                handler="direct_black",
                message="Formatted"
            )

            result = fixer.apply_direct_fix(
                Path("test.py"),
                "formatting",
                "def foo():\n  pass\n"
            )

            assert result.success is True
            mock_format.assert_called_once()

    def test_apply_direct_fix_imports(self, fixer):
        """Test apply_direct_fix routes to imports.

        DOCGEN:LLM-FIRST
        Purpose: Verify main method routes imports correctly
        Usage: Tests routing logic for import fixes
        Context: Validates import dispatch
        Dependencies: fixer, mocked fix_imports
        Returns: Assertion on import routing
        """
        with patch.object(fixer, 'fix_imports') as mock_imports:
            mock_imports.return_value = FixResult(
                success=True,
                handler="direct_isort",
                message="Sorted"
            )

            result = fixer.apply_direct_fix(
                Path("test.py"),
                "imports",
                "import sys\nimport os\n"
            )

            assert result.success is True
            mock_imports.assert_called_once()

    def test_apply_direct_fix_unknown(self, fixer):
        """Test apply_direct_fix handles unknown type.

        DOCGEN:LLM-FIRST
        Purpose: Verify unknown violation types return error
        Usage: Tests error handling for invalid types
        Context: Validates robustness
        Dependencies: fixer
        Returns: Assertion on error result
        """
        result = fixer.apply_direct_fix(
            Path("test.py"),
            "unknown_type",
            "# code\n"
        )

        assert result.success is False
        assert "Unknown violation type" in result.message

    @patch('subprocess.run')
    def test_fix_formatting_success(self, mock_run, fixer):
        """Test Black formatting succeeds.

        DOCGEN:LLM-FIRST
        Purpose: Verify Black formatter execution and result
        Usage: Tests successful Black formatting
        Context: Validates Black integration
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on formatted result
        """
        # Mock successful Black execution
        mock_run.return_value = Mock(returncode=0)

        # Mock file operations
        formatted_content = "def foo():\n    pass\n"
        with patch('pathlib.Path.read_text', return_value=formatted_content):
            with patch('pathlib.Path.exists', return_value=True):
                with patch('pathlib.Path.unlink'):
                    result = fixer.fix_formatting(
                        Path("test.py"),
                        "def foo():\n  pass\n"
                    )

        assert result.success is True
        assert result.handler == "direct_black"
        assert result.content == formatted_content

    @patch('subprocess.run')
    def test_fix_formatting_no_changes(self, mock_run, fixer):
        """Test Black formatting when no changes needed.

        DOCGEN:LLM-FIRST
        Purpose: Verify behavior when content already formatted
        Usage: Tests no-op formatting case
        Context: Validates efficiency
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on unchanged result
        """
        original_content = "def foo():\n    pass\n"
        mock_run.return_value = Mock(returncode=0)

        with patch('pathlib.Path.read_text', return_value=original_content):
            with patch('pathlib.Path.exists', return_value=True):
                with patch('pathlib.Path.unlink'):
                    result = fixer.fix_formatting(
                        Path("test.py"),
                        original_content
                    )

        assert result.success is True
        assert "No formatting changes" in result.message

    @patch('subprocess.run')
    def test_fix_formatting_black_not_found(self, mock_run, fixer):
        """Test Black formatting when Black not installed.

        DOCGEN:LLM-FIRST
        Purpose: Verify error handling when Black missing
        Usage: Tests FileNotFoundError handling
        Context: Validates tool availability check
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on error result
        """
        mock_run.side_effect = FileNotFoundError()

        result = fixer.fix_formatting(
            Path("test.py"),
            "def foo():\n  pass\n"
        )

        assert result.success is False
        assert "Black not found" in result.message

    @patch('subprocess.run')
    def test_fix_imports_success(self, mock_run, fixer):
        """Test isort import sorting succeeds.

        DOCGEN:LLM-FIRST
        Purpose: Verify isort execution and result
        Usage: Tests successful import sorting
        Context: Validates isort integration
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on sorted result
        """
        sorted_content = "import os\nimport sys\n"
        mock_run.return_value = Mock(
            returncode=0,
            stdout=sorted_content,
            stderr=""
        )

        result = fixer.fix_imports(
            Path("test.py"),
            "import sys\nimport os\n"
        )

        assert result.success is True
        assert result.handler == "direct_isort"
        assert result.content == sorted_content

    @patch('subprocess.run')
    def test_fix_imports_no_changes(self, mock_run, fixer):
        """Test isort when imports already sorted.

        DOCGEN:LLM-FIRST
        Purpose: Verify behavior when imports already correct
        Usage: Tests no-op import case
        Context: Validates efficiency
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on unchanged result
        """
        original_content = "import os\nimport sys\n"
        mock_run.return_value = Mock(
            returncode=0,
            stdout=original_content,
            stderr=""
        )

        result = fixer.fix_imports(
            Path("test.py"),
            original_content
        )

        assert result.success is True
        assert "No import changes" in result.message

    @patch('subprocess.run')
    def test_fix_imports_isort_not_found(self, mock_run, fixer):
        """Test isort when not installed.

        DOCGEN:LLM-FIRST
        Purpose: Verify error handling when isort missing
        Usage: Tests FileNotFoundError for isort
        Context: Validates tool availability
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on error result
        """
        mock_run.side_effect = FileNotFoundError()

        result = fixer.fix_imports(
            Path("test.py"),
            "import sys\n"
        )

        assert result.success is False
        assert "isort not found" in result.message

    @patch('subprocess.run')
    def test_fix_imports_error(self, mock_run, fixer):
        """Test isort handles errors.

        DOCGEN:LLM-FIRST
        Purpose: Verify error handling for isort failures
        Usage: Tests non-zero return code
        Context: Validates error handling
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on error result
        """
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="isort error"
        )

        result = fixer.fix_imports(
            Path("test.py"),
            "import sys\n"
        )

        assert result.success is False
        assert "isort failed" in result.message

    def test_fix_trailing_whitespace_success(self, fixer):
        """Test trailing whitespace removal.

        DOCGEN:LLM-FIRST
        Purpose: Verify whitespace stripping from line ends
        Usage: Tests regex-based whitespace removal
        Context: Validates simple fix logic
        Dependencies: fixer
        Returns: Assertion on cleaned result
        """
        original = "def foo():  \n    pass  \n"
        result = fixer.fix_trailing_whitespace(Path("test.py"), original)

        assert result.success is True
        assert result.handler == "direct_whitespace"
        assert result.content == "def foo():\n    pass\n"

    def test_fix_trailing_whitespace_no_changes(self, fixer):
        """Test whitespace removal when none present.

        DOCGEN:LLM-FIRST
        Purpose: Verify behavior when no whitespace to remove
        Usage: Tests no-op whitespace case
        Context: Validates efficiency
        Dependencies: fixer
        Returns: Assertion on unchanged result
        """
        original = "def foo():\n    pass\n"
        result = fixer.fix_trailing_whitespace(Path("test.py"), original)

        assert result.success is True
        assert "No trailing whitespace" in result.message

    def test_fix_trailing_whitespace_preserves_newlines(self, fixer):
        """Test whitespace removal preserves line endings.

        DOCGEN:LLM-FIRST
        Purpose: Verify newlines are maintained after whitespace removal
        Usage: Tests newline preservation
        Context: Validates content integrity
        Dependencies: fixer
        Returns: Assertion on newline preservation
        """
        original = "line1  \nline2  \nline3\n"
        result = fixer.fix_trailing_whitespace(Path("test.py"), original)

        assert result.success is True
        assert result.content == "line1\nline2\nline3\n"
        assert result.content.endswith('\n')

    @patch('subprocess.run')
    def test_fix_line_length_success(self, mock_run, fixer):
        """Test Ruff auto-fixes succeed.

        DOCGEN:LLM-FIRST
        Purpose: Verify Ruff execution and result
        Usage: Tests successful Ruff fixes
        Context: Validates Ruff integration
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on fixed result
        """
        fixed_content = "def foo():\n    x = 1\n    y = 2\n"
        mock_run.return_value = Mock(returncode=0)

        with patch('pathlib.Path.read_text', return_value=fixed_content):
            with patch('pathlib.Path.exists', return_value=True):
                with patch('pathlib.Path.unlink'):
                    result = fixer.fix_line_length(
                        Path("test.py"),
                        "def foo():\n    x = 1; y = 2\n"
                    )

        assert result.success is True
        assert result.handler == "direct_ruff"

    @patch('subprocess.run')
    def test_fix_line_length_ruff_not_found(self, mock_run, fixer):
        """Test Ruff when not installed.

        DOCGEN:LLM-FIRST
        Purpose: Verify error handling when Ruff missing
        Usage: Tests FileNotFoundError for Ruff
        Context: Validates tool availability
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on error result
        """
        mock_run.side_effect = FileNotFoundError()

        result = fixer.fix_line_length(
            Path("test.py"),
            "def foo():\n    pass\n"
        )

        assert result.success is False
        assert "Ruff not found" in result.message

    @patch('subprocess.run')
    def test_check_tool_available_black(self, mock_run, fixer):
        """Test tool availability check for Black.

        DOCGEN:LLM-FIRST
        Purpose: Verify Black availability detection
        Usage: Tests version check command
        Context: Validates health check
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on availability
        """
        mock_run.return_value = Mock(returncode=0)

        available = fixer.check_tool_available('black')
        assert available is True
        mock_run.assert_called_once()

    @patch('subprocess.run')
    def test_check_tool_available_not_found(self, mock_run, fixer):
        """Test tool availability when tool missing.

        DOCGEN:LLM-FIRST
        Purpose: Verify detection of missing tools
        Usage: Tests FileNotFoundError in availability
        Context: Validates error handling
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on unavailability
        """
        mock_run.side_effect = FileNotFoundError()

        available = fixer.check_tool_available('black')
        assert available is False

    def test_check_tool_available_unknown(self, fixer):
        """Test tool availability for unknown tool.

        DOCGEN:LLM-FIRST
        Purpose: Verify unknown tool returns False
        Usage: Tests invalid tool name
        Context: Validates input validation
        Dependencies: fixer
        Returns: Assertion on False result
        """
        available = fixer.check_tool_available('unknown_tool')
        assert available is False

    @patch.object(DirectFixer, 'check_tool_available')
    def test_get_available_tools(self, mock_check, fixer):
        """Test getting list of available tools.

        DOCGEN:LLM-FIRST
        Purpose: Verify available tools reporting
        Usage: Tests health check aggregation
        Context: Validates monitoring interface
        Dependencies: fixer, mocked check_tool_available
        Returns: Assertion on tool list
        """
        # Mock black and isort available, ruff not
        mock_check.side_effect = lambda tool: tool in ['black', 'isort']

        tools = fixer.get_available_tools()

        assert 'black' in tools
        assert 'isort' in tools
        assert 'ruff' not in tools

    @patch('subprocess.run')
    def test_fix_formatting_timeout(self, mock_run, fixer):
        """Test Black formatting timeout handling.

        DOCGEN:LLM-FIRST
        Purpose: Verify timeout exception handling for Black
        Usage: Tests TimeoutExpired handling
        Context: Validates robustness
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on timeout error
        """
        import subprocess
        mock_run.side_effect = subprocess.TimeoutExpired('black', 30)

        result = fixer.fix_formatting(
            Path("test.py"),
            "def foo():\n  pass\n"
        )

        assert result.success is False
        assert "timed out" in result.message.lower()

    @patch('subprocess.run')
    def test_fix_imports_timeout(self, mock_run, fixer):
        """Test isort timeout handling.

        DOCGEN:LLM-FIRST
        Purpose: Verify timeout exception handling for isort
        Usage: Tests TimeoutExpired for imports
        Context: Validates robustness
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on timeout error
        """
        import subprocess
        mock_run.side_effect = subprocess.TimeoutExpired('isort', 30)

        result = fixer.fix_imports(
            Path("test.py"),
            "import sys\n"
        )

        assert result.success is False
        assert "timed out" in result.message.lower()

    @patch('subprocess.run')
    def test_fix_line_length_timeout(self, mock_run, fixer):
        """Test Ruff timeout handling.

        DOCGEN:LLM-FIRST
        Purpose: Verify timeout exception handling for Ruff
        Usage: Tests TimeoutExpired for Ruff
        Context: Validates robustness
        Dependencies: fixer, mocked subprocess
        Returns: Assertion on timeout error
        """
        import subprocess
        mock_run.side_effect = subprocess.TimeoutExpired('ruff', 30)

        result = fixer.fix_line_length(
            Path("test.py"),
            "def foo():\n    pass\n"
        )

        assert result.success is False
        assert "timed out" in result.message.lower()
