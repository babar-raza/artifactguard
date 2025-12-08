"""LLM Provider abstraction using LiteLLM.

Provides a unified interface for multiple LLM providers (Ollama, OpenAI, Claude,
company OSS models) with automatic fallback, smart context truncation, and
circuit breaker integration for resilience.

DOCGEN:
Purpose: Unified LLM provider interface with LiteLLM abstraction
Usage: manager = LLMProviderManager(config); response = manager.generate(prompt, "SEV-3")
Context: Core LLM integration layer for provider-agnostic AI fix generation
Dependencies: litellm, requests, circuit_breaker
Returns: LLMProviderManager with generate() method for LLM calls
"""

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from src.llm.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitOpenError,
)

logger = logging.getLogger(__name__)

# Optional litellm import with graceful fallback
try:
    from litellm import completion

    LITELLM_AVAILABLE = True
except ImportError:
    LITELLM_AVAILABLE = False
    completion = None  # type: ignore
    logger.warning(
        "litellm not installed. Install with: pip install litellm"
    )

# Optional requests import for Ollama availability check
try:
    import requests

    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False
    requests = None  # type: ignore


@dataclass
class LLMResponse:
    """Response from LLM provider with metadata.

    DOCGEN:
    Purpose: Encapsulate LLM response with provider metadata and metrics
    Usage: response = LLMResponse(content="fixed code", model="gpt-4o", ...)
    Context: Returned by LLMProviderManager.generate() with full response details
    Dependencies: dataclasses
    Returns: Dataclass with response content and metadata
    """

    content: str
    model: str
    provider: str
    tokens_used: int
    latency_ms: float
    truncated: bool = False
    original_tokens: int = 0


@dataclass
class ProviderConfig:
    """Configuration for a single LLM provider.

    DOCGEN:
    Purpose: Store configuration for one LLM provider
    Usage: config = ProviderConfig(name="ollama", type="ollama", ...)
    Context: Internal representation of provider settings
    Dependencies: dataclasses
    Returns: Provider configuration dataclass
    """

    name: str
    type: str
    models: Dict[str, str]
    context_limit: int = 32768
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    priority: int = 0
    enabled: bool = True


class ContextAdapter:
    """Smart context management for limited-context models.

    Implements intelligent prompt truncation that preserves critical sections
    like function signatures, imports, and violation descriptions while
    truncating less important code sections.

    DOCGEN:
    Purpose: Smart context truncation preserving critical prompt sections
    Usage: adapter = ContextAdapter(config); truncated = adapter.truncate(prompt, 4096)
    Context: Used by LLMProviderManager when prompt exceeds context limit
    Dependencies: None
    Returns: ContextAdapter with truncate() method
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize context adapter with truncation settings.

        DOCGEN:
        Purpose: Configure context truncation behavior
        Usage: adapter = ContextAdapter({"truncation": "smart", "preserve_sections": [...]})
        Context: Called during LLMProviderManager initialization
        Dependencies: None
        Returns: None (initializes instance state)

        Args:
            config: Dictionary with truncation settings
        """
        self.strategy = config.get("truncation", "smart")
        self.preserve_sections = config.get(
            "preserve_sections",
            ["function_signature", "imports", "violations"],
        )
        self.max_ratio = config.get("max_context_ratio", 0.7)

    def truncate(self, prompt: str, max_tokens: int) -> str:
        """Truncate prompt while preserving critical sections.

        DOCGEN:
        Purpose: Truncate prompt to fit context limit while preserving key sections
        Usage: truncated = adapter.truncate(long_prompt, 4096)
        Context: Called when prompt exceeds provider's context limit
        Dependencies: None
        Returns: Truncated prompt string fitting within token limit

        Args:
            prompt: Original prompt text
            max_tokens: Maximum tokens allowed

        Returns:
            Truncated prompt string
        """
        if self.strategy != "smart":
            # Simple truncation
            max_chars = max_tokens * 4
            return prompt[:max_chars]

        # Smart truncation: preserve critical sections
        sections = self._parse_sections(prompt)

        # Always preserve critical sections
        preserved = ""
        for section_name in self.preserve_sections:
            if section_name in sections:
                preserved += sections[section_name] + "\n\n"

        # Calculate remaining budget
        preserved_tokens = len(preserved) // 4
        remaining = max_tokens - preserved_tokens

        # Add truncated code body
        code_body = sections.get("code_body", "")
        if remaining > 0:
            truncated_code = self._truncate_code_smartly(code_body, remaining * 4)
            return preserved + truncated_code

        return preserved

    def _parse_sections(self, prompt: str) -> Dict[str, str]:
        """Parse prompt into sections based on markdown headers.

        DOCGEN:
        Purpose: Split prompt into named sections for selective preservation
        Usage: sections = self._parse_sections(prompt)
        Context: Internal method for smart truncation
        Dependencies: None
        Returns: Dictionary mapping section names to content

        Args:
            prompt: Prompt text to parse

        Returns:
            Dictionary of section name -> content
        """
        sections: Dict[str, str] = {}
        lines = prompt.split("\n")
        current_section = "header"
        current_content: List[str] = []

        for line in lines:
            if line.startswith("## "):
                if current_content:
                    sections[current_section] = "\n".join(current_content)
                current_section = line[3:].strip().lower().replace(" ", "_")
                current_content = [line]
            elif line.startswith("```"):
                # Start of code block
                if "code_body" not in sections:
                    sections["code_body"] = ""
                current_section = "code_body"
                current_content.append(line)
            else:
                current_content.append(line)

        if current_content:
            sections[current_section] = "\n".join(current_content)

        return sections

    def _truncate_code_smartly(self, code: str, max_chars: int) -> str:
        """Keep beginning and end of code, truncating middle.

        DOCGEN:
        Purpose: Truncate code preserving start and end for context
        Usage: truncated = self._truncate_code_smartly(code, 1000)
        Context: Internal method for code-aware truncation
        Dependencies: None
        Returns: Truncated code with middle replaced by marker

        Args:
            code: Code text to truncate
            max_chars: Maximum characters allowed

        Returns:
            Truncated code string
        """
        if len(code) <= max_chars:
            return code

        # Keep first 60% and last 40%
        keep_start = int(max_chars * 0.6)
        keep_end = int(max_chars * 0.4)

        return (
            code[:keep_start]
            + "\n\n... [truncated for context limit] ...\n\n"
            + code[-keep_end:]
        )

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for text.

        DOCGEN:
        Purpose: Rough token estimation (4 chars = 1 token)
        Usage: tokens = adapter.estimate_tokens(prompt)
        Context: Used to check if truncation is needed
        Dependencies: None
        Returns: Estimated token count

        Args:
            text: Text to estimate

        Returns:
            Estimated token count
        """
        return len(text) // 4


class LLMProviderManager:
    """Manage LLM providers with automatic fallback and circuit breakers.

    Provides a unified interface for multiple LLM providers using LiteLLM,
    with automatic failover, smart context truncation, and circuit breaker
    protection against cascading failures.

    DOCGEN:
    Purpose: Unified LLM provider management with fallback and resilience
    Usage: manager = LLMProviderManager(config); response = manager.generate(prompt, "SEV-3")
    Context: Core LLM integration layer replacing direct Ollama calls
    Dependencies: litellm, circuit_breaker, context_adapter
    Returns: LLMProviderManager with generate() and generate_with_model() methods
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize provider manager with configuration.

        DOCGEN:
        Purpose: Initialize providers, circuit breakers, and context adapter
        Usage: manager = LLMProviderManager(config_dict)
        Context: Called during pipeline initialization
        Dependencies: config dict with providers, selection, context_strategy sections
        Returns: None (initializes instance state)

        Args:
            config: Configuration dictionary with LLM settings
        """
        self.config = config
        self.providers = self._init_providers(config.get("providers", {}))
        self.selection = config.get("selection", {})
        self.context_strategy = ContextAdapter(config.get("context_strategy", {}))

        # Initialize circuit breakers for each provider
        breaker_config_dict = config.get("circuit_breaker", {})
        breaker_config = CircuitBreakerConfig(
            failure_threshold=breaker_config_dict.get("failure_threshold", 5),
            success_threshold=breaker_config_dict.get("success_threshold", 2),
            reset_timeout_seconds=breaker_config_dict.get("reset_timeout_seconds", 60),
            timeout_seconds=breaker_config_dict.get("timeout_seconds", 30),
        )

        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        for provider in self.providers:
            self.circuit_breakers[provider.name] = CircuitBreaker(
                name=provider.name, config=breaker_config
            )

        logger.info(
            f"LLMProviderManager initialized with {len(self.providers)} providers"
        )

    def _init_providers(self, providers_config: Dict[str, Any]) -> List[ProviderConfig]:
        """Initialize and validate providers from configuration.

        DOCGEN:
        Purpose: Parse provider config and check availability
        Usage: providers = self._init_providers(config["providers"])
        Context: Called during __init__ to set up provider list
        Dependencies: ProviderConfig, _is_available
        Returns: List of available ProviderConfig sorted by priority

        Args:
            providers_config: Dictionary of provider configurations

        Returns:
            List of available providers sorted by priority
        """
        providers: List[ProviderConfig] = []

        for name, pconfig in providers_config.items():
            provider = ProviderConfig(
                name=name,
                type=pconfig.get("type", name),
                models=pconfig.get("models", {}),
                context_limit=pconfig.get("context_limit", 32768),
                base_url=pconfig.get("base_url"),
                api_key_env=pconfig.get("api_key_env"),
                priority=pconfig.get("priority", 0),
                enabled=pconfig.get("enabled", True),
            )

            if not provider.enabled:
                logger.debug(f"Provider {name} is disabled")
                continue

            if self._is_available(provider):
                providers.append(provider)
                logger.debug(f"Provider {name} is available")
            else:
                logger.debug(f"Provider {name} is not available")

        # Sort by priority (lower = higher priority)
        providers.sort(key=lambda p: p.priority)
        return providers

    def _is_available(self, provider: ProviderConfig) -> bool:
        """Check if provider is available and configured.

        DOCGEN:
        Purpose: Verify provider availability before adding to list
        Usage: if self._is_available(provider): providers.append(provider)
        Context: Called during initialization to filter available providers
        Dependencies: requests (for Ollama check), os.getenv (for API keys)
        Returns: True if provider is available, False otherwise

        Args:
            provider: Provider configuration to check

        Returns:
            True if available, False otherwise
        """
        if provider.type == "ollama":
            if not REQUESTS_AVAILABLE:
                return False
            try:
                url = provider.base_url or "http://localhost:11434"
                response = requests.get(f"{url}/api/tags", timeout=2)
                return response.status_code == 200
            except Exception:
                return False

        elif provider.api_key_env:
            # Check if API key environment variable is set
            return os.getenv(provider.api_key_env) is not None

        # Default: assume available
        return True

    def generate(
        self,
        prompt: str,
        task_severity: str,
        temperature: float = 0.3,
    ) -> LLMResponse:
        """Generate response with automatic provider selection and fallback.

        DOCGEN:
        Purpose: Generate LLM response with automatic provider fallback
        Usage: response = manager.generate(prompt, "SEV-3")
        Context: Main entry point for LLM generation with resilience
        Dependencies: litellm, circuit_breakers, context_strategy
        Returns: LLMResponse with generated content and metadata

        Args:
            prompt: Prompt text for generation
            task_severity: Severity level (SEV-1 through SEV-6) for model selection
            temperature: Generation temperature (default 0.3)

        Returns:
            LLMResponse with generated content

        Raises:
            RuntimeError: If no provider can handle request
        """
        if not LITELLM_AVAILABLE:
            raise RuntimeError(
                "litellm is not installed. Install with: pip install litellm"
            )

        # Select model tier based on severity
        model_tier = (
            "fast" if task_severity in ["SEV-1", "SEV-2", "SEV-3"] else "smart"
        )

        last_error: Optional[Exception] = None

        # Try providers in order
        for provider in self.providers:
            try:
                breaker = self.circuit_breakers[provider.name]

                # Get model name for this tier
                model_name = provider.models.get(
                    model_tier, provider.models.get("default", "")
                )

                if not model_name:
                    logger.warning(
                        f"No {model_tier} model configured for {provider.name}"
                    )
                    continue

                # Check context limit and truncate if needed
                context_limit = provider.context_limit
                prompt_tokens = self.context_strategy.estimate_tokens(prompt)
                available_context = context_limit - 4096  # Reserve for output

                effective_prompt = prompt
                truncated = False
                original_tokens = prompt_tokens

                if prompt_tokens > available_context:
                    effective_prompt = self.context_strategy.truncate(
                        prompt, available_context
                    )
                    truncated = True
                    logger.info(
                        f"Truncated prompt from {prompt_tokens} to "
                        f"{available_context} tokens for {provider.name}"
                    )

                # Build LiteLLM model string
                litellm_model = self._build_litellm_model(provider, model_name)

                # Execute with circuit breaker
                def llm_call() -> LLMResponse:
                    start_time = time.time()

                    # Get API key if needed
                    api_key = None
                    if provider.api_key_env:
                        api_key = os.getenv(provider.api_key_env, "")

                    response = completion(
                        model=litellm_model,
                        messages=[{"role": "user", "content": effective_prompt}],
                        api_key=api_key,
                        api_base=provider.base_url,
                        temperature=temperature,
                    )

                    latency_ms = (time.time() - start_time) * 1000

                    return LLMResponse(
                        content=response.choices[0].message.content or "",
                        model=model_name,
                        provider=provider.name,
                        tokens_used=response.usage.total_tokens if response.usage else 0,
                        latency_ms=latency_ms,
                        truncated=truncated,
                        original_tokens=original_tokens,
                    )

                return breaker.call(llm_call)

            except CircuitOpenError as e:
                logger.warning(f"Circuit breaker open for {provider.name}: {e}")
                last_error = e
                continue
            except Exception as e:
                logger.warning(f"Provider {provider.name} failed: {e}")
                last_error = e
                continue

        raise RuntimeError(
            f"No available LLM provider could handle request. Last error: {last_error}"
        )

    def generate_with_model(
        self,
        prompt: str,
        model: str,
        provider_name: Optional[str] = None,
        temperature: float = 0.3,
    ) -> LLMResponse:
        """Generate response with specific model.

        DOCGEN:
        Purpose: Generate response using a specific model instead of severity-based selection
        Usage: response = manager.generate_with_model(prompt, "gpt-4o", "openai")
        Context: Used when caller wants control over model selection
        Dependencies: litellm, circuit_breakers
        Returns: LLMResponse with generated content

        Args:
            prompt: Prompt text for generation
            model: Specific model name to use
            provider_name: Optional provider name (auto-detected if not specified)
            temperature: Generation temperature (default 0.3)

        Returns:
            LLMResponse with generated content

        Raises:
            RuntimeError: If provider not found or request fails
        """
        if not LITELLM_AVAILABLE:
            raise RuntimeError(
                "litellm is not installed. Install with: pip install litellm"
            )

        # Find provider for this model
        provider = None
        if provider_name:
            for p in self.providers:
                if p.name == provider_name:
                    provider = p
                    break
        else:
            # Try to find provider that has this model
            for p in self.providers:
                if model in p.models.values():
                    provider = p
                    break

        if not provider:
            # Use first available provider
            if self.providers:
                provider = self.providers[0]
            else:
                raise RuntimeError("No providers available")

        breaker = self.circuit_breakers[provider.name]

        # Check context limit
        context_limit = provider.context_limit
        prompt_tokens = self.context_strategy.estimate_tokens(prompt)
        available_context = context_limit - 4096

        effective_prompt = prompt
        truncated = False
        original_tokens = prompt_tokens

        if prompt_tokens > available_context:
            effective_prompt = self.context_strategy.truncate(prompt, available_context)
            truncated = True

        litellm_model = self._build_litellm_model(provider, model)

        def llm_call() -> LLMResponse:
            start_time = time.time()

            api_key = None
            if provider.api_key_env:
                api_key = os.getenv(provider.api_key_env, "")

            response = completion(
                model=litellm_model,
                messages=[{"role": "user", "content": effective_prompt}],
                api_key=api_key,
                api_base=provider.base_url,
                temperature=temperature,
            )

            latency_ms = (time.time() - start_time) * 1000

            return LLMResponse(
                content=response.choices[0].message.content or "",
                model=model,
                provider=provider.name,
                tokens_used=response.usage.total_tokens if response.usage else 0,
                latency_ms=latency_ms,
                truncated=truncated,
                original_tokens=original_tokens,
            )

        return breaker.call(llm_call)

    def _build_litellm_model(self, provider: ProviderConfig, model: str) -> str:
        """Build LiteLLM model string for provider.

        DOCGEN:
        Purpose: Construct proper model string for LiteLLM based on provider type
        Usage: model_str = self._build_litellm_model(provider, "gpt-4o")
        Context: Internal method for LiteLLM model string construction
        Dependencies: None
        Returns: LiteLLM-compatible model string

        Args:
            provider: Provider configuration
            model: Model name

        Returns:
            LiteLLM model string
        """
        provider_type = provider.type

        # Map provider types to LiteLLM prefixes
        if provider_type == "ollama":
            return f"ollama/{model}"
        elif provider_type == "openai":
            # OpenAI models don't need prefix in LiteLLM
            return model
        elif provider_type == "anthropic":
            return f"anthropic/{model}"
        elif provider_type == "azure":
            return f"azure/{model}"
        else:
            # For custom providers, use openai-compatible format
            return f"openai/{model}"

    def get_available_providers(self) -> List[Dict[str, Any]]:
        """Get list of available providers with their status.

        DOCGEN:
        Purpose: Return list of available providers for monitoring
        Usage: providers = manager.get_available_providers()
        Context: Used by health checks and monitoring
        Dependencies: None
        Returns: List of provider info dictionaries

        Returns:
            List of provider dictionaries with name, type, models, and circuit state
        """
        result = []
        for provider in self.providers:
            breaker = self.circuit_breakers.get(provider.name)
            result.append(
                {
                    "name": provider.name,
                    "type": provider.type,
                    "models": provider.models,
                    "context_limit": provider.context_limit,
                    "circuit_state": breaker.get_state() if breaker else None,
                }
            )
        return result

    def reset_circuit_breaker(self, provider_name: str) -> bool:
        """Reset circuit breaker for a specific provider.

        DOCGEN:
        Purpose: Manually reset circuit breaker after fixing issue
        Usage: manager.reset_circuit_breaker("ollama")
        Context: Administrative method for recovery
        Dependencies: CircuitBreaker
        Returns: True if reset successful, False if provider not found

        Args:
            provider_name: Name of provider to reset

        Returns:
            True if reset, False if not found
        """
        if provider_name in self.circuit_breakers:
            self.circuit_breakers[provider_name].reset()
            return True
        return False

    def get_stats(self) -> Dict[str, Any]:
        """Get provider manager statistics.

        DOCGEN:
        Purpose: Return aggregate statistics for monitoring
        Usage: stats = manager.get_stats()
        Context: Used by telemetry and dashboards
        Dependencies: None
        Returns: Dictionary with provider and circuit breaker stats

        Returns:
            Statistics dictionary
        """
        return {
            "providers_available": len(self.providers),
            "provider_names": [p.name for p in self.providers],
            "circuit_breakers": {
                name: breaker.get_state()
                for name, breaker in self.circuit_breakers.items()
            },
        }
