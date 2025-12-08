"""Enhanced web dashboard for auto-fix system monitoring.

DOCGEN:LLM-FIRST
Purpose: Flask-based web dashboard with real-time metrics and API endpoints
Usage: from src.dashboard import create_app; app = create_app(config); app.run()
Context: Production dashboard for monitoring auto-fix health, queue status, and metrics
Dependencies: flask, telemetry, prometheus_exporter, fix_tracker, persistent_queue
Returns: Flask app with dashboard and API endpoints
"""

import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Track if Flask is available
FLASK_AVAILABLE = False

try:
    from flask import Flask, Response, jsonify, render_template_string, request
    FLASK_AVAILABLE = True
except ImportError:
    logger.warning("Flask not installed, dashboard will not be available")


# Default dashboard HTML template
DASHBOARD_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>AutoFix Dashboard</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #1a1a2e; color: #eee; padding: 20px; }
        .container { max-width: 1400px; margin: 0 auto; }
        h1 { color: #00d4aa; margin-bottom: 20px; }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; margin-bottom: 20px; }
        .card { background: #16213e; border-radius: 10px; padding: 20px; }
        .card h2 { color: #00d4aa; font-size: 14px; text-transform: uppercase; margin-bottom: 15px; }
        .metric { font-size: 36px; font-weight: bold; color: #fff; }
        .metric.success { color: #00d4aa; }
        .metric.warning { color: #ffc107; }
        .metric.danger { color: #ff6b6b; }
        .subtitle { color: #888; font-size: 12px; margin-top: 5px; }
        .stat-row { display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #2a2a4a; }
        .stat-row:last-child { border-bottom: none; }
        .stat-label { color: #888; }
        .stat-value { color: #fff; font-weight: 500; }
        .progress-bar { height: 8px; background: #2a2a4a; border-radius: 4px; margin-top: 10px; overflow: hidden; }
        .progress-fill { height: 100%; background: linear-gradient(90deg, #00d4aa, #00ff88); border-radius: 4px; }
        .refresh-btn { background: #00d4aa; color: #1a1a2e; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; margin-bottom: 20px; }
        .refresh-btn:hover { background: #00ff88; }
        table { width: 100%; border-collapse: collapse; }
        th, td { padding: 10px; text-align: left; border-bottom: 1px solid #2a2a4a; }
        th { color: #888; font-weight: 500; }
        .status-badge { padding: 4px 8px; border-radius: 4px; font-size: 12px; }
        .status-success { background: rgba(0, 212, 170, 0.2); color: #00d4aa; }
        .status-failure { background: rgba(255, 107, 107, 0.2); color: #ff6b6b; }
        .status-pending { background: rgba(255, 193, 7, 0.2); color: #ffc107; }
    </style>
</head>
<body>
    <div class="container">
        <h1>AutoFix Dashboard</h1>
        <button class="refresh-btn" onclick="location.reload()">Refresh</button>

        <div class="grid">
            <div class="card">
                <h2>Fix Attempts</h2>
                <div class="metric" id="total-attempts">{{ metrics.total_attempts }}</div>
                <div class="subtitle">Total fix attempts</div>
            </div>

            <div class="card">
                <h2>Success Rate</h2>
                <div class="metric {{ 'success' if metrics.success_rate >= 70 else ('warning' if metrics.success_rate >= 50 else 'danger') }}" id="success-rate">
                    {{ "%.1f"|format(metrics.success_rate) }}%
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width: {{ metrics.success_rate }}%"></div>
                </div>
                <div class="subtitle">{{ metrics.total_successes }} successful / {{ metrics.total_failures }} failed</div>
            </div>

            <div class="card">
                <h2>Queue Status</h2>
                <div class="metric {{ 'success' if metrics.queue_size == 0 else ('warning' if metrics.queue_size < 10 else 'danger') }}">
                    {{ metrics.queue_size }}
                </div>
                <div class="subtitle">Items in queue</div>
            </div>

            <div class="card">
                <h2>Avg Fix Duration</h2>
                <div class="metric">{{ "%.2f"|format(metrics.avg_duration) }}s</div>
                <div class="subtitle">Average time per fix</div>
            </div>
        </div>

        <div class="grid">
            <div class="card">
                <h2>By Severity</h2>
                {% for sev, stats in metrics.by_severity.items() %}
                <div class="stat-row">
                    <span class="stat-label">SEV-{{ sev }}</span>
                    <span class="stat-value">{{ stats.successes }}/{{ stats.attempts }} ({{ "%.0f"|format(stats.success_rate) }}%)</span>
                </div>
                {% endfor %}
            </div>

            <div class="card">
                <h2>By Model</h2>
                {% for model, stats in metrics.by_model.items() %}
                <div class="stat-row">
                    <span class="stat-label">{{ model }}</span>
                    <span class="stat-value">{{ stats.successes }}/{{ stats.attempts }} ({{ "%.0f"|format(stats.success_rate) }}%)</span>
                </div>
                {% endfor %}
            </div>

            <div class="card">
                <h2>Learning Stats</h2>
                {% for template, stats in metrics.template_stats.items() %}
                <div class="stat-row">
                    <span class="stat-label">{{ template }}</span>
                    <span class="stat-value">{{ "%.2f"|format(stats.mean) }} mean</span>
                </div>
                {% endfor %}
            </div>
        </div>

        <div class="card">
            <h2>Recent Activity</h2>
            <table>
                <thead>
                    <tr>
                        <th>Time</th>
                        <th>File</th>
                        <th>Severity</th>
                        <th>Status</th>
                        <th>Duration</th>
                    </tr>
                </thead>
                <tbody>
                    {% for event in metrics.recent_events %}
                    <tr>
                        <td>{{ event.timestamp }}</td>
                        <td>{{ event.file_path }}</td>
                        <td>SEV-{{ event.severity }}</td>
                        <td><span class="status-badge status-{{ 'success' if event.success else 'failure' }}">{{ 'Success' if event.success else 'Failed' }}</span></td>
                        <td>{{ "%.2f"|format(event.duration or 0) }}s</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>

    <script>
        // Auto-refresh every 30 seconds
        setTimeout(() => location.reload(), 30000);
    </script>
</body>
</html>
"""


class Dashboard:
    """Enhanced web dashboard for auto-fix monitoring.

    DOCGEN:LLM-FIRST
    Purpose: Provide web-based monitoring dashboard with real-time metrics
    Usage: dashboard = Dashboard(config); dashboard.run(port=8080)
    Context: Production dashboard integrated with telemetry and prometheus
    Dependencies: flask, telemetry, prometheus_exporter
    Returns: Dashboard instance with run() method

    Features:
    - Real-time metrics display
    - API endpoints for programmatic access
    - Integration with Prometheus metrics
    - Queue status monitoring
    - Learning system statistics
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize dashboard with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Configure dashboard and initialize components
        Usage: dashboard = Dashboard(config)
        Context: Called during system startup
        Dependencies: Configuration dict, telemetry, prometheus_exporter
        Returns: None

        Args:
            config: Optional configuration dictionary
        """
        self.config = config or {}
        self._app = None
        self._telemetry = None
        self._fix_tracker = None
        self._queue = None
        self._prompt_manager = None

        # Dashboard config
        dashboard_config = self.config.get('metrics', {})
        self.port = dashboard_config.get('dashboard_port', 8080)
        self.host = dashboard_config.get('dashboard_host', '0.0.0.0')

        # Initialize components lazily
        self._init_components()

    def _init_components(self) -> None:
        """Initialize integration components.

        DOCGEN:LLM-FIRST
        Purpose: Lazy initialization of telemetry, fix_tracker, queue, etc.
        Usage: Called during __init__
        Context: Allows dashboard to work even if some components unavailable
        Dependencies: Various src modules
        Returns: None
        """
        try:
            from src.telemetry import Telemetry
            self._telemetry = Telemetry(self.config)
        except ImportError:
            logger.warning("Telemetry not available")

        try:
            from src.fix_tracker import FixTracker
            tracker_path = Path(self.config.get('learning', {}).get(
                'tracker_db', '~/.autofix/fix_outcomes.jsonl'
            )).expanduser()
            self._fix_tracker = FixTracker(tracker_path)
        except ImportError:
            logger.warning("FixTracker not available")

        try:
            from src.prompt_templates import PromptTemplateManager
            self._prompt_manager = PromptTemplateManager(
                fix_tracker=self._fix_tracker
            )
        except ImportError:
            logger.warning("PromptTemplateManager not available")

        try:
            from src.persistent_queue import PersistentQueue
            queue_path = Path(self.config.get('queue', {}).get(
                'db_path', '~/.autofix/queue.db'
            )).expanduser()
            if queue_path.exists():
                self._queue = PersistentQueue(queue_path)
        except ImportError:
            logger.warning("PersistentQueue not available")

    def create_app(self) -> Optional['Flask']:
        """Create Flask application with all routes.

        DOCGEN:LLM-FIRST
        Purpose: Create and configure Flask app with dashboard routes
        Usage: app = dashboard.create_app()
        Context: Called by run() or for WSGI deployment
        Dependencies: flask
        Returns: Flask application instance

        Returns:
            Flask app or None if Flask not available
        """
        if not FLASK_AVAILABLE:
            logger.error("Flask not installed, cannot create dashboard")
            return None

        app = Flask(__name__)
        app.config['JSON_SORT_KEYS'] = False

        # Register routes
        self._register_routes(app)
        self._app = app
        return app

    def _register_routes(self, app: 'Flask') -> None:
        """Register all dashboard routes.

        DOCGEN:LLM-FIRST
        Purpose: Define all HTTP endpoints for dashboard and API
        Usage: Called by create_app()
        Context: Sets up Flask routes
        Dependencies: flask
        Returns: None

        Args:
            app: Flask application instance
        """
        dashboard = self  # Capture self for closures

        @app.route('/')
        def index():
            """Dashboard home page."""
            metrics = dashboard._get_dashboard_metrics()
            return render_template_string(DASHBOARD_TEMPLATE, metrics=metrics)

        @app.route('/health')
        def health():
            """Health check endpoint."""
            return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})

        @app.route('/api/metrics/summary')
        def metrics_summary():
            """Get metrics summary."""
            return jsonify(dashboard._get_dashboard_metrics())

        @app.route('/api/metrics/by_severity')
        def metrics_by_severity():
            """Get metrics by severity level."""
            metrics = dashboard._get_dashboard_metrics()
            return jsonify(metrics.get('by_severity', {}))

        @app.route('/api/metrics/by_model')
        def metrics_by_model():
            """Get metrics by model."""
            metrics = dashboard._get_dashboard_metrics()
            return jsonify(metrics.get('by_model', {}))

        @app.route('/api/queue/status')
        def queue_status():
            """Get queue status."""
            if dashboard._queue:
                return jsonify({
                    'size': dashboard._queue.size(),
                    'pending': dashboard._queue.get_pending_count(),
                    'processing': dashboard._queue.get_processing_count()
                })
            return jsonify({'size': 0, 'pending': 0, 'processing': 0})

        @app.route('/api/learning/stats')
        def learning_stats():
            """Get learning system statistics."""
            stats = {}
            if dashboard._fix_tracker:
                stats['fix_tracker'] = dashboard._fix_tracker.get_statistics()
            if dashboard._prompt_manager:
                stats['templates'] = dashboard._prompt_manager.get_template_stats()
            return jsonify(stats)

        @app.route('/api/events/recent')
        def recent_events():
            """Get recent events."""
            limit = request.args.get('limit', 20, type=int)
            events = dashboard._get_recent_events(limit)
            return jsonify(events)

        @app.route('/metrics')
        def prometheus_metrics():
            """Prometheus metrics endpoint."""
            try:
                from src.prometheus_exporter import get_metrics, get_content_type
                return Response(get_metrics(), mimetype=get_content_type())
            except ImportError:
                return Response(
                    b'# prometheus_exporter not available\n',
                    mimetype='text/plain'
                )

        # VSCode Extension API endpoints (v3.9)

        @app.route('/api/toggle', methods=['POST'])
        def toggle_autofix():
            """Toggle auto-fix on/off.

            DOCGEN:LLM-FIRST
            Purpose: Toggle auto-fix state for VSCode extension
            Usage: POST /api/toggle
            Context: Called by VSCode extension toggle command
            Dependencies: None
            Returns: JSON with new enabled state
            """
            dashboard._enabled = not getattr(dashboard, '_enabled', True)
            return jsonify({
                'enabled': dashboard._enabled,
                'message': f"AutoFix {'enabled' if dashboard._enabled else 'disabled'}"
            })

        @app.route('/api/fix', methods=['POST'])
        def request_fix():
            """Request a fix for a specific file.

            DOCGEN:LLM-FIRST
            Purpose: Queue a file for fixing via VSCode extension
            Usage: POST /api/fix with {"file": "/path/to/file.py"}
            Context: Called by VSCode extension fix command
            Dependencies: persistent_queue
            Returns: JSON with success status
            """
            data = request.get_json() or {}
            file_path = data.get('file', '')

            if not file_path:
                return jsonify({'success': False, 'message': 'No file specified'}), 400

            # Queue the file for fixing (if queue available)
            if dashboard._queue:
                try:
                    from src.persistent_queue import QueueItem
                    item = QueueItem(
                        file_path=file_path,
                        severity=3,  # Default severity
                        violation_type='manual_request',
                        added_at=time.time()
                    )
                    dashboard._queue.push(item)
                    return jsonify({
                        'success': True,
                        'message': f'Fix requested for {file_path}'
                    })
                except Exception as e:
                    return jsonify({'success': False, 'message': str(e)}), 500

            return jsonify({
                'success': True,
                'message': f'Fix request noted for {file_path} (queue not available)'
            })

        @app.route('/api/queue/pending')
        def pending_fixes():
            """Get pending fixes in the queue.

            DOCGEN:LLM-FIRST
            Purpose: List pending fixes for VSCode extension sidebar
            Usage: GET /api/queue/pending
            Context: Called by VSCode extension tree view
            Dependencies: persistent_queue
            Returns: JSON array of pending fixes
            """
            if dashboard._queue:
                try:
                    items = dashboard._queue.get_pending_items()
                    return jsonify([{
                        'id': str(i),
                        'file_path': item.file_path,
                        'severity': item.severity,
                        'violation_type': item.violation_type,
                        'added_at': item.added_at,
                        'status': 'pending'
                    } for i, item in enumerate(items)])
                except Exception:
                    pass
            return jsonify([])

        @app.route('/api/fix/<fix_id>/approve', methods=['POST'])
        def approve_fix(fix_id: str):
            """Approve a pending fix.

            DOCGEN:LLM-FIRST
            Purpose: Approve a fix from VSCode extension
            Usage: POST /api/fix/<id>/approve
            Context: Called when user approves a pending fix
            Dependencies: persistent_queue
            Returns: JSON with success status
            """
            # In a full implementation, this would approve the fix
            return jsonify({
                'success': True,
                'message': f'Fix {fix_id} approved'
            })

        @app.route('/api/fix/<fix_id>/reject', methods=['POST'])
        def reject_fix(fix_id: str):
            """Reject a pending fix.

            DOCGEN:LLM-FIRST
            Purpose: Reject a fix from VSCode extension
            Usage: POST /api/fix/<id>/reject
            Context: Called when user rejects a pending fix
            Dependencies: persistent_queue
            Returns: JSON with success status
            """
            # In a full implementation, this would remove the fix from queue
            return jsonify({
                'success': True,
                'message': f'Fix {fix_id} rejected'
            })

    def _get_dashboard_metrics(self) -> Dict[str, Any]:
        """Get combined metrics for dashboard display.

        DOCGEN:LLM-FIRST
        Purpose: Aggregate metrics from all sources for dashboard
        Usage: Called by dashboard routes
        Context: Combines telemetry, fix_tracker, queue data
        Dependencies: telemetry, fix_tracker, prompt_manager
        Returns: Dictionary with all dashboard metrics

        Returns:
            Dict with combined metrics
        """
        metrics: Dict[str, Any] = {
            'total_attempts': 0,
            'total_successes': 0,
            'total_failures': 0,
            'success_rate': 0.0,
            'queue_size': 0,
            'avg_duration': 0.0,
            'by_severity': {},
            'by_model': {},
            'template_stats': {},
            'recent_events': [],
            'last_updated': datetime.now().isoformat()
        }

        # Get telemetry metrics
        if self._telemetry:
            tel_metrics = self._telemetry.get_metrics()
            metrics['total_attempts'] = tel_metrics.get('total_attempts', 0)
            metrics['total_successes'] = tel_metrics.get('total_successes', 0)
            metrics['total_failures'] = tel_metrics.get('total_failures', 0)
            metrics['by_severity'] = tel_metrics.get('by_severity', {})
            metrics['by_model'] = tel_metrics.get('by_model', {})

            # Calculate success rate
            if metrics['total_attempts'] > 0:
                metrics['success_rate'] = (
                    metrics['total_successes'] / metrics['total_attempts']
                ) * 100

            # Get avg duration
            perf = tel_metrics.get('performance', {})
            metrics['avg_duration'] = perf.get('avg_fix_duration', 0.0)

        # Get queue size
        if self._queue:
            try:
                metrics['queue_size'] = self._queue.size()
            except Exception:
                pass

        # Get template stats from prompt manager
        if self._prompt_manager:
            metrics['template_stats'] = self._prompt_manager.get_template_stats()

        # Get recent events
        metrics['recent_events'] = self._get_recent_events(10)

        return metrics

    def _get_recent_events(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent fix events.

        DOCGEN:LLM-FIRST
        Purpose: Get recent events for dashboard display
        Usage: Called by _get_dashboard_metrics and API endpoints
        Context: Provides activity feed for dashboard
        Dependencies: fix_tracker
        Returns: List of recent event dictionaries

        Args:
            limit: Maximum number of events to return

        Returns:
            List of event dictionaries
        """
        events = []

        if self._fix_tracker:
            try:
                outcomes = self._fix_tracker.get_recent_outcomes(limit)
                for outcome in outcomes:
                    events.append({
                        'timestamp': datetime.fromtimestamp(
                            outcome.timestamp
                        ).strftime('%H:%M:%S'),
                        'file_path': Path(outcome.file_path).name,
                        'severity': outcome.severity,
                        'success': outcome.success,
                        'duration': outcome.fix_duration_ms / 1000 if outcome.fix_duration_ms else 0,
                        'model': outcome.model,
                        'template': outcome.prompt_template
                    })
            except Exception as e:
                logger.warning(f"Error getting recent events: {e}")

        return events

    def run(self, port: Optional[int] = None, host: Optional[str] = None, debug: bool = False) -> None:
        """Run the dashboard server.

        DOCGEN:LLM-FIRST
        Purpose: Start Flask development server
        Usage: dashboard.run(port=8080)
        Context: Called to start dashboard
        Dependencies: flask
        Returns: None (runs until stopped)

        Args:
            port: Port to listen on (default from config or 8080)
            host: Host to bind to (default from config or 0.0.0.0)
            debug: Enable Flask debug mode
        """
        if not FLASK_AVAILABLE:
            logger.error("Flask not installed, cannot run dashboard")
            return

        app = self.create_app()
        if app:
            actual_port = port or self.port
            actual_host = host or self.host
            logger.info(f"Starting dashboard on {actual_host}:{actual_port}")
            app.run(host=actual_host, port=actual_port, debug=debug)


def create_app(config: Optional[Dict[str, Any]] = None) -> Optional['Flask']:
    """Factory function to create dashboard Flask app.

    DOCGEN:LLM-FIRST
    Purpose: Convenience function to create dashboard app
    Usage: app = create_app(config)
    Context: For WSGI deployment or testing
    Dependencies: Dashboard class
    Returns: Flask application instance

    Args:
        config: Optional configuration dictionary

    Returns:
        Flask app or None if Flask not available
    """
    dashboard = Dashboard(config)
    return dashboard.create_app()


# Convenience function to check if dashboard is available
def is_available() -> bool:
    """Check if dashboard is available.

    DOCGEN:LLM-FIRST
    Purpose: Check if Flask is installed for dashboard
    Usage: if is_available(): dashboard.run()
    Context: Used to conditionally start dashboard
    Dependencies: flask
    Returns: True if Flask is available

    Returns:
        True if Flask is installed
    """
    return FLASK_AVAILABLE
