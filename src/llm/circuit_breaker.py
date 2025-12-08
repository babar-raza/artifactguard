"""Circuit breaker pattern for LLM provider resilience.

Implements the circuit breaker pattern to prevent cascading failures when
LLM providers are down or experiencing issues. Provides fail-fast behavior
after repeated failures and automatic recovery testing.

DOCGEN:
Purpose: Implement circuit breaker pattern for LLM provider resilience
Usage: breaker = CircuitBreaker("ollama", config); result = breaker.call(llm_func)
Context: Wraps LLM calls to prevent infinite retries and cascading failures
Dependencies: time, enum, dataclasses, typing, logging, threading, concurrent.futures
Returns: CircuitBreaker instance with call() method for protected execution
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """Circuit breaker states.

    DOCGEN:
    Purpose: Define the three states of a circuit breaker
    Usage: state = CircuitState.CLOSED
    Context: Used by CircuitBreaker to track current state
    Dependencies: enum.Enum
    Returns: Enum value representing circuit state
    """

    CLOSED = "closed"  # Normal operation - requests flow through
    OPEN = "open"  # Failing - reject requests immediately
    HALF_OPEN = "half_open"  # Testing recovery - allow limited requests


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker behavior.

    DOCGEN:
    Purpose: Define circuit breaker thresholds and timeouts
    Usage: config = CircuitBreakerConfig(failure_threshold=5, timeout_seconds=30)
    Context: Passed to CircuitBreaker constructor to customize behavior
    Dependencies: dataclasses
    Returns: Configuration dataclass with tuning parameters
    """

    failure_threshold: int = 5  # Open circuit after N consecutive failures
    success_threshold: int = 2  # Close circuit after N successes in half-open
    reset_timeout_seconds: int = 60  # Time before attempting recovery
    timeout_seconds: int = 30  # Individual request timeout


class CircuitOpenError(Exception):
    """Raised when circuit breaker is open and rejecting requests.

    DOCGEN:
    Purpose: Signal that circuit breaker is preventing requests
    Usage: raise CircuitOpenError("Circuit open, retry in 45s")
    Context: Caught by callers to handle open circuit gracefully
    Dependencies: Exception
    Returns: Exception instance with retry information
    """

    pass


@dataclass
class CircuitBreaker:
    """Circuit breaker for LLM provider calls with cross-platform timeout support.

    Implements the circuit breaker pattern with three states:
    - CLOSED: Normal operation, requests flow through
    - OPEN: Too many failures, reject requests immediately
    - HALF_OPEN: Testing recovery, allow limited requests

    Uses threading for cross-platform timeout support (works on Windows and Unix).

    DOCGEN:
    Purpose: Protect LLM calls with circuit breaker pattern and timeout
    Usage: breaker = CircuitBreaker("ollama", config); result = breaker.call(func)
    Context: Wraps LLM provider calls to prevent cascading failures
    Dependencies: threading, concurrent.futures, time, logging
    Returns: CircuitBreaker instance with call() method
    """

    name: str
    config: CircuitBreakerConfig
    state: CircuitState = field(default=CircuitState.CLOSED)
    failure_count: int = field(default=0)
    success_count: int = field(default=0)
    last_failure_time: Optional[float] = field(default=None)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def call(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Execute function with circuit breaker protection.

        DOCGEN:
        Purpose: Execute function with circuit breaker protection and timeout
        Usage: result = breaker.call(llm_generate, prompt="Fix this code")
        Context: Main entry point for protected LLM calls
        Dependencies: concurrent.futures.ThreadPoolExecutor
        Returns: Function result if successful

        Args:
            func: Function to execute
            *args: Positional arguments for function
            **kwargs: Keyword arguments for function

        Returns:
            Function result

        Raises:
            CircuitOpenError: If circuit is open
            TimeoutError: If call exceeds timeout
            Exception: If function raises exception
        """
        with self._lock:
            # Check circuit state
            if self.state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    logger.info(
                        f"Circuit breaker {self.name} attempting reset (half-open)"
                    )
                    self.state = CircuitState.HALF_OPEN
                    self.success_count = 0
                else:
                    elapsed = int(time.time() - (self.last_failure_time or 0))
                    wait_time = max(0, self.config.reset_timeout_seconds - elapsed)
                    raise CircuitOpenError(
                        f"Circuit breaker {self.name} is OPEN. Retry in {wait_time}s."
                    )

        # Execute function with timeout using threading (cross-platform)
        try:
            result = self._execute_with_timeout(func, *args, **kwargs)
            self._on_success()
            return result

        except FuturesTimeoutError:
            self._on_failure()
            raise TimeoutError(
                f"LLM call to {self.name} timed out after "
                f"{self.config.timeout_seconds}s"
            )
        except CircuitOpenError:
            # Re-raise circuit open errors without recording failure
            raise
        except Exception:
            self._on_failure()
            raise

    def _execute_with_timeout(
        self, func: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        """Execute function with timeout using thread pool.

        DOCGEN:
        Purpose: Execute function with cross-platform timeout support
        Usage: result = self._execute_with_timeout(func, arg1, kwarg=value)
        Context: Internal method for timeout handling on all platforms
        Dependencies: concurrent.futures.ThreadPoolExecutor
        Returns: Function result or raises TimeoutError

        Args:
            func: Function to execute
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Function result

        Raises:
            FuturesTimeoutError: If timeout exceeded
        """
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(func, *args, **kwargs)
            return future.result(timeout=self.config.timeout_seconds)

    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset.

        DOCGEN:
        Purpose: Determine if circuit should transition to half-open state
        Usage: if self._should_attempt_reset(): self.state = CircuitState.HALF_OPEN
        Context: Called when circuit is OPEN to check for recovery opportunity
        Dependencies: time
        Returns: True if reset should be attempted, False otherwise
        """
        if self.last_failure_time is None:
            return True
        elapsed = time.time() - self.last_failure_time
        return elapsed >= self.config.reset_timeout_seconds

    def _on_success(self) -> None:
        """Handle successful call - update state accordingly.

        DOCGEN:
        Purpose: Update circuit breaker state after successful call
        Usage: Called internally after successful function execution
        Context: Manages state transitions for recovery
        Dependencies: None
        Returns: None (updates internal state)
        """
        with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                self.success_count += 1
                if self.success_count >= self.config.success_threshold:
                    logger.info(f"Circuit breaker {self.name} CLOSED (recovered)")
                    self.state = CircuitState.CLOSED
                    self.failure_count = 0
                    self.success_count = 0
            elif self.state == CircuitState.CLOSED:
                # Reset failure count on success
                self.failure_count = 0

    def _on_failure(self) -> None:
        """Handle failed call - update state and potentially open circuit.

        DOCGEN:
        Purpose: Update circuit breaker state after failed call
        Usage: Called internally after function execution fails
        Context: Manages state transitions to OPEN state
        Dependencies: time, logging
        Returns: None (updates internal state)
        """
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self.state == CircuitState.HALF_OPEN:
                # Any failure in half-open returns to open
                logger.warning(
                    f"Circuit breaker {self.name} failed in HALF_OPEN, "
                    f"returning to OPEN"
                )
                self.state = CircuitState.OPEN
                self.success_count = 0

            elif self.failure_count >= self.config.failure_threshold:
                logger.error(
                    f"Circuit breaker {self.name} OPEN after "
                    f"{self.failure_count} failures. "
                    f"Will retry in {self.config.reset_timeout_seconds}s."
                )
                self.state = CircuitState.OPEN

    def reset(self) -> None:
        """Manually reset circuit breaker to closed state.

        DOCGEN:
        Purpose: Force circuit breaker back to closed state
        Usage: breaker.reset()  # After fixing underlying issue
        Context: Manual intervention to restore normal operation
        Dependencies: None
        Returns: None (resets internal state)
        """
        with self._lock:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.success_count = 0
            self.last_failure_time = None
            logger.info(f"Circuit breaker {self.name} manually reset to CLOSED")

    def get_state(self) -> dict:
        """Get current circuit breaker state for monitoring.

        DOCGEN:
        Purpose: Return current state and metrics for monitoring
        Usage: state = breaker.get_state()
        Context: Used by health checks and monitoring systems
        Dependencies: None
        Returns: Dictionary with state and failure/success counts
        """
        with self._lock:
            return {
                "name": self.name,
                "state": self.state.value,
                "failure_count": self.failure_count,
                "success_count": self.success_count,
                "last_failure_time": self.last_failure_time,
                "config": {
                    "failure_threshold": self.config.failure_threshold,
                    "success_threshold": self.config.success_threshold,
                    "reset_timeout_seconds": self.config.reset_timeout_seconds,
                    "timeout_seconds": self.config.timeout_seconds,
                },
            }
