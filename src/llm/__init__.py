"""LLM Provider Abstraction Layer using LiteLLM.

This module provides a unified interface for multiple LLM providers with automatic
fallback, smart context truncation, and circuit breaker pattern for resilience.

DOCGEN:
Purpose: Unified LLM provider interface with fallback and resilience patterns
Usage: from src.llm import LLMProviderManager, CircuitBreaker
Context: Core AI integration layer supporting Ollama, OpenAI, Claude, and custom providers
Dependencies: litellm, requests
Returns: LLMProviderManager, ContextAdapter, CircuitBreaker classes
"""

from src.llm.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitOpenError,
    CircuitState,
)
from src.llm.provider_manager import (
    ContextAdapter,
    LLMProviderManager,
    LLMResponse,
)

__all__ = [
    "LLMProviderManager",
    "LLMResponse",
    "ContextAdapter",
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitState",
    "CircuitOpenError",
]
