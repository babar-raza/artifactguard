"""Tests for Circuit Breaker pattern implementation.

Comprehensive test suite for CircuitBreaker including state transitions,
timeout handling, and recovery behavior.

DOCGEN:
Purpose: Test suite for CircuitBreaker implementation
Usage: pytest tests/llm/test_circuit_breaker.py -v
Context: Tests for src/llm/circuit_breaker.py
Dependencies: pytest, time, threading
Returns: Test results via pytest
"""

import time
import pytest
import threading
from concurrent.futures import TimeoutError as FuturesTimeoutError

from src.llm.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
    CircuitOpenError,
)


@pytest.fixture
def default_config() -> CircuitBreakerConfig:
    """Create default circuit breaker config for testing.

    DOCGEN:
    Purpose: Provide default test configuration
    Usage: Automatic pytest fixture
    Context: Used by most tests requiring config
    Dependencies: CircuitBreakerConfig
    Returns: CircuitBreakerConfig with fast timeouts for testing
    """
    return CircuitBreakerConfig(
        failure_threshold=3,
        success_threshold=2,
        reset_timeout_seconds=1,
        timeout_seconds=2,
    )


@pytest.fixture
def breaker(default_config: CircuitBreakerConfig) -> CircuitBreaker:
    """Create circuit breaker instance for testing.

    DOCGEN:
    Purpose: Provide CircuitBreaker instance for tests
    Usage: Automatic pytest fixture
    Context: Used by tests requiring breaker instance
    Dependencies: default_config fixture
    Returns: CircuitBreaker with test configuration
    """
    return CircuitBreaker(name="test_provider", config=default_config)


class TestCircuitBreakerInit:
    """Test suite for CircuitBreaker initialization.

    DOCGEN:
    Purpose: Test CircuitBreaker constructor and initial state
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerInit
    Context: Tests for __init__ and initial values
    Dependencies: pytest, CircuitBreaker
    Returns: Test results
    """

    def test_init_default_state(self, breaker: CircuitBreaker):
        """Test circuit breaker starts in closed state."""
        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0
        assert breaker.success_count == 0
        assert breaker.last_failure_time is None

    def test_init_with_name(self, default_config: CircuitBreakerConfig):
        """Test circuit breaker stores name correctly."""
        breaker = CircuitBreaker(name="ollama_provider", config=default_config)
        assert breaker.name == "ollama_provider"

    def test_init_with_config(self, default_config: CircuitBreakerConfig):
        """Test circuit breaker stores config correctly."""
        breaker = CircuitBreaker(name="test", config=default_config)
        assert breaker.config.failure_threshold == 3
        assert breaker.config.success_threshold == 2
        assert breaker.config.reset_timeout_seconds == 1
        assert breaker.config.timeout_seconds == 2


class TestCircuitBreakerClosedState:
    """Test suite for CLOSED state behavior.

    DOCGEN:
    Purpose: Test normal operation in closed state
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerClosedState
    Context: Tests for successful calls and failure counting
    Dependencies: pytest, CircuitBreaker
    Returns: Test results
    """

    def test_successful_call(self, breaker: CircuitBreaker):
        """Test successful function call in closed state."""
        def success_func():
            return "success"

        result = breaker.call(success_func)

        assert result == "success"
        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0

    def test_successful_call_with_args(self, breaker: CircuitBreaker):
        """Test successful call with arguments."""
        def add_func(a, b):
            return a + b

        result = breaker.call(add_func, 2, 3)

        assert result == 5

    def test_successful_call_with_kwargs(self, breaker: CircuitBreaker):
        """Test successful call with keyword arguments."""
        def greet_func(name, greeting="Hello"):
            return f"{greeting}, {name}!"

        result = breaker.call(greet_func, "World", greeting="Hi")

        assert result == "Hi, World!"

    def test_failure_increments_count(self, breaker: CircuitBreaker):
        """Test failure increments failure count."""
        def failing_func():
            raise RuntimeError("Test failure")

        with pytest.raises(RuntimeError):
            breaker.call(failing_func)

        assert breaker.failure_count == 1
        assert breaker.state == CircuitState.CLOSED

    def test_success_resets_failure_count(self, breaker: CircuitBreaker):
        """Test success resets failure count to zero."""
        def failing_func():
            raise RuntimeError("Test failure")

        def success_func():
            return "success"

        # Two failures
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        assert breaker.failure_count == 2

        # One success resets count
        breaker.call(success_func)

        assert breaker.failure_count == 0
        assert breaker.state == CircuitState.CLOSED


class TestCircuitBreakerOpensAfterThreshold:
    """Test suite for circuit opening after failure threshold.

    DOCGEN:
    Purpose: Test transition to OPEN state after threshold failures
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerOpensAfterThreshold
    Context: Tests for opening behavior
    Dependencies: pytest, CircuitBreaker
    Returns: Test results
    """

    def test_opens_after_threshold(self, breaker: CircuitBreaker):
        """Test circuit opens after reaching failure threshold."""
        def failing_func():
            raise RuntimeError("LLM down")

        # Fail 3 times (threshold)
        for i in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        # Circuit should be open
        assert breaker.state == CircuitState.OPEN
        assert breaker.failure_count == 3

    def test_rejects_when_open(self, breaker: CircuitBreaker):
        """Test circuit rejects calls when open."""
        def failing_func():
            raise RuntimeError("LLM down")

        def success_func():
            return "success"

        # Open the circuit
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        assert breaker.state == CircuitState.OPEN

        # Next call should fail immediately with CircuitOpenError
        with pytest.raises(CircuitOpenError) as exc_info:
            breaker.call(success_func)

        assert "OPEN" in str(exc_info.value)
        assert "Retry in" in str(exc_info.value)

    def test_records_last_failure_time(self, breaker: CircuitBreaker):
        """Test last failure time is recorded."""
        def failing_func():
            raise RuntimeError("Test failure")

        before = time.time()

        with pytest.raises(RuntimeError):
            breaker.call(failing_func)

        after = time.time()

        assert breaker.last_failure_time is not None
        assert before <= breaker.last_failure_time <= after


class TestCircuitBreakerRecovery:
    """Test suite for circuit recovery (half-open to closed).

    DOCGEN:
    Purpose: Test half-open state and recovery behavior
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerRecovery
    Context: Tests for recovery transitions
    Dependencies: pytest, time, CircuitBreaker
    Returns: Test results
    """

    def test_transitions_to_half_open(self, default_config: CircuitBreakerConfig):
        """Test circuit transitions to half-open after timeout."""
        # Use very short timeout for testing
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            reset_timeout_seconds=1,
            timeout_seconds=2,
        )
        breaker = CircuitBreaker(name="test", config=config)

        def failing_func():
            raise RuntimeError("Fail")

        def success_func():
            return "OK"

        # Open circuit
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        assert breaker.state == CircuitState.OPEN

        # Wait for reset timeout
        time.sleep(1.1)

        # Next call should transition to half-open and succeed
        result = breaker.call(success_func)
        assert result == "OK"
        assert breaker.state == CircuitState.HALF_OPEN

    def test_closes_after_success_threshold(self, default_config: CircuitBreakerConfig):
        """Test circuit closes after success threshold in half-open."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            reset_timeout_seconds=1,
            timeout_seconds=2,
        )
        breaker = CircuitBreaker(name="test", config=config)

        def failing_func():
            raise RuntimeError("Fail")

        def success_func():
            return "OK"

        # Open circuit
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        assert breaker.state == CircuitState.OPEN

        # Wait for reset timeout
        time.sleep(1.1)

        # First success - still half-open
        result = breaker.call(success_func)
        assert result == "OK"
        assert breaker.state == CircuitState.HALF_OPEN

        # Second success - closes circuit
        result = breaker.call(success_func)
        assert result == "OK"
        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0
        assert breaker.success_count == 0

    def test_reopens_on_failure_in_half_open(self, default_config: CircuitBreakerConfig):
        """Test circuit reopens if failure occurs in half-open state."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            reset_timeout_seconds=1,
            timeout_seconds=2,
        )
        breaker = CircuitBreaker(name="test", config=config)

        def failing_func():
            raise RuntimeError("Fail")

        def success_func():
            return "OK"

        # Open circuit
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        assert breaker.state == CircuitState.OPEN

        # Wait for reset timeout
        time.sleep(1.1)

        # First success transitions to half-open
        breaker.call(success_func)
        assert breaker.state == CircuitState.HALF_OPEN

        # Failure returns to open
        with pytest.raises(RuntimeError):
            breaker.call(failing_func)

        assert breaker.state == CircuitState.OPEN


class TestCircuitBreakerTimeout:
    """Test suite for timeout handling.

    DOCGEN:
    Purpose: Test function timeout behavior
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerTimeout
    Context: Tests for timeout enforcement
    Dependencies: pytest, time, CircuitBreaker
    Returns: Test results
    """

    def test_timeout_raises_timeout_error(self):
        """Test slow function raises TimeoutError."""
        config = CircuitBreakerConfig(
            failure_threshold=3,
            success_threshold=2,
            reset_timeout_seconds=60,
            timeout_seconds=1,  # 1 second timeout
        )
        breaker = CircuitBreaker(name="test", config=config)

        def slow_func():
            time.sleep(3)  # Longer than timeout
            return "done"

        with pytest.raises(TimeoutError) as exc_info:
            breaker.call(slow_func)

        assert "timed out" in str(exc_info.value)
        assert breaker.failure_count == 1

    def test_fast_function_succeeds(self):
        """Test fast function completes within timeout."""
        config = CircuitBreakerConfig(
            failure_threshold=3,
            success_threshold=2,
            reset_timeout_seconds=60,
            timeout_seconds=2,
        )
        breaker = CircuitBreaker(name="test", config=config)

        def fast_func():
            time.sleep(0.1)  # Well under timeout
            return "done"

        result = breaker.call(fast_func)

        assert result == "done"
        assert breaker.failure_count == 0


class TestCircuitBreakerManualReset:
    """Test suite for manual reset functionality.

    DOCGEN:
    Purpose: Test manual reset method
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerManualReset
    Context: Tests for reset() method
    Dependencies: pytest, CircuitBreaker
    Returns: Test results
    """

    def test_reset_from_open(self, breaker: CircuitBreaker):
        """Test manual reset from open state."""
        def failing_func():
            raise RuntimeError("Fail")

        # Open circuit
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        assert breaker.state == CircuitState.OPEN

        # Manual reset
        breaker.reset()

        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0
        assert breaker.success_count == 0
        assert breaker.last_failure_time is None

    def test_reset_allows_new_calls(self, breaker: CircuitBreaker):
        """Test calls work after manual reset."""
        def failing_func():
            raise RuntimeError("Fail")

        def success_func():
            return "OK"

        # Open circuit
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        # Reset
        breaker.reset()

        # Should allow new calls
        result = breaker.call(success_func)
        assert result == "OK"


class TestCircuitBreakerGetState:
    """Test suite for get_state method.

    DOCGEN:
    Purpose: Test state inspection method
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerGetState
    Context: Tests for monitoring interface
    Dependencies: pytest, CircuitBreaker
    Returns: Test results
    """

    def test_get_state_closed(self, breaker: CircuitBreaker):
        """Test get_state returns correct info when closed."""
        state = breaker.get_state()

        assert state["name"] == "test_provider"
        assert state["state"] == "closed"
        assert state["failure_count"] == 0
        assert state["success_count"] == 0
        assert state["last_failure_time"] is None
        assert "config" in state

    def test_get_state_open(self, breaker: CircuitBreaker):
        """Test get_state returns correct info when open."""
        def failing_func():
            raise RuntimeError("Fail")

        # Open circuit
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        state = breaker.get_state()

        assert state["state"] == "open"
        assert state["failure_count"] == 3
        assert state["last_failure_time"] is not None

    def test_get_state_includes_config(self, breaker: CircuitBreaker):
        """Test get_state includes config values."""
        state = breaker.get_state()

        assert state["config"]["failure_threshold"] == 3
        assert state["config"]["success_threshold"] == 2
        assert state["config"]["reset_timeout_seconds"] == 1
        assert state["config"]["timeout_seconds"] == 2


class TestCircuitBreakerThreadSafety:
    """Test suite for thread safety.

    DOCGEN:
    Purpose: Test circuit breaker works correctly with concurrent calls
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerThreadSafety
    Context: Tests for concurrent access
    Dependencies: pytest, threading, CircuitBreaker
    Returns: Test results
    """

    def test_concurrent_calls(self, default_config: CircuitBreakerConfig):
        """Test circuit breaker handles concurrent calls."""
        breaker = CircuitBreaker(name="test", config=default_config)
        results = []
        errors = []

        def success_func():
            time.sleep(0.05)  # Simulate some work
            return "OK"

        def worker():
            try:
                result = breaker.call(success_func)
                results.append(result)
            except Exception as e:
                errors.append(e)

        # Start multiple threads
        threads = [threading.Thread(target=worker) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All should succeed
        assert len(results) == 10
        assert len(errors) == 0
        assert all(r == "OK" for r in results)

    def test_concurrent_failures(self, default_config: CircuitBreakerConfig):
        """Test circuit breaker handles concurrent failures correctly."""
        config = CircuitBreakerConfig(
            failure_threshold=5,
            success_threshold=2,
            reset_timeout_seconds=60,
            timeout_seconds=2,
        )
        breaker = CircuitBreaker(name="test", config=config)
        results = []
        errors = []

        def failing_func():
            time.sleep(0.02)
            raise RuntimeError("Fail")

        def worker():
            try:
                breaker.call(failing_func)
            except RuntimeError:
                errors.append("runtime_error")
            except CircuitOpenError:
                errors.append("circuit_open")

        # Start multiple threads that will fail
        threads = [threading.Thread(target=worker) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Should have mix of runtime errors and circuit open errors
        assert len(errors) == 10
        assert "runtime_error" in errors
        # Once circuit opens, remaining calls should get CircuitOpenError
        # Due to race conditions, we can't predict exact counts
        assert breaker.state == CircuitState.OPEN


class TestCircuitBreakerConfig:
    """Test suite for CircuitBreakerConfig.

    DOCGEN:
    Purpose: Test configuration dataclass
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitBreakerConfig
    Context: Tests for config defaults and values
    Dependencies: pytest, CircuitBreakerConfig
    Returns: Test results
    """

    def test_default_values(self):
        """Test config has sensible defaults."""
        config = CircuitBreakerConfig()

        assert config.failure_threshold == 5
        assert config.success_threshold == 2
        assert config.reset_timeout_seconds == 60
        assert config.timeout_seconds == 30

    def test_custom_values(self):
        """Test config accepts custom values."""
        config = CircuitBreakerConfig(
            failure_threshold=10,
            success_threshold=3,
            reset_timeout_seconds=120,
            timeout_seconds=60,
        )

        assert config.failure_threshold == 10
        assert config.success_threshold == 3
        assert config.reset_timeout_seconds == 120
        assert config.timeout_seconds == 60


class TestCircuitOpenError:
    """Test suite for CircuitOpenError exception.

    DOCGEN:
    Purpose: Test custom exception
    Usage: pytest tests/llm/test_circuit_breaker.py::TestCircuitOpenError
    Context: Tests for exception behavior
    Dependencies: pytest, CircuitOpenError
    Returns: Test results
    """

    def test_circuit_open_error_message(self):
        """Test CircuitOpenError stores message correctly."""
        error = CircuitOpenError("Test circuit is open")
        assert str(error) == "Test circuit is open"

    def test_circuit_open_error_inheritance(self):
        """Test CircuitOpenError is an Exception."""
        error = CircuitOpenError("Test")
        assert isinstance(error, Exception)

    def test_circuit_open_error_raised(self, breaker: CircuitBreaker):
        """Test CircuitOpenError is raised when circuit is open."""
        def failing_func():
            raise RuntimeError("Fail")

        # Open circuit
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(failing_func)

        # Should raise CircuitOpenError
        with pytest.raises(CircuitOpenError):
            breaker.call(failing_func)
