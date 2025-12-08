"""Tests for SmartRouter class.

Tests routing logic, model selection, Ollama availability checks,
and integration with downstream components.

DOCGEN:LLM-FIRST
Purpose: Validate smart routing logic and fix handler selection
Usage: pytest tests/test_smart_router.py -v
Context: Test suite for TASKCARD-007 smart router implementation
Dependencies: pytest, unittest.mock, SmartRouter, FixResult, ViolationClassification
Returns: Test results with coverage of all routing scenarios
"""

from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from src.severity_classifier import ViolationClassification
from src.smart_router import FixResult, SmartRouter


class TestFixResult:
    """Tests for FixResult dataclass.

    DOCGEN:LLM-FIRST
    Purpose: Validate FixResult dataclass initialization and attributes
    Usage: Run with pytest to test result encapsulation
    Context: Ensures fix results are properly structured
    Dependencies: FixResult from smart_router
    Returns: Test pass/fail for dataclass behavior
    """

    def test_fix_result_initialization(self):
        """Test FixResult can be initialized with required fields.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixResult accepts all required parameters
        Usage: Tests basic dataclass instantiation
        Context: Validates dataclass structure
        Dependencies: FixResult
        Returns: Assertion on field values
        """
        result = FixResult(
            success=True,
            handler="direct",
            message="Fix applied"
        )
        assert result.success is True
        assert result.handler == "direct"
        assert result.message == "Fix applied"
        assert result.content is None
        assert result.error is None

    def test_fix_result_with_content(self):
        """Test FixResult can store fixed content.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixResult can hold fixed file content
        Usage: Tests optional content field
        Context: Validates content storage
        Dependencies: FixResult
        Returns: Assertion on content field
        """
        result = FixResult(
            success=True,
            handler="direct_black",
            message="Formatted",
            content="def foo():\n    pass\n"
        )
        assert result.content == "def foo():\n    pass\n"


class TestSmartRouter:
    """Tests for SmartRouter class.

    DOCGEN:LLM-FIRST
    Purpose: Validate smart router initialization and configuration
    Usage: Run with pytest to test router setup
    Context: Tests router component wiring
    Dependencies: SmartRouter, mocked components
    Returns: Test pass/fail for initialization
    """

    @pytest.fixture
    def config(self):
        """Provide test configuration.

        DOCGEN:LLM-FIRST
        Purpose: Create configuration dict for router tests
        Usage: Used as pytest fixture in router tests
        Context: Provides consistent config across tests
        Dependencies: None
        Returns: Configuration dictionary
        """
        return {
            'ollama': {
                'base_url': 'http://localhost:11434',
                'timeout_seconds': 120
            },
            'claude': {
                'enable_fallback': False,
                'api_key': None
            },
            'models': {
                'docstrings': {'model': 'qwen2.5-coder:7b'},
                'tests': {'model': 'deepseek-coder-v2:16b'},
                'logic': {'model': 'qwen2.5-coder:14b'}
            }
        }

    @pytest.fixture
    def mock_components(self):
        """Provide mocked dependencies.

        DOCGEN:LLM-FIRST
        Purpose: Create mock objects for router dependencies
        Usage: Used as pytest fixture for component mocking
        Context: Isolates router tests from real components
        Dependencies: unittest.mock
        Returns: Dictionary with mocked components
        """
        return {
            'classifier': MagicMock(),
            'direct_fixer': MagicMock(),
            'fix_applicator': MagicMock(),
            'test_runner': MagicMock()
        }

    @pytest.fixture
    def router(self, config, mock_components):
        """Provide SmartRouter instance.

        DOCGEN:LLM-FIRST
        Purpose: Create configured SmartRouter for tests
        Usage: Used as pytest fixture to get router instance
        Context: Provides router with mocked dependencies
        Dependencies: SmartRouter, config, mock_components
        Returns: SmartRouter instance
        """
        return SmartRouter(
            config,
            mock_components['classifier'],
            mock_components['direct_fixer'],
            mock_components['fix_applicator'],
            mock_components['test_runner']
        )

    def test_initialization(self, router, config):
        """Test router initializes with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Verify router stores config and dependencies
        Usage: Tests constructor behavior
        Context: Validates initialization
        Dependencies: router fixture
        Returns: Assertions on instance attributes
        """
        assert router.config == config
        assert router.ollama_base_url == 'http://localhost:11434'
        assert router.ollama_timeout == 120
        assert router.enable_claude_fallback is False

    def test_route_direct_sev1(self, router, mock_components):
        """Test routing SEV-1 violation to direct fixer.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-1 routes to formatting fix
        Usage: Tests direct routing for formatting
        Context: Validates severity-based routing
        Dependencies: router, ViolationClassification
        Returns: Assertion on routing decision
        """
        classification = ViolationClassification(
            severity=1,
            description="black formatting",
            handler="direct"
        )

        mock_components['direct_fixer'].fix_formatting.return_value = FixResult(
            success=True,
            handler="direct_black",
            message="Formatted"
        )

        result = router.route_fix(
            Path("src/test.py"),
            classification,
            "def foo():\n  pass\n"
        )

        assert result.success is True
        assert result.handler == "direct_black"
        mock_components['direct_fixer'].fix_formatting.assert_called_once()

    def test_route_direct_sev2(self, router, mock_components):
        """Test routing SEV-2 violation to import fixer.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-2 routes to import sorting
        Usage: Tests direct routing for imports
        Context: Validates import fix routing
        Dependencies: router, ViolationClassification
        Returns: Assertion on import fix call
        """
        classification = ViolationClassification(
            severity=2,
            description="unused import",
            handler="direct"
        )

        mock_components['direct_fixer'].fix_imports.return_value = FixResult(
            success=True,
            handler="direct_isort",
            message="Imports sorted"
        )

        result = router.route_fix(
            Path("src/test.py"),
            classification,
            "import os\nimport sys\n"
        )

        assert result.success is True
        mock_components['direct_fixer'].fix_imports.assert_called_once()

    @patch('src.smart_router.requests')
    def test_route_ollama_sev3(self, mock_requests, router, mock_components):
        """Test routing SEV-3 violation to Ollama.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-3 routes to Ollama with small model
        Usage: Tests AI routing for docstrings
        Context: Validates Ollama integration
        Dependencies: router, mocked requests
        Returns: Assertion on Ollama routing
        """
        classification = ViolationClassification(
            severity=3,
            description="missing docstring",
            handler="ollama_small"
        )

        # Mock Ollama availability
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Mock model selection
        mock_components['classifier'].get_model_for_severity.return_value = 'qwen2.5-coder:7b'

        result = router.route_fix(
            Path("src/test.py"),
            classification,
            "def foo():\n    pass\n"
        )

        # Should attempt Ollama (but placeholder returns not implemented)
        assert result.handler.startswith("ollama")
        mock_requests.get.assert_called_once()

    @patch('src.smart_router.requests')
    def test_ollama_unavailable(self, mock_requests, router):
        """Test Ollama unavailability detection.

        DOCGEN:LLM-FIRST
        Purpose: Verify router detects when Ollama is down
        Usage: Tests availability check with connection error
        Context: Validates fallback trigger
        Dependencies: router, mocked requests
        Returns: Assertion on availability check
        """
        import requests as real_requests
        mock_requests.get.side_effect = real_requests.exceptions.ConnectionError()
        mock_requests.exceptions = real_requests.exceptions

        available = router._check_ollama_available()
        assert available is False

    def test_route_manual_sev6(self, router):
        """Test routing SEV-6 violation to manual review.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-6 routes to manual queue
        Usage: Tests manual review routing
        Context: Validates architectural violation handling
        Dependencies: router, ViolationClassification
        Returns: Assertion on manual routing
        """
        classification = ViolationClassification(
            severity=6,
            description="architectural violation",
            handler="manual"
        )

        result = router.route_fix(
            Path("src/test.py"),
            classification,
            "# complex code\n"
        )

        assert result.success is False
        assert result.handler == "manual"
        assert "manual review" in result.message.lower()

    def test_model_selection_sev3(self, router, mock_components):
        """Test model selection for SEV-3 (docstrings).

        DOCGEN:LLM-FIRST
        Purpose: Verify small model selected for docstrings
        Usage: Tests model selection logic
        Context: Validates severity-to-model mapping
        Dependencies: router, classifier mock
        Returns: Assertion on model name
        """
        mock_components['classifier'].get_model_for_severity.return_value = 'qwen2.5-coder:7b'

        model = router._select_model(3)
        assert model == 'qwen2.5-coder:7b'
        mock_components['classifier'].get_model_for_severity.assert_called_once_with(3)

    def test_model_selection_sev4(self, router, mock_components):
        """Test model selection for SEV-4 (tests).

        DOCGEN:LLM-FIRST
        Purpose: Verify large model selected for tests
        Usage: Tests model selection for complex tasks
        Context: Validates powerful model for test generation
        Dependencies: router, classifier mock
        Returns: Assertion on large model selection
        """
        mock_components['classifier'].get_model_for_severity.return_value = 'deepseek-coder-v2:16b'

        model = router._select_model(4)
        assert model == 'deepseek-coder-v2:16b'

    def test_model_selection_sev5(self, router, mock_components):
        """Test model selection for SEV-5 (logic).

        DOCGEN:LLM-FIRST
        Purpose: Verify medium model selected for logic fixes
        Usage: Tests model selection for medium complexity
        Context: Validates balanced model choice
        Dependencies: router, classifier mock
        Returns: Assertion on medium model selection
        """
        mock_components['classifier'].get_model_for_severity.return_value = 'qwen2.5-coder:14b'

        model = router._select_model(5)
        assert model == 'qwen2.5-coder:14b'

    def test_unknown_handler(self, router):
        """Test handling of unknown handler type.

        DOCGEN:LLM-FIRST
        Purpose: Verify router handles invalid handler gracefully
        Usage: Tests error handling for bad configuration
        Context: Validates robustness
        Dependencies: router, ViolationClassification
        Returns: Assertion on error result
        """
        classification = ViolationClassification(
            severity=3,
            description="test",
            handler="unknown_handler"
        )

        result = router.route_fix(
            Path("src/test.py"),
            classification,
            "# code\n"
        )

        assert result.success is False
        assert result.handler == "unknown"
        assert "Unknown handler" in result.message

    def test_build_prompt_sev3(self, router):
        """Test prompt building for docstring generation.

        DOCGEN:LLM-FIRST
        Purpose: Verify prompt includes DOCGEN marker instructions
        Usage: Tests prompt construction for SEV-3
        Context: Validates LLM instruction format
        Dependencies: router, ViolationClassification
        Returns: Assertion on prompt content
        """
        classification = ViolationClassification(
            severity=3,
            description="missing docstring",
            handler="ollama_small"
        )

        prompt = router._build_prompt(
            Path("src/test.py"),
            classification,
            "def foo():\n    pass\n"
        )

        assert "SEV-3" in prompt
        assert "DOCGEN" in prompt
        assert "docstring" in prompt.lower()

    def test_build_prompt_sev4(self, router):
        """Test prompt building for test generation.

        DOCGEN:LLM-FIRST
        Purpose: Verify prompt includes test generation instructions
        Usage: Tests prompt construction for SEV-4
        Context: Validates test-specific instructions
        Dependencies: router, ViolationClassification
        Returns: Assertion on prompt content
        """
        classification = ViolationClassification(
            severity=4,
            description="missing test",
            handler="ollama_large"
        )

        prompt = router._build_prompt(
            Path("src/test.py"),
            classification,
            "def bar():\n    return 42\n"
        )

        assert "SEV-4" in prompt
        assert "test" in prompt.lower()
        assert "pytest" in prompt.lower()

    def test_build_prompt_sev5(self, router):
        """Test prompt building for logic fixes.

        DOCGEN:LLM-FIRST
        Purpose: Verify prompt includes logic fix instructions
        Usage: Tests prompt construction for SEV-5
        Context: Validates logic-specific instructions
        Dependencies: router, ViolationClassification
        Returns: Assertion on prompt content
        """
        classification = ViolationClassification(
            severity=5,
            description="logic error",
            handler="ollama_medium"
        )

        prompt = router._build_prompt(
            Path("src/test.py"),
            classification,
            "def calc():\n    return 1 + '1'\n"
        )

        assert "SEV-5" in prompt
        assert "logic" in prompt.lower()

    def test_fallback_to_claude_disabled(self, router):
        """Test Claude fallback when disabled.

        DOCGEN:LLM-FIRST
        Purpose: Verify fallback returns error when disabled
        Usage: Tests fallback configuration check
        Context: Validates configuration enforcement
        Dependencies: router, ViolationClassification
        Returns: Assertion on error result
        """
        classification = ViolationClassification(
            severity=3,
            description="test",
            handler="ollama_small"
        )

        result = router.fallback_to_claude(
            Path("src/test.py"),
            classification,
            "# code\n"
        )

        assert result.success is False
        assert "not configured" in result.message.lower()

    def test_fallback_to_claude_no_api_key(self, router):
        """Test Claude fallback without API key.

        DOCGEN:LLM-FIRST
        Purpose: Verify fallback requires API key
        Usage: Tests API key validation
        Context: Validates security requirements
        Dependencies: router
        Returns: Assertion on API key error
        """
        router.enable_claude_fallback = True
        router.claude_api_key = None

        classification = ViolationClassification(
            severity=3,
            description="test",
            handler="ollama_small"
        )

        result = router.fallback_to_claude(
            Path("src/test.py"),
            classification,
            "# code\n"
        )

        assert result.success is False
        assert "api key" in result.message.lower()

    def test_get_stats(self, router):
        """Test statistics retrieval.

        DOCGEN:LLM-FIRST
        Purpose: Verify stats method returns valid structure
        Usage: Tests monitoring data structure
        Context: Validates telemetry interface
        Dependencies: router
        Returns: Assertion on stats dictionary
        """
        stats = router.get_stats()

        assert isinstance(stats, dict)
        assert 'total_routed' in stats
        assert 'direct_fixes' in stats
        assert 'ollama_fixes' in stats
        assert 'manual_reviews' in stats

    @patch('src.smart_router.requests')
    def test_check_ollama_timeout(self, mock_requests, router):
        """Test Ollama availability check with timeout.

        DOCGEN:LLM-FIRST
        Purpose: Verify timeout handling in availability check
        Usage: Tests timeout exception handling
        Context: Validates robustness
        Dependencies: router, mocked requests
        Returns: Assertion on timeout result
        """
        import requests as real_requests
        mock_requests.get.side_effect = real_requests.exceptions.Timeout()
        mock_requests.exceptions = real_requests.exceptions

        available = router._check_ollama_available()
        assert available is False

    def test_route_whitespace_sev1(self, router, mock_components):
        """Test routing whitespace violation to direct fixer.

        DOCGEN:LLM-FIRST
        Purpose: Verify whitespace violations route correctly
        Usage: Tests whitespace fix routing
        Context: Validates specific violation handling
        Dependencies: router, ViolationClassification
        Returns: Assertion on whitespace fix call
        """
        classification = ViolationClassification(
            severity=1,
            description="trailing whitespace",
            handler="direct"
        )

        mock_components['direct_fixer'].fix_trailing_whitespace.return_value = FixResult(
            success=True,
            handler="direct_whitespace",
            message="Whitespace removed"
        )

        result = router.route_fix(
            Path("src/test.py"),
            classification,
            "def foo():  \n    pass  \n"
        )

        assert result.success is True
        mock_components['direct_fixer'].fix_trailing_whitespace.assert_called_once()
