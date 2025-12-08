"""Tests for LLM Provider Manager implementation.

Comprehensive test suite for LLMProviderManager including provider initialization,
context truncation, fallback behavior, and circuit breaker integration.

DOCGEN:
Purpose: Test suite for LLMProviderManager implementation
Usage: pytest tests/llm/test_provider_manager.py -v
Context: Tests for src/llm/provider_manager.py
Dependencies: pytest, unittest.mock
Returns: Test results via pytest
"""

import pytest
from typing import Dict, Any
from unittest.mock import Mock, patch, MagicMock

from src.llm.provider_manager import (
    LLMProviderManager,
    LLMResponse,
    ContextAdapter,
    ProviderConfig,
    LITELLM_AVAILABLE,
)
from src.llm.circuit_breaker import CircuitOpenError, CircuitState


@pytest.fixture
def mock_config() -> Dict[str, Any]:
    """Create mock configuration for testing.

    DOCGEN:
    Purpose: Provide test configuration dictionary
    Usage: Automatic pytest fixture
    Context: Used by most tests requiring config
    Dependencies: None
    Returns: Dictionary with test configuration
    """
    return {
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
        },
        "selection": {
            "prefer_local": True,
            "fallback_on_error": True,
        },
        "circuit_breaker": {
            "failure_threshold": 3,
            "success_threshold": 2,
            "reset_timeout_seconds": 60,
            "timeout_seconds": 30,
        },
        "context_strategy": {
            "truncation": "smart",
            "preserve_sections": ["function_signature", "imports", "violations"],
            "max_context_ratio": 0.7,
        },
    }


@pytest.fixture
def context_adapter_config() -> Dict[str, Any]:
    """Create context adapter configuration.

    DOCGEN:
    Purpose: Provide config for ContextAdapter tests
    Usage: Automatic pytest fixture
    Context: Used by ContextAdapter test class
    Dependencies: None
    Returns: Dictionary with context strategy config
    """
    return {
        "truncation": "smart",
        "preserve_sections": ["function_signature", "imports", "violations"],
        "max_context_ratio": 0.7,
    }


class TestContextAdapter:
    """Test suite for ContextAdapter.

    DOCGEN:
    Purpose: Test smart context truncation
    Usage: pytest tests/llm/test_provider_manager.py::TestContextAdapter
    Context: Tests for ContextAdapter class
    Dependencies: pytest, ContextAdapter
    Returns: Test results
    """

    def test_init_with_config(self, context_adapter_config: Dict[str, Any]):
        """Test ContextAdapter initialization."""
        adapter = ContextAdapter(context_adapter_config)

        assert adapter.strategy == "smart"
        assert "function_signature" in adapter.preserve_sections
        assert adapter.max_ratio == 0.7

    def test_init_with_defaults(self):
        """Test ContextAdapter with empty config uses defaults."""
        adapter = ContextAdapter({})

        assert adapter.strategy == "smart"
        assert adapter.max_ratio == 0.7

    def test_estimate_tokens(self, context_adapter_config: Dict[str, Any]):
        """Test token estimation."""
        adapter = ContextAdapter(context_adapter_config)

        # 4 chars = 1 token approximately
        text = "a" * 100
        tokens = adapter.estimate_tokens(text)

        assert tokens == 25

    def test_truncate_short_prompt(self, context_adapter_config: Dict[str, Any]):
        """Test truncation with short prompt that fits."""
        adapter = ContextAdapter(context_adapter_config)

        short_prompt = "Fix this code:\n```python\ndef hello(): pass\n```"
        result = adapter.truncate(short_prompt, 1000)

        # Should not be truncated
        assert result == short_prompt

    def test_truncate_long_prompt(self, context_adapter_config: Dict[str, Any]):
        """Test truncation of long prompt."""
        adapter = ContextAdapter(context_adapter_config)

        # Create long prompt
        long_code = "x = 1\n" * 1000
        long_prompt = f"## Violations\nMissing docstring\n\n## Code\n{long_code}"

        result = adapter.truncate(long_prompt, 100)

        # Should be truncated
        assert len(result) < len(long_prompt)
        assert "truncated" in result.lower() or len(result) <= 400

    def test_truncate_simple_strategy(self):
        """Test simple truncation strategy."""
        adapter = ContextAdapter({"truncation": "simple"})

        long_text = "a" * 1000
        result = adapter.truncate(long_text, 50)

        # Simple truncation: 50 tokens * 4 chars = 200 chars
        assert len(result) == 200

    def test_parse_sections(self, context_adapter_config: Dict[str, Any]):
        """Test prompt section parsing."""
        adapter = ContextAdapter(context_adapter_config)

        prompt = """## Violations
Missing docstring

## Code
```python
def hello():
    pass
```

## Context
Some context here
"""

        sections = adapter._parse_sections(prompt)

        assert "violations" in sections or "header" in sections
        assert len(sections) > 0

    def test_truncate_code_smartly(self, context_adapter_config: Dict[str, Any]):
        """Test smart code truncation preserves start and end."""
        adapter = ContextAdapter(context_adapter_config)

        code = "start\n" + ("middle\n" * 100) + "end"
        result = adapter._truncate_code_smartly(code, 100)

        assert "start" in result
        assert "end" in result
        assert "truncated" in result.lower()


class TestLLMResponse:
    """Test suite for LLMResponse dataclass.

    DOCGEN:
    Purpose: Test response dataclass
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMResponse
    Context: Tests for LLMResponse
    Dependencies: pytest, LLMResponse
    Returns: Test results
    """

    def test_create_response(self):
        """Test creating LLMResponse."""
        response = LLMResponse(
            content="Fixed code",
            model="gpt-4o",
            provider="openai",
            tokens_used=100,
            latency_ms=500.0,
        )

        assert response.content == "Fixed code"
        assert response.model == "gpt-4o"
        assert response.provider == "openai"
        assert response.tokens_used == 100
        assert response.latency_ms == 500.0
        assert response.truncated is False
        assert response.original_tokens == 0

    def test_create_response_with_truncation_info(self):
        """Test creating LLMResponse with truncation metadata."""
        response = LLMResponse(
            content="Fixed code",
            model="gpt-4o",
            provider="openai",
            tokens_used=100,
            latency_ms=500.0,
            truncated=True,
            original_tokens=5000,
        )

        assert response.truncated is True
        assert response.original_tokens == 5000


class TestProviderConfig:
    """Test suite for ProviderConfig dataclass.

    DOCGEN:
    Purpose: Test provider configuration
    Usage: pytest tests/llm/test_provider_manager.py::TestProviderConfig
    Context: Tests for ProviderConfig
    Dependencies: pytest, ProviderConfig
    Returns: Test results
    """

    def test_create_config(self):
        """Test creating ProviderConfig."""
        config = ProviderConfig(
            name="ollama",
            type="ollama",
            models={"fast": "qwen:7b", "smart": "llama:70b"},
            context_limit=32768,
            base_url="http://localhost:11434",
        )

        assert config.name == "ollama"
        assert config.type == "ollama"
        assert config.models["fast"] == "qwen:7b"
        assert config.context_limit == 32768
        assert config.enabled is True
        assert config.priority == 0

    def test_config_defaults(self):
        """Test ProviderConfig default values."""
        config = ProviderConfig(
            name="test",
            type="openai",
            models={"default": "gpt-4o"},
        )

        assert config.context_limit == 32768
        assert config.base_url is None
        assert config.api_key_env is None
        assert config.priority == 0
        assert config.enabled is True


class TestLLMProviderManagerInit:
    """Test suite for LLMProviderManager initialization.

    DOCGEN:
    Purpose: Test manager initialization
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMProviderManagerInit
    Context: Tests for __init__
    Dependencies: pytest, unittest.mock
    Returns: Test results
    """

    @patch("src.llm.provider_manager.requests")
    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    def test_init_with_available_providers(
        self, mock_requests, mock_config: Dict[str, Any]
    ):
        """Test initialization with available providers."""
        # Mock Ollama availability check
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager(mock_config)

        assert len(manager.providers) > 0
        assert len(manager.circuit_breakers) == len(manager.providers)

    @patch("src.llm.provider_manager.requests")
    def test_init_with_unavailable_ollama(
        self, mock_requests, mock_config: Dict[str, Any]
    ):
        """Test initialization when Ollama is unavailable."""
        # Mock Ollama unavailable
        mock_requests.get.side_effect = Exception("Connection refused")

        # No OpenAI key set
        with patch.dict("os.environ", {}, clear=True):
            manager = LLMProviderManager(mock_config)

        # Should have no providers
        assert len(manager.providers) == 0

    @patch("src.llm.provider_manager.requests")
    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    def test_init_creates_circuit_breakers(
        self, mock_requests, mock_config: Dict[str, Any]
    ):
        """Test that circuit breakers are created for each provider."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager(mock_config)

        for provider in manager.providers:
            assert provider.name in manager.circuit_breakers

    @patch("src.llm.provider_manager.requests")
    def test_init_with_empty_config(self, mock_requests):
        """Test initialization with empty config."""
        manager = LLMProviderManager({})

        assert len(manager.providers) == 0
        assert manager.context_strategy is not None


class TestLLMProviderManagerProviderChecks:
    """Test suite for provider availability checks.

    DOCGEN:
    Purpose: Test provider availability detection
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMProviderManagerProviderChecks
    Context: Tests for _is_available
    Dependencies: pytest, unittest.mock
    Returns: Test results
    """

    @patch("src.llm.provider_manager.requests")
    def test_ollama_available(self, mock_requests):
        """Test Ollama availability check when running."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="ollama",
            type="ollama",
            models={"default": "qwen:7b"},
            base_url="http://localhost:11434",
        )

        result = manager._is_available(provider)

        assert result is True
        mock_requests.get.assert_called_once()

    @patch("src.llm.provider_manager.requests")
    def test_ollama_unavailable(self, mock_requests):
        """Test Ollama availability check when not running."""
        mock_requests.get.side_effect = Exception("Connection refused")

        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="ollama",
            type="ollama",
            models={"default": "qwen:7b"},
        )

        result = manager._is_available(provider)

        assert result is False

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    def test_openai_available_with_key(self):
        """Test OpenAI availability with API key set."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="openai",
            type="openai",
            models={"default": "gpt-4o"},
            api_key_env="OPENAI_API_KEY",
        )

        result = manager._is_available(provider)

        assert result is True

    @patch.dict("os.environ", {}, clear=True)
    def test_openai_unavailable_without_key(self):
        """Test OpenAI availability without API key."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="openai",
            type="openai",
            models={"default": "gpt-4o"},
            api_key_env="OPENAI_API_KEY",
        )

        result = manager._is_available(provider)

        assert result is False


class TestLLMProviderManagerModelString:
    """Test suite for LiteLLM model string building.

    DOCGEN:
    Purpose: Test model string construction
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMProviderManagerModelString
    Context: Tests for _build_litellm_model
    Dependencies: pytest
    Returns: Test results
    """

    def test_ollama_model_string(self):
        """Test Ollama model string format."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="ollama",
            type="ollama",
            models={"default": "qwen:7b"},
        )

        result = manager._build_litellm_model(provider, "qwen:7b")

        assert result == "ollama/qwen:7b"

    def test_openai_model_string(self):
        """Test OpenAI model string format."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="openai",
            type="openai",
            models={"default": "gpt-4o"},
        )

        result = manager._build_litellm_model(provider, "gpt-4o")

        # OpenAI models don't need prefix
        assert result == "gpt-4o"

    def test_anthropic_model_string(self):
        """Test Anthropic model string format."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="anthropic",
            type="anthropic",
            models={"default": "claude-3-opus"},
        )

        result = manager._build_litellm_model(provider, "claude-3-opus")

        assert result == "anthropic/claude-3-opus"

    def test_azure_model_string(self):
        """Test Azure model string format."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="azure",
            type="azure",
            models={"default": "gpt-4"},
        )

        result = manager._build_litellm_model(provider, "gpt-4")

        assert result == "azure/gpt-4"

    def test_custom_provider_model_string(self):
        """Test custom provider uses openai-compatible format."""
        manager = LLMProviderManager({})
        provider = ProviderConfig(
            name="company_oss",
            type="custom",
            models={"default": "oss-5.1"},
        )

        result = manager._build_litellm_model(provider, "oss-5.1")

        assert result == "openai/oss-5.1"


@pytest.mark.skipif(not LITELLM_AVAILABLE, reason="litellm not installed")
class TestLLMProviderManagerGenerate:
    """Test suite for generate method.

    DOCGEN:
    Purpose: Test LLM generation with mocked providers
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMProviderManagerGenerate
    Context: Tests for generate() method
    Dependencies: pytest, unittest.mock, litellm
    Returns: Test results
    """

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_generate_success(
        self, mock_requests, mock_completion, mock_config: Dict[str, Any]
    ):
        """Test successful generation."""
        # Mock Ollama available
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        # Mock LiteLLM response
        mock_llm_response = Mock()
        mock_llm_response.choices = [Mock()]
        mock_llm_response.choices[0].message.content = "Fixed code"
        mock_llm_response.usage.total_tokens = 100
        mock_completion.return_value = mock_llm_response

        manager = LLMProviderManager(mock_config)
        result = manager.generate("Fix this code", "SEV-3")

        assert result.content == "Fixed code"
        assert result.tokens_used == 100
        mock_completion.assert_called_once()

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_generate_selects_fast_model_for_sev3(
        self, mock_requests, mock_completion, mock_config: Dict[str, Any]
    ):
        """Test SEV-3 uses fast model."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        mock_llm_response = Mock()
        mock_llm_response.choices = [Mock()]
        mock_llm_response.choices[0].message.content = "Fixed"
        mock_llm_response.usage.total_tokens = 50
        mock_completion.return_value = mock_llm_response

        manager = LLMProviderManager(mock_config)
        result = manager.generate("Fix this code", "SEV-3")

        # SEV-3 should use "fast" model tier
        assert result.model == "qwen2.5-coder:7b"

    @patch("src.llm.provider_manager.completion")
    @patch("src.llm.provider_manager.requests")
    def test_generate_selects_smart_model_for_sev4(
        self, mock_requests, mock_completion, mock_config: Dict[str, Any]
    ):
        """Test SEV-4 uses smart model."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        mock_llm_response = Mock()
        mock_llm_response.choices = [Mock()]
        mock_llm_response.choices[0].message.content = "Fixed"
        mock_llm_response.usage.total_tokens = 50
        mock_completion.return_value = mock_llm_response

        manager = LLMProviderManager(mock_config)
        result = manager.generate("Fix this code", "SEV-4")

        # SEV-4 should use "smart" model tier
        assert result.model == "deepseek-coder-v2:16b"

    @patch("src.llm.provider_manager.requests")
    def test_generate_no_providers_raises(
        self, mock_requests, mock_config: Dict[str, Any]
    ):
        """Test generate raises error when no providers available."""
        mock_requests.get.side_effect = Exception("Connection refused")

        with patch.dict("os.environ", {}, clear=True):
            manager = LLMProviderManager(mock_config)

        with pytest.raises(RuntimeError, match="No available LLM provider"):
            manager.generate("Fix this code", "SEV-3")


class TestLLMProviderManagerStats:
    """Test suite for statistics and monitoring methods.

    DOCGEN:
    Purpose: Test monitoring interfaces
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMProviderManagerStats
    Context: Tests for get_stats, get_available_providers
    Dependencies: pytest
    Returns: Test results
    """

    @patch("src.llm.provider_manager.requests")
    def test_get_stats(self, mock_requests, mock_config: Dict[str, Any]):
        """Test get_stats returns correct structure."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager(mock_config)
        stats = manager.get_stats()

        assert "providers_available" in stats
        assert "provider_names" in stats
        assert "circuit_breakers" in stats

    @patch("src.llm.provider_manager.requests")
    def test_get_available_providers(self, mock_requests, mock_config: Dict[str, Any]):
        """Test get_available_providers returns provider info."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager(mock_config)
        providers = manager.get_available_providers()

        assert isinstance(providers, list)
        for p in providers:
            assert "name" in p
            assert "type" in p
            assert "models" in p
            assert "circuit_state" in p

    @patch("src.llm.provider_manager.requests")
    def test_reset_circuit_breaker(self, mock_requests, mock_config: Dict[str, Any]):
        """Test circuit breaker reset."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.get.return_value = mock_response

        manager = LLMProviderManager(mock_config)

        # Reset existing provider
        result = manager.reset_circuit_breaker("ollama")
        assert result is True

        # Reset non-existent provider
        result = manager.reset_circuit_breaker("nonexistent")
        assert result is False


class TestLLMProviderManagerWithoutLiteLLM:
    """Test suite for behavior when litellm is not installed.

    DOCGEN:
    Purpose: Test graceful handling when litellm unavailable
    Usage: pytest tests/llm/test_provider_manager.py::TestLLMProviderManagerWithoutLiteLLM
    Context: Tests for import error handling
    Dependencies: pytest
    Returns: Test results
    """

    def test_init_works_without_litellm(self):
        """Test manager can initialize without litellm."""
        # This should not raise, even without litellm
        manager = LLMProviderManager({})
        assert manager is not None

    @patch("src.llm.provider_manager.LITELLM_AVAILABLE", False)
    def test_generate_raises_without_litellm(self):
        """Test generate raises helpful error without litellm."""
        manager = LLMProviderManager({})

        with pytest.raises(RuntimeError, match="litellm is not installed"):
            manager.generate("test", "SEV-3")
