"""Tests for prometheus metrics exporter.

DOCGEN:LLM-FIRST
Purpose: Test PrometheusExporter functionality for metrics collection and export
Usage: pytest tests/test_prometheus_exporter.py -v
Context: Ensures Prometheus metrics work correctly for observability
Dependencies: pytest, time, threading
Returns: Test results for prometheus exporter scenarios
"""

import time
import threading
import pytest

from src.prometheus_exporter import (
    MetricsCollector,
    MetricsContext,
    MetricsServer,
    get_metrics,
    get_content_type,
    get_summary_stats,
    is_available,
    PROMETHEUS_AVAILABLE
)


class TestPrometheusAvailability:
    """Tests for prometheus availability check."""

    def test_is_available_returns_bool(self):
        """is_available returns boolean."""
        result = is_available()
        assert isinstance(result, bool)

    def test_prometheus_available_flag(self):
        """PROMETHEUS_AVAILABLE is set correctly."""
        assert isinstance(PROMETHEUS_AVAILABLE, bool)


class TestMetricsCollector:
    """Tests for MetricsCollector static methods."""

    def test_record_fix_attempt_success(self):
        """Record successful fix attempt."""
        # Should not raise
        MetricsCollector.record_fix_attempt(
            severity=3,
            success=True,
            duration=2.5,
            violation_type="E302"
        )

    def test_record_fix_attempt_failure(self):
        """Record failed fix attempt."""
        MetricsCollector.record_fix_attempt(
            severity=5,
            success=False,
            duration=1.0,
            violation_type="W503"
        )

    def test_record_fix_attempt_default_violation_type(self):
        """Record fix with default violation type."""
        MetricsCollector.record_fix_attempt(
            severity=2,
            success=True,
            duration=0.5
        )

    def test_record_confidence(self):
        """Record confidence score."""
        MetricsCollector.record_confidence(0.85)
        MetricsCollector.record_confidence(0.0)
        MetricsCollector.record_confidence(1.0)

    def test_update_queue_size(self):
        """Update queue size gauge."""
        MetricsCollector.update_queue_size(10)
        MetricsCollector.update_queue_size(0)
        MetricsCollector.update_queue_size(100)

    def test_update_active_fixes(self):
        """Update active fixes gauge."""
        MetricsCollector.update_active_fixes(0)
        MetricsCollector.update_active_fixes(5)

    def test_increment_active_fixes(self):
        """Increment active fixes counter."""
        MetricsCollector.increment_active_fixes()

    def test_decrement_active_fixes(self):
        """Decrement active fixes counter."""
        MetricsCollector.decrement_active_fixes()

    def test_record_rollback(self):
        """Record fix rollback."""
        MetricsCollector.record_rollback("test_failure")
        MetricsCollector.record_rollback("validation_failed")

    def test_record_llm_call_success(self):
        """Record successful LLM call."""
        MetricsCollector.record_llm_call(
            model="qwen2.5-coder:7b",
            success=True,
            duration=5.0
        )

    def test_record_llm_call_failure(self):
        """Record failed LLM call."""
        MetricsCollector.record_llm_call(
            model="codellama:13b",
            success=False,
            duration=30.0
        )

    def test_record_validation_pass(self):
        """Record validation pass."""
        MetricsCollector.record_validation("syntax", True)
        MetricsCollector.record_validation("imports", True)

    def test_record_validation_fail(self):
        """Record validation failure."""
        MetricsCollector.record_validation("secrets", False)
        MetricsCollector.record_validation("sandbox", False)

    def test_record_learning_outcome_success(self):
        """Record learning outcome success."""
        MetricsCollector.record_learning_outcome("direct", True)

    def test_record_learning_outcome_failure(self):
        """Record learning outcome failure."""
        MetricsCollector.record_learning_outcome("cot", False)


class TestGetMetrics:
    """Tests for get_metrics function."""

    def test_get_metrics_returns_bytes(self):
        """get_metrics returns bytes."""
        result = get_metrics()
        assert isinstance(result, bytes)

    def test_get_metrics_not_empty(self):
        """get_metrics returns non-empty content."""
        result = get_metrics()
        assert len(result) > 0

    def test_get_content_type_returns_string(self):
        """get_content_type returns string."""
        result = get_content_type()
        assert isinstance(result, str)
        assert 'text' in result


class TestGetSummaryStats:
    """Tests for summary statistics."""

    def test_get_summary_stats_returns_dict(self):
        """get_summary_stats returns dictionary."""
        stats = get_summary_stats()
        assert isinstance(stats, dict)

    def test_get_summary_stats_has_required_keys(self):
        """Summary stats has required keys."""
        stats = get_summary_stats()
        assert 'prometheus_available' in stats
        assert 'metrics_endpoint' in stats


class TestMetricsServer:
    """Tests for MetricsServer class."""

    def test_server_initialization(self):
        """Initialize server with defaults."""
        server = MetricsServer()
        assert server.port == 9090
        assert server.host == '0.0.0.0'

    def test_server_initialization_custom(self):
        """Initialize server with custom values."""
        server = MetricsServer(port=9091, host='127.0.0.1')
        assert server.port == 9091
        assert server.host == '127.0.0.1'

    def test_server_initial_state(self):
        """Server starts in stopped state."""
        server = MetricsServer()
        assert server._running is False
        assert server._server is None
        assert server._thread is None

    def test_server_stop_when_not_running(self):
        """Stop is safe when server not running."""
        server = MetricsServer()
        # Should not raise
        server.stop()
        assert server._running is False


class TestMetricsContext:
    """Tests for MetricsContext context manager."""

    def test_context_timing(self):
        """Context manager tracks timing."""
        with MetricsContext('fix', severity=3) as ctx:
            time.sleep(0.1)
            ctx.set_success(True)

    def test_context_without_severity(self):
        """Context manager works without severity."""
        with MetricsContext('validation') as ctx:
            ctx.set_success(True)

    def test_context_sets_success_true(self):
        """Context manager tracks success state."""
        with MetricsContext('fix', severity=2) as ctx:
            ctx.set_success(True)
            assert ctx._success is True

    def test_context_sets_success_false(self):
        """Context manager tracks failure state."""
        with MetricsContext('fix', severity=2) as ctx:
            ctx.set_success(False)
            assert ctx._success is False

    def test_context_with_exception(self):
        """Context manager handles exceptions."""
        try:
            with MetricsContext('fix', severity=3) as ctx:
                raise ValueError("test error")
        except ValueError:
            pass
        # Should have exited cleanly

    def test_context_with_violation_type(self):
        """Context manager accepts violation type."""
        with MetricsContext('fix', severity=3, violation_type='E302') as ctx:
            assert ctx.violation_type == 'E302'
            ctx.set_success(True)

    def test_context_operation_types(self):
        """Context supports different operation types."""
        operations = ['fix', 'llm', 'validation']
        for op in operations:
            with MetricsContext(op) as ctx:
                ctx.set_success(True)


class TestMetricsCollectorThreadSafety:
    """Tests for thread safety of metrics collection."""

    def test_concurrent_fix_attempts(self):
        """Multiple threads can record fix attempts."""
        def record_attempts():
            for _ in range(10):
                MetricsCollector.record_fix_attempt(
                    severity=3,
                    success=True,
                    duration=1.0
                )

        threads = [threading.Thread(target=record_attempts) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def test_concurrent_llm_calls(self):
        """Multiple threads can record LLM calls."""
        def record_calls():
            for _ in range(10):
                MetricsCollector.record_llm_call(
                    model="test-model",
                    success=True,
                    duration=1.0
                )

        threads = [threading.Thread(target=record_calls) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()


class TestMetricsEdgeCases:
    """Tests for edge cases and error handling."""

    def test_extreme_duration(self):
        """Handle extreme duration values."""
        MetricsCollector.record_fix_attempt(
            severity=1,
            success=True,
            duration=0.0
        )
        MetricsCollector.record_fix_attempt(
            severity=1,
            success=True,
            duration=1000000.0
        )

    def test_extreme_confidence(self):
        """Handle extreme confidence values."""
        MetricsCollector.record_confidence(0.0)
        MetricsCollector.record_confidence(1.0)
        # Even values outside 0-1 should not crash
        MetricsCollector.record_confidence(-0.5)
        MetricsCollector.record_confidence(1.5)

    def test_empty_model_name(self):
        """Handle empty model name."""
        MetricsCollector.record_llm_call(
            model="",
            success=True,
            duration=1.0
        )

    def test_special_characters_in_labels(self):
        """Handle special characters in label values."""
        MetricsCollector.record_fix_attempt(
            severity=1,
            success=True,
            duration=1.0,
            violation_type="E302: expected 2 blank lines"
        )
        MetricsCollector.record_rollback("test/failure:reason")


class TestMetricsIntegration:
    """Integration tests for metrics system."""

    def test_full_fix_workflow(self):
        """Test complete fix workflow metrics."""
        # Start fix
        with MetricsContext('fix', severity=3, violation_type='E302') as ctx:
            # Record LLM call
            MetricsCollector.record_llm_call(
                model="qwen2.5-coder:7b",
                success=True,
                duration=2.0
            )
            # Record confidence
            MetricsCollector.record_confidence(0.85)
            # Record validations
            MetricsCollector.record_validation('syntax', True)
            MetricsCollector.record_validation('imports', True)
            MetricsCollector.record_validation('secrets', True)
            # Set success
            ctx.set_success(True)

        # Record learning outcome
        MetricsCollector.record_learning_outcome('direct', True)

    def test_failed_fix_workflow(self):
        """Test failed fix workflow metrics."""
        with MetricsContext('fix', severity=5, violation_type='W503') as ctx:
            MetricsCollector.record_llm_call(
                model="codellama:13b",
                success=True,
                duration=5.0
            )
            MetricsCollector.record_validation('syntax', False)
            ctx.set_success(False)

        MetricsCollector.record_learning_outcome('cot', False)

    def test_rollback_workflow(self):
        """Test rollback workflow metrics."""
        with MetricsContext('fix', severity=3) as ctx:
            ctx.set_success(True)

        # Tests fail, need rollback
        MetricsCollector.record_rollback('test_failure')
        MetricsCollector.record_learning_outcome('direct', False)
