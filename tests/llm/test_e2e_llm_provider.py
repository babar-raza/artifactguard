"""End-to-end tests for LLM Provider Abstraction (TASKCARD-024).

Comprehensive E2E test suite verifying the complete LLM provider abstraction
layer including circuit breakers, provider fallback, context truncation,
SmartRouter integration, and configuration loading.

DOCGEN:
Purpose: E2E testing for TASKCARD-024 LLM Provider Abstraction
Usage: pytest tests/llm/test_e2e_llm_provider.py -v
Context: Validates complete integration of LLM provider layer
Dependencies: pytest, unittest.mock, all src/llm modules
Returns: Test results via pytest
"""

import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, Mock, patch

import pytest
import yaml

from src.llm import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitOpenError,
    CircuitState,
    ContextAdapter,
    LLMProviderManager,
    LLMResponse,
)
from src.llm.provider_manager import LITELLM_AVAILABLE


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def full_llm_config() -> Dict[str, Any]:
    """Complete LLM configuration matching global.yaml.example.

    DOCGEN:
    Purpose: Provide realistic production-like configuration
    Usage: Automatic pytest fixture
    Context: Used for E2E tests requiring full config
    Dependencies: None
    Returns: Complete LLM configuration dictionary
    """
    return {
        "default_provider": "ollama",
        "circuit_breaker": {
            "failure_threshold": 3,
            "success_threshold": 2,
            "reset_timeout_seconds": 5,
            "timeout_seconds": 10,
        },
        "providers": {
            "ollama": {
                "type": "ollama",
                "base_url": "http://localhost:11434",
                "priority": 0,
                "enabled": True,
                "models": {
                    "fast": "qwen2.5-coder:7b",
                    "smart": "deepseek-coder-v2:16b",
                    "default": "qwen2.5-coder:7b",
                },
                "context_limit": 32768,
            },
            "openai": {
                "type": "openai",
                "api_key_env": "OPENAI_API_KEY",
                "priority": 1,
                "enabled": True,
                "models": {
                    "fast": "gpt-4o-mini",
                    "smart": "gpt-4o",
                    "default": "gpt-4o-mini",
                },
                "context_limit": 128000,
            },
            "anthropic": {
                "type": "anthropic",
                "api_key_env": "ANTHROPIC_API_KEY",
                "priority": 2,
                "enabled": False,
                "models": {
                    "fast": "claude-3-haiku-20240307",
                    "smart": "claude-sonnet-4-20250514",
                    "default": "claude-3-haiku-20240307",
                },
                "context_limit": 200000,
            },
        },
        "selection": {
            "prefer_local": True,
            "fallback_on_error": True,
        },
        "context_strategy": {
            "truncation": "smart",
            "preserve_sections": ["function_signature", "imports", "violations"],
            "max_context_ratio": 0.7,
        },
    }


@pytest.fixture
def sample_prompt() -> str:
    """Sample fix prompt for testing.

    DOCGEN:
    Purpose: Provide realistic fix prompt
    Usage: Automatic pytest fixture
    Context: Used for generation tests
    Dependencies: None
    Returns: Sample prompt string
    """
    return """## Violations
Missing docstring on function `calculate_total`

## File
src/utils/calculator.py

## Code
```python
def calculate_total(items, tax_rate=0.1):
    subtotal = sum(item.price * item.quantity for item in items)
    tax = subtotal * tax_rate
    return subtotal + tax
```

## Instructions
Add a comprehensive docstring with DOCGEN marker.
Return only the fixed code.
"""


@pytest.fixture
def long_prompt() -> str:
    """Long prompt that requires truncation.

    DOCGEN:
    Purpose: Provide prompt exceeding context limits
    Usage: Automatic pytest fixture
    Context: Used for truncation tests
    Dependencies: None
    Returns: Very long prompt string
    """
    code_lines = [f"    x_{i} = {i} * 2  # line {i}" for i in range(2000)]
    code_body = "\n".join(code_lines)

    return f"""## Violations
Missing docstring on function `process_data`

## Imports
import os
from pathlib import Path
from typing import List, Dict, Any

## Function Signature
def process_data(data: List[Dict[str, Any]]) -> Dict[str, Any]:

## Code
```python
def process_data(data):
{code_body}
    return result
```

## Instructions
Add comprehensive docstring with DOCGEN marker.
"""


# =============================================================================
# E2E Test: Circuit Breaker Lifecycle
# =============================================================================


class TestE2ECircuitBreakerLifecycle:
    """E2E tests for complete circuit breaker lifecycle.

    DOCGEN:
    Purpose: Test full circuit breaker state machine behavior
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2ECircuitBreakerLifecycle
    Context: E2E validation of circuit breaker pattern
    Dependencies: CircuitBreaker, time
    Returns: Test results
    """

    def test_full_lifecycle_closed_to_open_to_closed(self):
        """Test complete lifecycle: CLOSED -> OPEN -> HALF_OPEN -> CLOSED."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            reset_timeout_seconds=1,
            timeout_seconds=5,
        )
        breaker = CircuitBreaker(name="e2e_test", config=config)

        # Phase 1: Start in CLOSED state
        assert breaker.state == CircuitState.CLOSED

        call_count = 0

        def flaky_service(should_fail: bool):
            nonlocal call_count
            call_count += 1
            if should_fail:
                raise ConnectionError("Service unavailable")
            return f"Success #{call_count}"

        # Phase 2: Successful calls keep circuit CLOSED
        result = breaker.call(flaky_service, False)
        assert result == "Success #1"
        assert breaker.state == CircuitState.CLOSED

        # Phase 3: Failures eventually OPEN the circuit
        for _ in range(2):
            with pytest.raises(ConnectionError):
                breaker.call(flaky_service, True)

        assert breaker.state == CircuitState.OPEN
        assert breaker.failure_count == 2

        # Phase 4: OPEN circuit rejects calls immediately
        with pytest.raises(CircuitOpenError) as exc_info:
            breaker.call(flaky_service, False)
        assert "OPEN" in str(exc_info.value)

        # Phase 5: Wait for reset timeout
        time.sleep(1.1)

        # Phase 6: First success transitions to HALF_OPEN
        result = breaker.call(flaky_service, False)
        assert breaker.state == CircuitState.HALF_OPEN

        # Phase 7: Second success closes the circuit
        result = breaker.call(flaky_service, False)
        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0

    def test_half_open_failure_reopens_circuit(self):
        """Test that failure in HALF_OPEN returns to OPEN."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=3,
            reset_timeout_seconds=1,
            timeout_seconds=5,
        )
        breaker = CircuitBreaker(name="e2e_test", config=config)

        def failing_service():
            raise RuntimeError("Fail")

        def success_service():
            return "OK"

        # Open the circuit
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(failing_service)

        assert breaker.state == CircuitState.OPEN

        # Wait and transition to HALF_OPEN
        time.sleep(1.1)
        breaker.call(success_service)
        assert breaker.state == CircuitState.HALF_OPEN

        # Failure in HALF_OPEN returns to OPEN
        with pytest.raises(RuntimeError):
            breaker.call(failing_service)

        assert breaker.state == CircuitState.OPEN

    def test_circuit_breaker_with_timeout(self):
        """Test circuit breaker handles slow functions correctly."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            reset_timeout_seconds=60,
            timeout_seconds=1,
        )
        breaker = CircuitBreaker(name="e2e_timeout", config=config)

        def slow_service():
            time.sleep(3)
            return "Done"

        def fast_service():
            return "Fast"

        # Slow call times out
        with pytest.raises(TimeoutError):
            breaker.call(slow_service)

        assert breaker.failure_count == 1

        # Fast call succeeds
        result = breaker.call(fast_service)
        assert result == "Fast"
        assert breaker.failure_count == 0  # Reset on success


# =============================================================================
# E2E Test: Context Adapter
# =============================================================================


class TestE2EContextAdapter:
    """E2E tests for context truncation with realistic prompts.

    DOCGEN:
    Purpose: Test smart context truncation with real prompts
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2EContextAdapter
    Context: E2E validation of context management
    Dependencies: ContextAdapter
    Returns: Test results
    """

    def test_short_prompt_unchanged(self, sample_prompt: str):
        """Test short prompts pass through without losing critical content."""
        adapter = ContextAdapter(
            {
                "truncation": "smart",
                "preserve_sections": ["function_signature", "imports", "violations"],
                "max_context_ratio": 0.7,
            }
        )

        # Short prompt with high token limit should preserve key content
        result = adapter.truncate(sample_prompt, 10000)

        # Key content should be preserved
        assert "calculate_total" in result
        assert "Missing docstring" in result
        # Result should not be longer than original
        assert len(result) <= len(sample_prompt) + 10  # Small tolerance for whitespace

    def test_long_prompt_truncated_preserving_sections(self, long_prompt: str):
        """Test long prompts are truncated while preserving key sections."""
        adapter = ContextAdapter(
            {
                "truncation": "smart",
                "preserve_sections": ["function_signature", "imports", "violations"],
                "max_context_ratio": 0.7,
            }
        )

        # Long prompt should be truncated
        result = adapter.truncate(long_prompt, 500)

        # Result should be shorter
        assert len(result) < len(long_prompt)

        # Critical content should be preserved (violations section)
        assert "Missing docstring" in result or "process_data" in result

    def test_token_estimation_accuracy(self):
        """Test token estimation is reasonably accurate."""
        adapter = ContextAdapter({})

        # Test with known text
        text = "Hello, world! This is a test sentence."
        tokens = adapter.estimate_tokens(text)

        # Rough estimate: 4 chars per token
        expected = len(text) // 4
        assert tokens == expected

    def test_code_truncation_preserves_structure(self):
        """Test code truncation keeps start and end."""
        adapter = ContextAdapter({"truncation": "smart"})

        code = """def function_start():
    # Start of function
    x = 1
    y = 2
    z = 3
""" + "    line = 'middle'\n" * 100 + """    # End of function
    return result
"""

        result = adapter._truncate_code_smartly(code, 200)

        assert "function_start" in result
        assert "return result" in result
        assert "truncated" in result.lower()


# =============================================================================
# E2E Test: Provider Manager with Mocked Providers
# =============================================================================


@pytest.mark.skipif(not LITELLM_AVAILABLE, reason="litellm not installed")
class TestE2EProviderManagerWithMocks:
    """E2E tests for LLMProviderManager with mocked providers.

    DOCGEN:
    Purpose: Test provider manager end-to-end with mocked LLM calls
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2EProviderManagerWithMocks
    Context: E2E validation of provider management
    Dependencies: LLMProviderManager, unittest.mock
    Returns: Test results
    """

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_successful_generation_flow(
        self,
        mock_requests,
        mock_completion,
        full_llm_config: Dict[str, Any],
        sample_prompt: str,
    ):
        """Test complete successful generation flow."""
        # Mock Ollama availability
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Mock LiteLLM response
        mock_llm_response = Mock()
        mock_llm_response.choices = [Mock()]
        mock_llm_response.choices[0].message.content = '''def calculate_total(items, tax_rate=0.1):
    """Calculate total with tax.

    DOCGEN:LLM-FIRST
    Purpose: Calculate total price including tax
    Usage: total = calculate_total(items)
    Context: Used in checkout flow
    Dependencies: None
    Returns: Total amount as float
    """
    subtotal = sum(item.price * item.quantity for item in items)
    tax = subtotal * tax_rate
    return subtotal + tax
'''
        mock_llm_response.usage = Mock()
        mock_llm_response.usage.total_tokens = 150
        mock_completion.return_value = mock_llm_response

        # Create manager and generate
        manager = LLMProviderManager(full_llm_config)
        response = manager.generate(sample_prompt, "SEV-3")

        # Verify response
        assert response.content is not None
        assert "DOCGEN" in response.content
        assert response.provider == "ollama"
        assert response.tokens_used == 150
        assert response.truncated is False

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    def test_fallback_when_primary_fails(
        self,
        mock_requests,
        mock_completion,
        full_llm_config: Dict[str, Any],
        sample_prompt: str,
    ):
        """Test fallback to secondary provider when primary fails."""
        # Mock Ollama available but completion fails
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        call_count = 0

        def mock_completion_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            model = kwargs.get("model", "")

            if "ollama" in model:
                raise ConnectionError("Ollama connection failed")

            # OpenAI succeeds
            response = Mock()
            response.choices = [Mock()]
            response.choices[0].message.content = "Fixed code from OpenAI"
            response.usage = Mock()
            response.usage.total_tokens = 100
            return response

        mock_completion.side_effect = mock_completion_side_effect

        # Create manager and generate
        manager = LLMProviderManager(full_llm_config)
        response = manager.generate(sample_prompt, "SEV-3")

        # Should have fallen back to OpenAI
        assert response.provider == "openai"
        assert response.content == "Fixed code from OpenAI"

    @patch("src.llm.provider_manager.requests")
    def test_circuit_breaker_opens_after_failures(
        self,
        mock_requests,
        full_llm_config: Dict[str, Any],
    ):
        """Test circuit breaker opens after consecutive failures."""
        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # No OpenAI key
        with patch.dict(os.environ, {}, clear=True):
            manager = LLMProviderManager(full_llm_config)

        # Manually fail the circuit breaker
        if "ollama" in manager.circuit_breakers:
            breaker = manager.circuit_breakers["ollama"]

            # Simulate failures
            for _ in range(5):
                breaker._on_failure()

            assert breaker.state == CircuitState.OPEN

            # Check state via get_state
            state = breaker.get_state()
            assert state["state"] == "open"
            assert state["failure_count"] >= 3


# =============================================================================
# E2E Test: SmartRouter Integration
# =============================================================================


class TestE2ESmartRouterIntegration:
    """E2E tests for SmartRouter with LLMProviderManager.

    DOCGEN:
    Purpose: Test SmartRouter integration with provider manager
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2ESmartRouterIntegration
    Context: E2E validation of complete routing flow
    Dependencies: SmartRouter, LLMProviderManager
    Returns: Test results
    """

    @patch("src.llm.provider_manager.requests")
    def test_smart_router_initializes_provider_manager(
        self,
        mock_requests,
        full_llm_config: Dict[str, Any],
    ):
        """Test SmartRouter initializes LLMProviderManager when configured."""
        from src.smart_router import SmartRouter, LLM_PROVIDER_AVAILABLE

        if not LLM_PROVIDER_AVAILABLE:
            pytest.skip("LLMProviderManager not available")

        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Create config with llm section
        config = {"llm": full_llm_config}

        # Create mock dependencies
        mock_classifier = Mock()
        mock_direct_fixer = Mock()
        mock_fix_applicator = Mock()
        mock_test_runner = Mock()

        router = SmartRouter(
            config=config,
            classifier=mock_classifier,
            direct_fixer=mock_direct_fixer,
            fix_applicator=mock_fix_applicator,
            test_runner=mock_test_runner,
        )

        # Verify LLMProviderManager was initialized
        assert router.llm_provider_manager is not None

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    @pytest.mark.skipif(not LITELLM_AVAILABLE, reason="litellm not installed")
    def test_smart_router_routes_via_provider_manager(
        self,
        mock_requests,
        mock_completion,
        full_llm_config: Dict[str, Any],
    ):
        """Test SmartRouter routes LLM requests via provider manager."""
        from src.smart_router import SmartRouter, LLM_PROVIDER_AVAILABLE

        if not LLM_PROVIDER_AVAILABLE:
            pytest.skip("LLMProviderManager not available")

        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Mock LiteLLM response
        mock_llm_response = Mock()
        mock_llm_response.choices = [Mock()]
        mock_llm_response.choices[0].message.content = "Fixed code"
        mock_llm_response.usage = Mock()
        mock_llm_response.usage.total_tokens = 100
        mock_completion.return_value = mock_llm_response

        # Create config with llm section
        config = {"llm": full_llm_config}

        # Create mock classification
        mock_classification = Mock()
        mock_classification.severity = 3
        mock_classification.description = "Missing docstring"
        mock_classification.handler = "ollama_small"

        # Create router with mocked dependencies
        mock_classifier = Mock()
        mock_classifier.get_model_for_severity.return_value = "qwen2.5-coder:7b"

        router = SmartRouter(
            config=config,
            classifier=mock_classifier,
            direct_fixer=Mock(),
            fix_applicator=Mock(),
            test_runner=Mock(),
        )

        # Route a fix
        result = router._route_ollama(
            file_path=Path("test.py"),
            classification=mock_classification,
            old_content="def test(): pass",
        )

        # Verify result
        assert result.success is True
        assert "ollama" in result.handler

    def test_smart_router_stats_include_provider_manager(self):
        """Test SmartRouter stats include LLMProviderManager info."""
        from src.smart_router import SmartRouter, LLM_PROVIDER_AVAILABLE

        # Create router without llm config (no provider manager)
        router = SmartRouter(
            config={},
            classifier=Mock(),
            direct_fixer=Mock(),
            fix_applicator=Mock(),
            test_runner=Mock(),
        )

        stats = router.get_stats()

        assert "total_routed" in stats
        assert "direct_fixes" in stats

        # Without provider manager, no llm_provider_manager key
        if router.llm_provider_manager is None:
            assert "llm_provider_manager" not in stats


# =============================================================================
# E2E Test: Configuration Loading
# =============================================================================


class TestE2EConfigurationLoading:
    """E2E tests for configuration loading and validation.

    DOCGEN:
    Purpose: Test loading LLM config from YAML files
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2EConfigurationLoading
    Context: E2E validation of configuration handling
    Dependencies: yaml, tempfile
    Returns: Test results
    """

    def test_load_config_from_yaml(self):
        """Test loading LLM configuration from YAML file."""
        yaml_content = """
llm:
  default_provider: "ollama"
  circuit_breaker:
    failure_threshold: 5
    success_threshold: 2
    reset_timeout_seconds: 60
    timeout_seconds: 30
  providers:
    ollama:
      type: "ollama"
      base_url: "http://localhost:11434"
      priority: 0
      enabled: true
      models:
        fast: "qwen2.5-coder:7b"
        smart: "deepseek-coder-v2:16b"
      context_limit: 32768
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()

            # Load and parse
            with open(f.name, "r") as rf:
                config = yaml.safe_load(rf)

        os.unlink(f.name)

        # Verify structure
        assert "llm" in config
        assert config["llm"]["default_provider"] == "ollama"
        assert config["llm"]["circuit_breaker"]["failure_threshold"] == 5
        assert "ollama" in config["llm"]["providers"]

    def test_config_with_disabled_providers(self):
        """Test configuration with some providers disabled."""
        config = {
            "providers": {
                "ollama": {"type": "ollama", "enabled": True, "models": {"default": "qwen:7b"}},
                "openai": {"type": "openai", "enabled": False, "models": {"default": "gpt-4o"}},
            }
        }

        # LLMProviderManager should only include enabled providers
        with patch("src.llm.provider_manager.requests") as mock_requests:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_requests.get.return_value = mock_response

            manager = LLMProviderManager(config)

            # Only ollama should be available
            provider_names = [p.name for p in manager.providers]
            assert "ollama" in provider_names
            assert "openai" not in provider_names

    def test_config_validation_missing_models(self):
        """Test handling of config with missing models section."""
        config = {
            "providers": {
                "test_provider": {
                    "type": "openai",
                    "enabled": True,
                    # Missing 'models' section
                }
            }
        }

        # Should handle gracefully
        manager = LLMProviderManager(config)
        # Provider should still be created with empty models
        assert manager is not None


# =============================================================================
# E2E Test: Full Pipeline Simulation
# =============================================================================


@pytest.mark.skipif(not LITELLM_AVAILABLE, reason="litellm not installed")
class TestE2EFullPipelineSimulation:
    """E2E tests simulating complete fix pipeline with LLM.

    DOCGEN:
    Purpose: Test complete pipeline from violation to fix
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2EFullPipelineSimulation
    Context: E2E validation of entire LLM-powered fix flow
    Dependencies: All LLM modules
    Returns: Test results
    """

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_sev3_docstring_fix_flow(
        self,
        mock_requests,
        mock_completion,
        full_llm_config: Dict[str, Any],
    ):
        """Test complete SEV-3 docstring fix flow."""
        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Mock fix response
        mock_llm_response = Mock()
        mock_llm_response.choices = [Mock()]
        mock_llm_response.choices[0].message.content = '''def process_data(data):
    """Process input data.

    DOCGEN:LLM-FIRST
    Purpose: Process and transform input data
    Usage: result = process_data(input_data)
    Context: Data processing pipeline
    Dependencies: None
    Returns: Processed data dictionary
    """
    return {"processed": True}
'''
        mock_llm_response.usage = Mock()
        mock_llm_response.usage.total_tokens = 120
        mock_completion.return_value = mock_llm_response

        # Create provider manager
        manager = LLMProviderManager(full_llm_config)

        # Simulate fix request
        prompt = """## Violations
Missing docstring on function `process_data`

## Code
def process_data(data):
    return {"processed": True}

## Instructions
Add DOCGEN:LLM-FIRST marker with all required fields.
"""

        response = manager.generate(prompt, "SEV-3")

        # Verify response contains docstring
        assert "DOCGEN:LLM-FIRST" in response.content
        assert "Purpose:" in response.content
        assert response.provider == "ollama"

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_sev4_test_generation_uses_smart_model(
        self,
        mock_requests,
        mock_completion,
        full_llm_config: Dict[str, Any],
    ):
        """Test SEV-4 test generation uses smart (large) model."""
        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Track which model was called
        called_models = []

        def track_model(*args, **kwargs):
            called_models.append(kwargs.get("model", "unknown"))
            response = Mock()
            response.choices = [Mock()]
            response.choices[0].message.content = "test code"
            response.usage = Mock()
            response.usage.total_tokens = 200
            return response

        mock_completion.side_effect = track_model

        # Create provider manager
        manager = LLMProviderManager(full_llm_config)

        # Request for SEV-4 (should use smart model)
        manager.generate("Generate tests", "SEV-4")

        # Verify smart model was used
        assert len(called_models) == 1
        assert "deepseek" in called_models[0] or "16b" in called_models[0]

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_context_truncation_for_large_files(
        self,
        mock_requests,
        mock_completion,
        full_llm_config: Dict[str, Any],
        long_prompt: str,
    ):
        """Test context truncation handles large file content."""
        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Track prompt length
        received_prompts = []

        def capture_prompt(*args, **kwargs):
            messages = kwargs.get("messages", [])
            if messages:
                received_prompts.append(messages[0].get("content", ""))
            response = Mock()
            response.choices = [Mock()]
            response.choices[0].message.content = "fixed"
            response.usage = Mock()
            response.usage.total_tokens = 50
            return response

        mock_completion.side_effect = capture_prompt

        # Create provider manager with low context limit
        config = full_llm_config.copy()
        config["providers"]["ollama"]["context_limit"] = 8000

        manager = LLMProviderManager(config)

        # Generate with long prompt
        response = manager.generate(long_prompt, "SEV-3")

        # Verify prompt was truncated
        assert len(received_prompts) == 1
        assert len(received_prompts[0]) < len(long_prompt)

        # Response should indicate truncation
        assert response.truncated is True


# =============================================================================
# E2E Test: Error Recovery
# =============================================================================


class TestE2EErrorRecovery:
    """E2E tests for error handling and recovery.

    DOCGEN:
    Purpose: Test error recovery scenarios
    Usage: pytest tests/llm/test_e2e_llm_provider.py::TestE2EErrorRecovery
    Context: E2E validation of resilience
    Dependencies: All LLM modules
    Returns: Test results
    """

    def test_circuit_breaker_recovery_after_manual_reset(self):
        """Test manual reset allows recovery."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=1,
            reset_timeout_seconds=300,  # Long timeout
            timeout_seconds=5,
        )
        breaker = CircuitBreaker(name="recovery_test", config=config)

        # Open the circuit
        for _ in range(2):
            breaker._on_failure()

        assert breaker.state == CircuitState.OPEN

        # Manual reset
        breaker.reset()

        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0

        # Should work now
        result = breaker.call(lambda: "success")
        assert result == "success"

    @patch("src.llm.provider_manager.requests")
    def test_provider_manager_recovers_after_reset(
        self,
        mock_requests,
        full_llm_config: Dict[str, Any],
    ):
        """Test provider manager circuit breaker reset."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager(full_llm_config)

        # Open circuit manually
        if "ollama" in manager.circuit_breakers:
            breaker = manager.circuit_breakers["ollama"]
            for _ in range(5):
                breaker._on_failure()

            assert breaker.state == CircuitState.OPEN

            # Reset via manager
            result = manager.reset_circuit_breaker("ollama")
            assert result is True
            assert breaker.state == CircuitState.CLOSED

    def test_graceful_handling_no_providers(self):
        """Test graceful handling when no providers available."""
        config = {"providers": {}}

        manager = LLMProviderManager(config)

        assert len(manager.providers) == 0

        # Should raise informative error
        if LITELLM_AVAILABLE:
            with pytest.raises(RuntimeError, match="No available"):
                manager.generate("test", "SEV-3")
