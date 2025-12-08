"""Prometheus metrics exporter for auto-fix system.

DOCGEN:LLM-FIRST
Purpose: Export auto-fix metrics in Prometheus format for scraping
Usage: from src.prometheus_exporter import MetricsCollector; MetricsCollector.record_fix_attempt(...)
Context: Production observability component for monitoring auto-fix health
Dependencies: prometheus_client, flask, threading
Returns: MetricsCollector class with static recording methods
"""

import logging
import threading
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Track if prometheus_client is available
PROMETHEUS_AVAILABLE = False

try:
    from prometheus_client import (
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
        CONTENT_TYPE_LATEST
    )
    PROMETHEUS_AVAILABLE = True
except ImportError:
    logger.warning("prometheus_client not installed, metrics will be no-op")
    # Create stub classes for when prometheus_client is not installed
    class Counter:
        def __init__(self, *args, **kwargs):
            pass
        def labels(self, **kwargs):
            return self
        def inc(self, amount=1):
            pass
    class Histogram:
        def __init__(self, *args, **kwargs):
            pass
        def labels(self, **kwargs):
            return self
        def observe(self, amount):
            pass
    class Gauge:
        def __init__(self, *args, **kwargs):
            pass
        def set(self, value):
            pass
        def inc(self, amount=1):
            pass
        def dec(self, amount=1):
            pass
    class CollectorRegistry:
        pass
    def generate_latest(registry=None):
        return b''
    CONTENT_TYPE_LATEST = 'text/plain'


# Create a custom registry
registry = CollectorRegistry() if PROMETHEUS_AVAILABLE else None

# Define metrics with registry
if PROMETHEUS_AVAILABLE:
    # Fix attempt counters
    fix_attempts_total = Counter(
        'autofix_attempts_total',
        'Total number of fix attempts',
        ['severity', 'outcome', 'violation_type'],
        registry=registry
    )

    # Fix duration histogram
    fix_duration_seconds = Histogram(
        'autofix_duration_seconds',
        'Duration of fix attempts in seconds',
        ['severity'],
        buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, float('inf')),
        registry=registry
    )

    # Confidence score histogram
    confidence_score = Histogram(
        'autofix_confidence_score',
        'Confidence scores for generated fixes',
        buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
        registry=registry
    )

    # Queue size gauge
    queue_size = Gauge(
        'autofix_queue_size',
        'Current number of items in the fix queue',
        registry=registry
    )

    # Active fixes gauge
    active_fixes = Gauge(
        'autofix_active_fixes',
        'Number of fixes currently being processed',
        registry=registry
    )

    # Rollback counter
    rollback_total = Counter(
        'autofix_rollback_total',
        'Total number of fixes that were rolled back',
        ['reason'],
        registry=registry
    )

    # LLM call metrics
    llm_calls_total = Counter(
        'autofix_llm_calls_total',
        'Total LLM API calls',
        ['model', 'outcome'],
        registry=registry
    )

    llm_call_duration = Histogram(
        'autofix_llm_call_duration_seconds',
        'Duration of LLM API calls',
        ['model'],
        buckets=(0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, float('inf')),
        registry=registry
    )

    # Validation metrics
    validation_total = Counter(
        'autofix_validation_total',
        'Total validation checks performed',
        ['check_type', 'outcome'],
        registry=registry
    )

    # Learning metrics
    learning_outcomes = Counter(
        'autofix_learning_outcomes_total',
        'Learning system outcome tracking',
        ['template', 'outcome'],
        registry=registry
    )
else:
    # Stub metrics when prometheus_client not installed
    fix_attempts_total = Counter()
    fix_duration_seconds = Histogram()
    confidence_score = Histogram()
    queue_size = Gauge()
    active_fixes = Gauge()
    rollback_total = Counter()
    llm_calls_total = Counter()
    llm_call_duration = Histogram()
    validation_total = Counter()
    learning_outcomes = Counter()


class MetricsCollector:
    """Collect and record metrics for Prometheus scraping.

    DOCGEN:LLM-FIRST
    Purpose: Central class for recording all auto-fix metrics
    Usage: MetricsCollector.record_fix_attempt(severity=3, success=True, duration=2.5, ...)
    Context: Used throughout auto-fix system to record observability data
    Dependencies: prometheus_client metrics
    Returns: Static methods for recording metrics

    All methods are static and can be called without instantiation.
    Metrics are thread-safe and can be called from any context.
    """

    @staticmethod
    def record_fix_attempt(
        severity: int,
        success: bool,
        duration: float,
        violation_type: str = "unknown"
    ) -> None:
        """Record a fix attempt.

        DOCGEN:LLM-FIRST
        Purpose: Record fix attempt outcome and duration
        Usage: MetricsCollector.record_fix_attempt(severity=3, success=True, duration=2.5)
        Context: Called after each fix attempt completes
        Dependencies: fix_attempts_total, fix_duration_seconds counters
        Returns: None

        Args:
            severity: Severity level (1-7)
            success: Whether the fix was successful
            duration: Duration in seconds
            violation_type: Type of violation being fixed
        """
        outcome = 'success' if success else 'failure'
        fix_attempts_total.labels(
            severity=f'SEV-{severity}',
            outcome=outcome,
            violation_type=violation_type
        ).inc()
        fix_duration_seconds.labels(severity=f'SEV-{severity}').observe(duration)
        logger.debug(f"Recorded fix attempt: SEV-{severity}, {outcome}, {duration:.2f}s")

    @staticmethod
    def record_confidence(score: float) -> None:
        """Record confidence score for a fix.

        DOCGEN:LLM-FIRST
        Purpose: Track confidence score distribution
        Usage: MetricsCollector.record_confidence(0.85)
        Context: Called when LLM provides confidence for generated fix
        Dependencies: confidence_score histogram
        Returns: None

        Args:
            score: Confidence score between 0.0 and 1.0
        """
        confidence_score.observe(score)
        logger.debug(f"Recorded confidence: {score:.2f}")

    @staticmethod
    def update_queue_size(size: int) -> None:
        """Update current queue size.

        DOCGEN:LLM-FIRST
        Purpose: Track queue depth for capacity monitoring
        Usage: MetricsCollector.update_queue_size(10)
        Context: Called when queue size changes
        Dependencies: queue_size gauge
        Returns: None

        Args:
            size: Current number of items in queue
        """
        queue_size.set(size)
        logger.debug(f"Updated queue size: {size}")

    @staticmethod
    def update_active_fixes(count: int) -> None:
        """Update number of active fixes.

        DOCGEN:LLM-FIRST
        Purpose: Track concurrent fix operations
        Usage: MetricsCollector.update_active_fixes(2)
        Context: Called when fix processing starts/completes
        Dependencies: active_fixes gauge
        Returns: None

        Args:
            count: Current number of active fixes
        """
        active_fixes.set(count)

    @staticmethod
    def increment_active_fixes() -> None:
        """Increment active fixes counter.

        DOCGEN:LLM-FIRST
        Purpose: Convenience method to increment active fix count
        Usage: MetricsCollector.increment_active_fixes()
        Context: Called when starting a new fix operation
        Dependencies: active_fixes gauge
        Returns: None
        """
        active_fixes.inc()

    @staticmethod
    def decrement_active_fixes() -> None:
        """Decrement active fixes counter.

        DOCGEN:LLM-FIRST
        Purpose: Convenience method to decrement active fix count
        Usage: MetricsCollector.decrement_active_fixes()
        Context: Called when completing a fix operation
        Dependencies: active_fixes gauge
        Returns: None
        """
        active_fixes.dec()

    @staticmethod
    def record_rollback(reason: str) -> None:
        """Record a fix rollback.

        DOCGEN:LLM-FIRST
        Purpose: Track rollback frequency and reasons
        Usage: MetricsCollector.record_rollback('test_failure')
        Context: Called when a fix is rolled back
        Dependencies: rollback_total counter
        Returns: None

        Args:
            reason: Reason for rollback (e.g., 'test_failure', 'validation_failed')
        """
        rollback_total.labels(reason=reason).inc()
        logger.debug(f"Recorded rollback: {reason}")

    @staticmethod
    def record_llm_call(
        model: str,
        success: bool,
        duration: float
    ) -> None:
        """Record an LLM API call.

        DOCGEN:LLM-FIRST
        Purpose: Track LLM API usage and latency
        Usage: MetricsCollector.record_llm_call('qwen2.5-coder:7b', True, 5.2)
        Context: Called after each LLM API call
        Dependencies: llm_calls_total, llm_call_duration metrics
        Returns: None

        Args:
            model: Model identifier
            success: Whether call was successful
            duration: Duration in seconds
        """
        outcome = 'success' if success else 'failure'
        llm_calls_total.labels(model=model, outcome=outcome).inc()
        llm_call_duration.labels(model=model).observe(duration)
        logger.debug(f"Recorded LLM call: {model}, {outcome}, {duration:.2f}s")

    @staticmethod
    def record_validation(check_type: str, passed: bool) -> None:
        """Record a validation check.

        DOCGEN:LLM-FIRST
        Purpose: Track validation check outcomes
        Usage: MetricsCollector.record_validation('syntax', True)
        Context: Called during PatchGuard validation
        Dependencies: validation_total counter
        Returns: None

        Args:
            check_type: Type of validation (e.g., 'syntax', 'imports', 'secrets')
            passed: Whether validation passed
        """
        outcome = 'pass' if passed else 'fail'
        validation_total.labels(check_type=check_type, outcome=outcome).inc()

    @staticmethod
    def record_learning_outcome(template: str, success: bool) -> None:
        """Record learning system outcome.

        DOCGEN:LLM-FIRST
        Purpose: Track template effectiveness for Thompson sampling
        Usage: MetricsCollector.record_learning_outcome('direct', True)
        Context: Called when fix outcome is recorded
        Dependencies: learning_outcomes counter
        Returns: None

        Args:
            template: Template name used
            success: Whether fix was successful
        """
        outcome = 'success' if success else 'failure'
        learning_outcomes.labels(template=template, outcome=outcome).inc()


def get_metrics() -> bytes:
    """Get metrics in Prometheus format.

    DOCGEN:LLM-FIRST
    Purpose: Generate Prometheus exposition format output
    Usage: metrics_bytes = get_metrics()
    Context: Called by /metrics endpoint
    Dependencies: prometheus_client.generate_latest
    Returns: Bytes containing Prometheus metrics

    Returns:
        Prometheus format metrics as bytes
    """
    if PROMETHEUS_AVAILABLE and registry is not None:
        return generate_latest(registry)
    return b'# Prometheus client not installed\n'


def get_content_type() -> str:
    """Get content type for metrics response.

    DOCGEN:LLM-FIRST
    Purpose: Get correct content type for Prometheus scraping
    Usage: content_type = get_content_type()
    Context: Used to set Content-Type header on /metrics endpoint
    Dependencies: prometheus_client.CONTENT_TYPE_LATEST
    Returns: Content type string

    Returns:
        Content type string for metrics response
    """
    return CONTENT_TYPE_LATEST if PROMETHEUS_AVAILABLE else 'text/plain'


class MetricsServer:
    """HTTP server for Prometheus metrics endpoint.

    DOCGEN:LLM-FIRST
    Purpose: Standalone HTTP server for /metrics endpoint
    Usage: server = MetricsServer(port=9090); server.start()
    Context: Run alongside auto-fix daemon for Prometheus scraping
    Dependencies: http.server, threading
    Returns: MetricsServer instance with start/stop methods

    Can be started as a background thread or standalone process.
    """

    def __init__(self, port: int = 9090, host: str = '0.0.0.0'):
        """Initialize metrics server.

        DOCGEN:LLM-FIRST
        Purpose: Configure metrics server
        Usage: server = MetricsServer(port=9090)
        Context: Called during auto-fix daemon startup
        Dependencies: None
        Returns: None

        Args:
            port: Port to listen on (default 9090)
            host: Host to bind to (default 0.0.0.0)
        """
        self.port = port
        self.host = host
        self._server = None
        self._thread = None
        self._running = False

    def start(self, background: bool = True) -> None:
        """Start the metrics server.

        DOCGEN:LLM-FIRST
        Purpose: Start HTTP server for metrics
        Usage: server.start(background=True)
        Context: Called during daemon startup
        Dependencies: http.server, threading
        Returns: None

        Args:
            background: If True, run in background thread
        """
        from http.server import HTTPServer, BaseHTTPRequestHandler

        class MetricsHandler(BaseHTTPRequestHandler):
            """HTTP handler for metrics endpoint."""

            def log_message(self, format, *args):
                """Suppress default logging."""
                pass

            def do_GET(self):
                """Handle GET requests."""
                if self.path == '/metrics':
                    metrics_output = get_metrics()
                    self.send_response(200)
                    self.send_header('Content-Type', get_content_type())
                    self.send_header('Content-Length', len(metrics_output))
                    self.end_headers()
                    self.wfile.write(metrics_output)
                elif self.path == '/health':
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain')
                    self.end_headers()
                    self.wfile.write(b'OK')
                else:
                    self.send_response(404)
                    self.end_headers()

        self._server = HTTPServer((self.host, self.port), MetricsHandler)
        self._running = True

        if background:
            self._thread = threading.Thread(target=self._serve, daemon=True)
            self._thread.start()
            logger.info(f"Metrics server started on {self.host}:{self.port}")
        else:
            logger.info(f"Metrics server running on {self.host}:{self.port}")
            self._serve()

    def _serve(self) -> None:
        """Serve requests until stopped.

        DOCGEN:LLM-FIRST
        Purpose: Internal serve loop
        Usage: Called by start()
        Context: Runs in background thread
        Dependencies: http.server
        Returns: None
        """
        while self._running:
            self._server.handle_request()

    def stop(self) -> None:
        """Stop the metrics server.

        DOCGEN:LLM-FIRST
        Purpose: Gracefully stop metrics server
        Usage: server.stop()
        Context: Called during daemon shutdown
        Dependencies: None
        Returns: None
        """
        self._running = False
        if self._server:
            self._server.shutdown()
            logger.info("Metrics server stopped")


class MetricsContext:
    """Context manager for timing operations.

    DOCGEN:LLM-FIRST
    Purpose: Convenient timing of operations with automatic metric recording
    Usage: with MetricsContext('fix', severity=3) as ctx: ...
    Context: Simplifies timing code for metrics
    Dependencies: time, MetricsCollector
    Returns: MetricsContext instance

    Example:
        with MetricsContext('fix', severity=3) as ctx:
            result = perform_fix()
            ctx.set_success(result.success)
    """

    def __init__(
        self,
        operation: str,
        severity: Optional[int] = None,
        violation_type: str = "unknown"
    ):
        """Initialize context.

        Args:
            operation: Type of operation ('fix', 'llm', 'validation')
            severity: Severity level for fix operations
            violation_type: Type of violation for fix operations
        """
        self.operation = operation
        self.severity = severity
        self.violation_type = violation_type
        self._start_time = None
        self._success = True

    def __enter__(self) -> 'MetricsContext':
        """Start timing.

        Returns:
            Self for chaining
        """
        self._start_time = time.time()
        if self.operation == 'fix':
            MetricsCollector.increment_active_fixes()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Stop timing and record metrics.

        Args:
            exc_type: Exception type if raised
            exc_val: Exception value if raised
            exc_tb: Exception traceback if raised
        """
        duration = time.time() - self._start_time
        success = self._success and exc_type is None

        if self.operation == 'fix':
            MetricsCollector.decrement_active_fixes()
            if self.severity is not None:
                MetricsCollector.record_fix_attempt(
                    severity=self.severity,
                    success=success,
                    duration=duration,
                    violation_type=self.violation_type
                )

    def set_success(self, success: bool) -> None:
        """Set success state.

        Args:
            success: Whether operation was successful
        """
        self._success = success


def get_summary_stats() -> Dict[str, Any]:
    """Get summary statistics from metrics.

    DOCGEN:LLM-FIRST
    Purpose: Get aggregate statistics for dashboard
    Usage: stats = get_summary_stats()
    Context: Called by dashboard API endpoints
    Dependencies: MetricsCollector
    Returns: Dictionary with summary statistics

    Returns:
        Dictionary containing metric summaries
    """
    # This is a simplified version - in production, you'd query the actual metrics
    return {
        'prometheus_available': PROMETHEUS_AVAILABLE,
        'metrics_endpoint': '/metrics',
        'description': 'Use /metrics endpoint for Prometheus scraping'
    }


# Convenience function to check if metrics are available
def is_available() -> bool:
    """Check if Prometheus metrics are available.

    DOCGEN:LLM-FIRST
    Purpose: Check if prometheus_client is installed
    Usage: if is_available(): MetricsCollector.record_fix_attempt(...)
    Context: Used to conditionally record metrics
    Dependencies: prometheus_client
    Returns: True if prometheus_client is available

    Returns:
        True if prometheus_client is installed
    """
    return PROMETHEUS_AVAILABLE
