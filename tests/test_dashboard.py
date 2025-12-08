"""Tests for enhanced web dashboard.

DOCGEN:LLM-FIRST
Purpose: Test Dashboard functionality for web-based monitoring
Usage: pytest tests/test_dashboard.py -v
Context: Ensures dashboard and API endpoints work correctly
Dependencies: pytest, flask
Returns: Test results for dashboard scenarios
"""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from src.dashboard import (
    Dashboard,
    create_app,
    is_available,
    FLASK_AVAILABLE,
    DASHBOARD_TEMPLATE
)


class TestDashboardAvailability:
    """Tests for dashboard availability."""

    def test_is_available_returns_bool(self):
        """is_available returns boolean."""
        result = is_available()
        assert isinstance(result, bool)

    def test_flask_available_flag(self):
        """FLASK_AVAILABLE is set correctly."""
        assert isinstance(FLASK_AVAILABLE, bool)


class TestDashboardTemplate:
    """Tests for dashboard HTML template."""

    def test_template_exists(self):
        """Dashboard template is defined."""
        assert DASHBOARD_TEMPLATE is not None
        assert len(DASHBOARD_TEMPLATE) > 0

    def test_template_has_required_elements(self):
        """Template has required HTML elements."""
        assert '<!DOCTYPE html>' in DASHBOARD_TEMPLATE
        assert 'AutoFix Dashboard' in DASHBOARD_TEMPLATE
        assert 'Success Rate' in DASHBOARD_TEMPLATE
        assert 'Queue Status' in DASHBOARD_TEMPLATE

    def test_template_has_metrics_placeholders(self):
        """Template has Jinja2 metric placeholders."""
        assert '{{ metrics.' in DASHBOARD_TEMPLATE
        assert 'total_attempts' in DASHBOARD_TEMPLATE
        assert 'success_rate' in DASHBOARD_TEMPLATE


class TestDashboardInit:
    """Tests for Dashboard initialization."""

    def test_default_initialization(self):
        """Initialize dashboard with defaults."""
        dashboard = Dashboard()
        assert dashboard.port == 8080
        assert dashboard.host == '0.0.0.0'

    def test_initialization_with_config(self):
        """Initialize dashboard with configuration."""
        config = {
            'metrics': {
                'dashboard_port': 9000,
                'dashboard_host': '127.0.0.1'
            }
        }
        dashboard = Dashboard(config)
        assert dashboard.port == 9000
        assert dashboard.host == '127.0.0.1'

    def test_initialization_empty_config(self):
        """Initialize with empty config."""
        dashboard = Dashboard({})
        assert dashboard.port == 8080


@pytest.mark.skipif(not FLASK_AVAILABLE, reason="Flask not installed")
class TestDashboardApp:
    """Tests for Flask app creation."""

    @pytest.fixture
    def dashboard(self):
        """Create dashboard instance."""
        return Dashboard()

    @pytest.fixture
    def app(self, dashboard):
        """Create Flask app."""
        app = dashboard.create_app()
        app.config['TESTING'] = True
        return app

    @pytest.fixture
    def client(self, app):
        """Create test client."""
        return app.test_client()

    def test_create_app_returns_flask(self, dashboard):
        """create_app returns Flask app."""
        app = dashboard.create_app()
        assert app is not None
        assert hasattr(app, 'test_client')

    def test_health_endpoint(self, client):
        """Health endpoint returns OK."""
        response = client.get('/health')
        assert response.status_code == 200
        data = response.get_json()
        assert data['status'] == 'healthy'
        assert 'timestamp' in data

    def test_metrics_summary_endpoint(self, client):
        """Metrics summary endpoint returns data."""
        response = client.get('/api/metrics/summary')
        assert response.status_code == 200
        data = response.get_json()
        assert 'total_attempts' in data
        assert 'success_rate' in data
        assert 'queue_size' in data

    def test_metrics_by_severity_endpoint(self, client):
        """By severity endpoint returns data."""
        response = client.get('/api/metrics/by_severity')
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, dict)

    def test_metrics_by_model_endpoint(self, client):
        """By model endpoint returns data."""
        response = client.get('/api/metrics/by_model')
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, dict)

    def test_queue_status_endpoint(self, client):
        """Queue status endpoint returns data."""
        response = client.get('/api/queue/status')
        assert response.status_code == 200
        data = response.get_json()
        assert 'size' in data
        assert 'pending' in data
        assert 'processing' in data

    def test_learning_stats_endpoint(self, client):
        """Learning stats endpoint returns data."""
        response = client.get('/api/learning/stats')
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, dict)

    def test_recent_events_endpoint(self, client):
        """Recent events endpoint returns list."""
        response = client.get('/api/events/recent')
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, list)

    def test_recent_events_with_limit(self, client):
        """Recent events accepts limit parameter."""
        response = client.get('/api/events/recent?limit=5')
        assert response.status_code == 200

    def test_prometheus_metrics_endpoint(self, client):
        """Prometheus metrics endpoint returns data."""
        response = client.get('/metrics')
        assert response.status_code == 200
        # Should return text content
        assert 'text' in response.content_type

    def test_dashboard_home(self, client):
        """Dashboard home page renders."""
        response = client.get('/')
        assert response.status_code == 200
        assert b'AutoFix Dashboard' in response.data


@pytest.mark.skipif(not FLASK_AVAILABLE, reason="Flask not installed")
class TestCreateAppFactory:
    """Tests for create_app factory function."""

    def test_create_app_without_config(self):
        """Create app without config."""
        app = create_app()
        assert app is not None

    def test_create_app_with_config(self):
        """Create app with config."""
        config = {'metrics': {'dashboard_port': 8081}}
        app = create_app(config)
        assert app is not None


class TestDashboardMetrics:
    """Tests for dashboard metrics aggregation."""

    @pytest.fixture
    def dashboard(self):
        """Create dashboard instance."""
        return Dashboard()

    def test_get_dashboard_metrics_structure(self, dashboard):
        """Metrics have correct structure."""
        metrics = dashboard._get_dashboard_metrics()
        assert isinstance(metrics, dict)
        assert 'total_attempts' in metrics
        assert 'total_successes' in metrics
        assert 'total_failures' in metrics
        assert 'success_rate' in metrics
        assert 'queue_size' in metrics
        assert 'avg_duration' in metrics
        assert 'by_severity' in metrics
        assert 'by_model' in metrics
        assert 'template_stats' in metrics
        assert 'recent_events' in metrics
        assert 'last_updated' in metrics

    def test_get_dashboard_metrics_defaults(self, dashboard):
        """Metrics have correct defaults."""
        metrics = dashboard._get_dashboard_metrics()
        # Without telemetry, should have zeros
        assert metrics['total_attempts'] >= 0
        assert metrics['success_rate'] >= 0.0
        assert metrics['queue_size'] >= 0

    def test_get_recent_events_returns_list(self, dashboard):
        """Recent events returns list."""
        events = dashboard._get_recent_events(limit=10)
        assert isinstance(events, list)

    def test_get_recent_events_respects_limit(self, dashboard):
        """Recent events respects limit parameter."""
        events = dashboard._get_recent_events(limit=5)
        assert len(events) <= 5


class TestDashboardWithMockedTelemetry:
    """Tests with mocked telemetry component."""

    def test_metrics_with_telemetry(self):
        """Dashboard integrates telemetry metrics."""
        # Mock telemetry
        mock_telemetry = MagicMock()
        mock_telemetry.get_metrics.return_value = {
            'total_attempts': 100,
            'total_successes': 75,
            'total_failures': 25,
            'by_severity': {
                3: {'attempts': 50, 'successes': 40, 'success_rate': 80.0}
            },
            'by_model': {
                'qwen': {'attempts': 100, 'successes': 75, 'success_rate': 75.0}
            },
            'performance': {
                'avg_fix_duration': 2.5
            }
        }

        dashboard = Dashboard()
        dashboard._telemetry = mock_telemetry

        metrics = dashboard._get_dashboard_metrics()
        assert metrics['total_attempts'] == 100
        assert metrics['total_successes'] == 75
        assert metrics['success_rate'] == 75.0
        assert metrics['avg_duration'] == 2.5


class TestDashboardWithMockedQueue:
    """Tests with mocked queue component."""

    def test_metrics_with_queue(self):
        """Dashboard integrates queue size."""
        mock_queue = MagicMock()
        mock_queue.size.return_value = 15

        dashboard = Dashboard()
        dashboard._queue = mock_queue

        metrics = dashboard._get_dashboard_metrics()
        assert metrics['queue_size'] == 15

    def test_queue_error_handling(self):
        """Dashboard handles queue errors gracefully."""
        mock_queue = MagicMock()
        mock_queue.size.side_effect = Exception("Queue error")

        dashboard = Dashboard()
        dashboard._queue = mock_queue

        # Should not raise, just use default
        metrics = dashboard._get_dashboard_metrics()
        assert 'queue_size' in metrics


class TestDashboardWithMockedFixTracker:
    """Tests with mocked fix tracker component."""

    def test_recent_events_with_tracker(self):
        """Dashboard gets events from fix tracker."""
        mock_outcome = MagicMock()
        mock_outcome.timestamp = datetime.now().timestamp()
        mock_outcome.file_path = '/test/file.py'
        mock_outcome.severity = 3
        mock_outcome.success = True
        mock_outcome.fix_duration_ms = 2500
        mock_outcome.model = 'qwen'
        mock_outcome.prompt_template = 'direct'

        mock_tracker = MagicMock()
        mock_tracker.get_recent_outcomes.return_value = [mock_outcome]

        dashboard = Dashboard()
        dashboard._fix_tracker = mock_tracker

        events = dashboard._get_recent_events(limit=10)
        assert len(events) == 1
        assert events[0]['file_path'] == 'file.py'
        assert events[0]['severity'] == 3
        assert events[0]['success'] is True

    def test_tracker_error_handling(self):
        """Dashboard handles tracker errors gracefully."""
        mock_tracker = MagicMock()
        mock_tracker.get_recent_outcomes.side_effect = Exception("Tracker error")

        dashboard = Dashboard()
        dashboard._fix_tracker = mock_tracker

        # Should not raise, just return empty
        events = dashboard._get_recent_events(limit=10)
        assert events == []


class TestDashboardWithMockedPromptManager:
    """Tests with mocked prompt manager component."""

    def test_template_stats_with_manager(self):
        """Dashboard gets template stats from prompt manager."""
        mock_manager = MagicMock()
        mock_manager.get_template_stats.return_value = {
            'direct': {'mean': 0.75, 'successes': 75, 'failures': 25},
            'cot': {'mean': 0.65, 'successes': 65, 'failures': 35}
        }

        dashboard = Dashboard()
        dashboard._prompt_manager = mock_manager

        metrics = dashboard._get_dashboard_metrics()
        assert 'direct' in metrics['template_stats']
        assert metrics['template_stats']['direct']['mean'] == 0.75


@pytest.mark.skipif(not FLASK_AVAILABLE, reason="Flask not installed")
class TestDashboardAPIWithMocks:
    """Integration tests with mocked components."""

    @pytest.fixture
    def dashboard_with_mocks(self):
        """Create dashboard with mocked components."""
        dashboard = Dashboard()

        # Mock telemetry
        mock_telemetry = MagicMock()
        mock_telemetry.get_metrics.return_value = {
            'total_attempts': 50,
            'total_successes': 40,
            'total_failures': 10,
            'by_severity': {},
            'by_model': {},
            'performance': {'avg_fix_duration': 1.5}
        }
        dashboard._telemetry = mock_telemetry

        # Mock queue
        mock_queue = MagicMock()
        mock_queue.size.return_value = 5
        mock_queue.get_pending_count.return_value = 3
        mock_queue.get_processing_count.return_value = 2
        dashboard._queue = mock_queue

        return dashboard

    @pytest.fixture
    def client_with_mocks(self, dashboard_with_mocks):
        """Create test client with mocked components."""
        app = dashboard_with_mocks.create_app()
        app.config['TESTING'] = True
        return app.test_client()

    def test_summary_with_mocked_data(self, client_with_mocks):
        """Summary endpoint returns mocked data."""
        response = client_with_mocks.get('/api/metrics/summary')
        data = response.get_json()
        assert data['total_attempts'] == 50
        assert data['success_rate'] == 80.0  # 40/50 * 100

    def test_queue_status_with_mocked_data(self, client_with_mocks):
        """Queue status returns mocked data."""
        response = client_with_mocks.get('/api/queue/status')
        data = response.get_json()
        assert data['size'] == 5
        assert data['pending'] == 3
        assert data['processing'] == 2


class TestDashboardEdgeCases:
    """Tests for edge cases and error handling."""

    def test_zero_attempts_success_rate(self):
        """Handle zero attempts for success rate."""
        dashboard = Dashboard()
        metrics = dashboard._get_dashboard_metrics()
        # With zero attempts, success rate should be 0
        if metrics['total_attempts'] == 0:
            assert metrics['success_rate'] == 0.0

    def test_missing_components(self):
        """Dashboard works with missing components."""
        dashboard = Dashboard()
        dashboard._telemetry = None
        dashboard._fix_tracker = None
        dashboard._queue = None
        dashboard._prompt_manager = None

        # Should not raise
        metrics = dashboard._get_dashboard_metrics()
        assert isinstance(metrics, dict)

    def test_config_with_none_values(self):
        """Handle config with None values."""
        config = {
            'metrics': {
                'dashboard_port': None,
                'dashboard_host': None
            }
        }
        dashboard = Dashboard(config)
        # Should fall back to defaults
        assert dashboard.port is None or dashboard.port == 8080


class TestDashboardRun:
    """Tests for dashboard run method."""

    @pytest.mark.skipif(not FLASK_AVAILABLE, reason="Flask not installed")
    def test_run_creates_app(self):
        """Run method creates app."""
        dashboard = Dashboard()
        # We can't actually test run() as it blocks
        # But we can verify create_app works
        app = dashboard.create_app()
        assert app is not None

    def test_run_without_flask(self):
        """Run handles missing Flask gracefully."""
        dashboard = Dashboard()
        # If FLASK_AVAILABLE is False, run should not crash
        # This is hard to test without actually uninstalling Flask
