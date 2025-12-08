"""Tests for severity classification engine.

DOCGEN:LLM-FIRST
Purpose: Validate severity classification patterns, fix tracking, and routing logic
Usage: Run with pytest tests/test_severity_classifier.py
Context: Ensures correct violation classification and infinite loop prevention
Dependencies: pytest, pathlib, datetime, severity_classifier module
Returns: Test results confirming classification and tracking behavior
"""

import pytest
from pathlib import Path
from datetime import datetime, timedelta
from src.severity_classifier import SeverityClassifier, ViolationClassification


class TestViolationClassification:
    """Test ViolationClassification dataclass.

    DOCGEN:LLM-FIRST
    Purpose: Verify ViolationClassification dataclass structure and defaults
    Usage: Run with pytest to validate dataclass behavior
    Context: Ensures classification result structure is correct
    Dependencies: pytest, ViolationClassification
    Returns: Test results for dataclass initialization
    """

    def test_basic_initialization(self):
        """Test basic ViolationClassification creation.

        DOCGEN:LLM-FIRST
        Purpose: Verify dataclass can be created with required fields
        Usage: Called by pytest during test suite execution
        Context: Basic smoke test for dataclass structure
        Dependencies: ViolationClassification
        Returns: None (assertion-based test)
        """
        vc = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )
        assert vc.severity == 3
        assert vc.description == "Missing docstring"
        assert vc.handler == "ollama_small"
        assert vc.fix_attempts == 0
        assert vc.last_attempt is None

    def test_with_tracking_info(self):
        """Test ViolationClassification with tracking information.

        DOCGEN:LLM-FIRST
        Purpose: Verify dataclass accepts optional tracking fields
        Usage: Called by pytest to test tracking field initialization
        Context: Ensures fix tracking metadata can be stored
        Dependencies: ViolationClassification, datetime
        Returns: None (assertion-based test)
        """
        now = datetime.now()
        vc = ViolationClassification(
            severity=5,
            description="Logic error detected",
            handler="ollama_medium",
            fix_attempts=2,
            last_attempt=now
        )
        assert vc.fix_attempts == 2
        assert vc.last_attempt == now


class TestSeverityPatterns:
    """Test pattern matching for all severity levels.

    DOCGEN:LLM-FIRST
    Purpose: Validate regex patterns correctly classify violations into SEV-1 through SEV-6
    Usage: Run with pytest to ensure pattern matching works correctly
    Context: Critical tests for routing logic that determines fix strategy
    Dependencies: pytest, SeverityClassifier, Path
    Returns: Test results for all severity level patterns
    """

    @pytest.fixture
    def classifier(self):
        """Create classifier fixture.

        DOCGEN:LLM-FIRST
        Purpose: Provide configured SeverityClassifier instance for tests
        Usage: Injected by pytest into test methods as argument
        Context: Reusable test fixture with default configuration
        Dependencies: SeverityClassifier
        Returns: SeverityClassifier instance with test config
        """
        config = {
            'max_fix_attempts': 3,
            'fix_cooldown_minutes': 30,
            'models': {
                'docstrings': {'model': 'qwen2.5-coder:7b'},
                'tests': {'model': 'deepseek-coder-v2:16b'},
                'logic': {'model': 'qwen2.5-coder:14b'}
            }
        }
        return SeverityClassifier(config)

    def test_sev1_formatting(self, classifier):
        """Test SEV-1 formatting violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify formatting issues are classified as SEV-1 with direct handler
        Usage: Called by pytest to test SEV-1 pattern matching
        Context: Ensures black, whitespace issues route to direct fix
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        test_cases = [
            "File needs auto-format with black",
            "Trailing whitespace detected on line 42",
            "Line too long (120 > 88 characters)",
            "Missing final newline",
            "Indentation error on line 15"
        ]

        for violation in test_cases:
            result = classifier.classify(Path("test.py"), violation)
            assert result.severity == 1, f"Failed for: {violation}"
            assert result.handler == "direct"

    def test_sev2_imports(self, classifier):
        """Test SEV-2 import violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify import issues are classified as SEV-2 with direct handler
        Usage: Called by pytest to test SEV-2 pattern matching
        Context: Ensures import problems route to direct fix
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        test_cases = [
            "Unused import 'os' at line 5",
            "Import not at top of file",
            "Import 'missing_module' not found",
            "Circular import detected",
            "Imports need isort formatting"
        ]

        for violation in test_cases:
            result = classifier.classify(Path("test.py"), violation)
            assert result.severity == 2, f"Failed for: {violation}"
            assert result.handler == "direct"

    def test_sev3_documentation(self, classifier):
        """Test SEV-3 documentation violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify documentation issues are classified as SEV-3 with ollama_small
        Usage: Called by pytest to test SEV-3 pattern matching
        Context: Ensures docstring problems route to fast Ollama model
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        test_cases = [
            "Missing docstring for function 'calculate'",
            "Incomplete docstring - missing return description",
            "DOCGEN:LLM-FIRST marker required",
            "Documentation is incomplete for class",
            "Docstring too short (5 < 10 chars)",
            "Missing DOCGEN markers"
        ]

        for violation in test_cases:
            result = classifier.classify(Path("test.py"), violation)
            assert result.severity == 3, f"Failed for: {violation}"
            assert result.handler == "ollama_small"

    def test_sev4_tests(self, classifier):
        """Test SEV-4 test violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify test issues are classified as SEV-4 with ollama_large
        Usage: Called by pytest to test SEV-4 pattern matching
        Context: Ensures test problems route to powerful Ollama model
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        test_cases = [
            "Missing test for function 'process_data'",
            "Test coverage below threshold (60% < 80%)",
            "No test found for class methods",
            "Untested code path detected",
            "Pytest failure in test_process.py"
        ]

        for violation in test_cases:
            result = classifier.classify(Path("test.py"), violation)
            assert result.severity == 4, f"Failed for: {violation}"
            assert result.handler == "ollama_large"

    def test_sev5_logic(self, classifier):
        """Test SEV-5 logic violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify logic issues are classified as SEV-5 with ollama_medium
        Usage: Called by pytest to test SEV-5 pattern matching
        Context: Ensures logic errors route to medium Ollama model
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        test_cases = [
            "Logic error in calculation function",
            "Bug detected in state management",
            "Incorrect implementation of algorithm",
            "Validation failed for input parameters",
            "Type error: expected str, got int",
            "Runtime error in production code"
        ]

        for violation in test_cases:
            result = classifier.classify(Path("test.py"), violation)
            assert result.severity == 5, f"Failed for: {violation}"
            assert result.handler == "ollama_medium"

    def test_sev6_architecture(self, classifier):
        """Test SEV-6 architecture violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify architecture issues are classified as SEV-6 with manual handler
        Usage: Called by pytest to test SEV-6 pattern matching
        Context: Ensures major issues route to manual review
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        test_cases = [
            "Architectural violation: tight coupling detected",
            "Design pattern violation in factory implementation",
            "Major refactor required for scalability",
            "Breaking change in public API",
            "Security vulnerability in authentication"
        ]

        for violation in test_cases:
            result = classifier.classify(Path("test.py"), violation)
            assert result.severity == 6, f"Failed for: {violation}"
            assert result.handler == "manual"

    def test_default_classification(self, classifier):
        """Test default classification for unknown violations.

        DOCGEN:LLM-FIRST
        Purpose: Verify unknown violations default to SEV-3 documentation category
        Usage: Called by pytest to test fallback behavior
        Context: Ensures unknown issues get safe default routing
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        result = classifier.classify(
            Path("test.py"),
            "Some random unknown violation type"
        )
        assert result.severity == 3
        assert result.handler == "ollama_small"


class TestFixTracking:
    """Test fix tracking mechanism.

    DOCGEN:LLM-FIRST
    Purpose: Validate infinite loop prevention through fix attempt tracking
    Usage: Run with pytest to ensure tracking mechanism works correctly
    Context: Critical tests for safety mechanism that prevents resource exhaustion
    Dependencies: pytest, SeverityClassifier, datetime
    Returns: Test results for tracking logic
    """

    @pytest.fixture
    def classifier(self):
        """Create classifier fixture with test config.

        DOCGEN:LLM-FIRST
        Purpose: Provide configured SeverityClassifier for tracking tests
        Usage: Injected by pytest into test methods
        Context: Reusable fixture with custom tracking parameters
        Dependencies: SeverityClassifier
        Returns: SeverityClassifier instance with test config
        """
        config = {
            'max_fix_attempts': 3,
            'fix_cooldown_minutes': 30,
            'models': {
                'docstrings': {'model': 'qwen2.5-coder:7b'},
                'tests': {'model': 'deepseek-coder-v2:16b'},
                'logic': {'model': 'qwen2.5-coder:14b'}
            }
        }
        return SeverityClassifier(config)

    def test_first_attempt_allowed(self, classifier):
        """Test that first fix attempt is always allowed.

        DOCGEN:LLM-FIRST
        Purpose: Verify new violations can be fixed without restrictions
        Usage: Called by pytest to test initial tracking state
        Context: Ensures fresh violations aren't blocked
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        file_path = Path("test.py")
        classification = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )

        should_fix, reason = classifier.should_attempt_fix(file_path, classification)
        assert should_fix is True
        assert reason == "OK"

    def test_max_attempts_enforced(self, classifier):
        """Test that max attempts limit is enforced.

        DOCGEN:LLM-FIRST
        Purpose: Verify tracking prevents more than max_fix_attempts fixes
        Usage: Called by pytest to test attempt limit enforcement
        Context: Core loop prevention test
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        # Disable cooldown for this test
        classifier.fix_cooldown_minutes = 0

        file_path = Path("test.py")
        classification = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )

        # Attempt 1, 2, 3 should succeed
        for i in range(3):
            should_fix, reason = classifier.should_attempt_fix(file_path, classification)
            assert should_fix is True, f"Attempt {i+1} should succeed"

        # Attempt 4 should fail
        should_fix, reason = classifier.should_attempt_fix(file_path, classification)
        assert should_fix is False
        assert "Max attempts reached" in reason

    def test_cooldown_period(self, classifier):
        """Test cooldown period enforcement.

        DOCGEN:LLM-FIRST
        Purpose: Verify fixes are blocked during cooldown period
        Usage: Called by pytest to test cooldown timing logic
        Context: Prevents rapid-fire fix attempts
        Dependencies: SeverityClassifier fixture, datetime manipulation
        Returns: None (assertion-based test)
        """
        file_path = Path("test.py")
        classification = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )

        # First attempt
        should_fix, reason = classifier.should_attempt_fix(file_path, classification)
        assert should_fix is True

        # Immediate second attempt should be blocked
        should_fix, reason = classifier.should_attempt_fix(file_path, classification)
        assert should_fix is False
        assert "Cooldown active" in reason

    def test_reset_tracker(self, classifier):
        """Test reset_tracker clears fix history.

        DOCGEN:LLM-FIRST
        Purpose: Verify successful fixes reset tracking state
        Usage: Called by pytest to test cleanup after success
        Context: Ensures false positives don't accumulate
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        file_path = Path("test.py")
        classification = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )

        # Make some attempts
        classifier.should_attempt_fix(file_path, classification)
        classifier.should_attempt_fix(file_path, classification)

        # Reset tracker
        classifier.reset_tracker(file_path)

        # Should be able to fix again (cooldown bypassed by reset)
        assert len(classifier.fix_tracker) == 0

    def test_different_files_tracked_separately(self, classifier):
        """Test that different files are tracked independently.

        DOCGEN:LLM-FIRST
        Purpose: Verify tracking is per-file, not global
        Usage: Called by pytest to test isolation of tracking
        Context: Ensures one file's history doesn't affect another
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        file1 = Path("test1.py")
        file2 = Path("test2.py")
        classification = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )

        # Max out attempts on file1
        for _ in range(3):
            classifier.should_attempt_fix(file1, classification)

        # File1 should be blocked
        should_fix, _ = classifier.should_attempt_fix(file1, classification)
        assert should_fix is False

        # File2 should still work
        should_fix, reason = classifier.should_attempt_fix(file2, classification)
        assert should_fix is True

    def test_different_violations_tracked_separately(self, classifier):
        """Test that different violations are tracked independently.

        DOCGEN:LLM-FIRST
        Purpose: Verify tracking is per-violation, not per-file only
        Usage: Called by pytest to test violation-level isolation
        Context: Ensures one violation type doesn't block others
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        file_path = Path("test.py")
        classification1 = ViolationClassification(
            severity=3,
            description="Missing docstring",
            handler="ollama_small"
        )
        classification2 = ViolationClassification(
            severity=3,
            description="Incomplete documentation",
            handler="ollama_small"
        )

        # Max out attempts on first violation
        for _ in range(3):
            classifier.should_attempt_fix(file_path, classification1)

        # First violation should be blocked
        should_fix, _ = classifier.should_attempt_fix(file_path, classification1)
        assert should_fix is False

        # Second violation should still work
        should_fix, reason = classifier.should_attempt_fix(file_path, classification2)
        assert should_fix is True


class TestModelSelection:
    """Test model selection for severity levels.

    DOCGEN:LLM-FIRST
    Purpose: Validate correct Ollama model selection based on severity
    Usage: Run with pytest to ensure routing to correct models
    Context: Ensures appropriate model size for fix complexity
    Dependencies: pytest, SeverityClassifier
    Returns: Test results for model selection logic
    """

    @pytest.fixture
    def classifier(self):
        """Create classifier fixture with custom models.

        DOCGEN:LLM-FIRST
        Purpose: Provide configured SeverityClassifier with test models
        Usage: Injected by pytest into test methods
        Context: Tests model selection with custom config
        Dependencies: SeverityClassifier
        Returns: SeverityClassifier instance with custom models
        """
        config = {
            'max_fix_attempts': 3,
            'fix_cooldown_minutes': 30,
            'models': {
                'docstrings': {'model': 'test-small:7b'},
                'tests': {'model': 'test-large:16b'},
                'logic': {'model': 'test-medium:14b'}
            }
        }
        return SeverityClassifier(config)

    def test_sev3_model(self, classifier):
        """Test SEV-3 selects documentation model.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-3 routes to docstrings model from config
        Usage: Called by pytest to test model mapping
        Context: Ensures documentation fixes use fast model
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        model = classifier.get_model_for_severity(3)
        assert model == 'test-small:7b'

    def test_sev4_model(self, classifier):
        """Test SEV-4 selects test model.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-4 routes to tests model from config
        Usage: Called by pytest to test model mapping
        Context: Ensures test fixes use powerful model
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        model = classifier.get_model_for_severity(4)
        assert model == 'test-large:16b'

    def test_sev5_model(self, classifier):
        """Test SEV-5 selects logic model.

        DOCGEN:LLM-FIRST
        Purpose: Verify SEV-5 routes to logic model from config
        Usage: Called by pytest to test model mapping
        Context: Ensures logic fixes use medium model
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        model = classifier.get_model_for_severity(5)
        assert model == 'test-medium:14b'

    def test_default_model(self, classifier):
        """Test default model for other severities.

        DOCGEN:LLM-FIRST
        Purpose: Verify non-Ollama severities get default fallback model
        Usage: Called by pytest to test fallback behavior
        Context: Ensures safe default for edge cases
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        for severity in [1, 2, 6]:
            model = classifier.get_model_for_severity(severity)
            # Should use default hardcoded fallback since no matching config
            assert model == 'qwen2.5-coder:7b'


class TestTrackingStats:
    """Test tracking statistics functionality.

    DOCGEN:LLM-FIRST
    Purpose: Validate statistics collection for monitoring and debugging
    Usage: Run with pytest to ensure stats are accurate
    Context: Tests diagnostic capabilities of tracking system
    Dependencies: pytest, SeverityClassifier
    Returns: Test results for statistics collection
    """

    @pytest.fixture
    def classifier(self):
        """Create classifier fixture.

        DOCGEN:LLM-FIRST
        Purpose: Provide configured SeverityClassifier for stats tests
        Usage: Injected by pytest into test methods
        Context: Standard test fixture
        Dependencies: SeverityClassifier
        Returns: SeverityClassifier instance
        """
        config = {
            'max_fix_attempts': 3,
            'fix_cooldown_minutes': 30,
            'models': {}
        }
        return SeverityClassifier(config)

    def test_empty_stats(self, classifier):
        """Test stats for empty tracker.

        DOCGEN:LLM-FIRST
        Purpose: Verify stats report correctly when no violations tracked
        Usage: Called by pytest to test initial state
        Context: Baseline test for stats collection
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        stats = classifier.get_tracking_stats()
        assert stats['total_tracked'] == 0
        assert stats['max_attempts_reached'] == 0

    def test_stats_with_tracking(self, classifier):
        """Test stats with active tracking.

        DOCGEN:LLM-FIRST
        Purpose: Verify stats accurately reflect tracked violations
        Usage: Called by pytest to test stats calculation
        Context: Ensures monitoring data is correct
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        file_path = Path("test.py")

        # Add some tracked violations
        for sev in [3, 4, 5]:
            classification = ViolationClassification(
                severity=sev,
                description=f"Violation {sev}",
                handler="ollama_small"
            )
            classifier.should_attempt_fix(file_path, classification)

        stats = classifier.get_tracking_stats()
        assert stats['total_tracked'] == 3
        assert 3 in stats['by_severity']
        assert 4 in stats['by_severity']
        assert 5 in stats['by_severity']

    def test_stats_max_attempts(self, classifier):
        """Test stats for max attempts reached.

        DOCGEN:LLM-FIRST
        Purpose: Verify stats count violations that hit max attempts
        Usage: Called by pytest to test limit tracking
        Context: Monitors violations that need manual intervention
        Dependencies: SeverityClassifier fixture
        Returns: None (assertion-based test)
        """
        # Disable cooldown for this test
        classifier.fix_cooldown_minutes = 0

        file_path = Path("test.py")
        classification = ViolationClassification(
            severity=3,
            description="Violation",
            handler="ollama_small"
        )

        # Max out attempts
        for _ in range(3):
            classifier.should_attempt_fix(file_path, classification)

        stats = classifier.get_tracking_stats()
        assert stats['max_attempts_reached'] == 1
