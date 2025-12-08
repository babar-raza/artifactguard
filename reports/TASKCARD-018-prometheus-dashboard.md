# TASKCARD-018: Prometheus Metrics & Enhanced Web Dashboard

## Status: COMPLETED

## Priority: MEDIUM

## Estimated Effort: 2 hours

---

## Overview

Implement Prometheus metrics exporter and an enhanced web dashboard for real-time monitoring of the auto-fix system. This provides production-grade observability and a visual interface for tracking system health.

## Problem Statement

Operating an autonomous code-fixing system requires:
- Real-time visibility into fix success rates and performance
- Integration with standard monitoring infrastructure (Prometheus/Grafana)
- A web-based dashboard for non-technical users
- API endpoints for programmatic access to metrics

## Solution

Implemented two core observability components:

1. **PrometheusExporter** - Exports metrics in Prometheus format for scraping
2. **Dashboard** - Flask-based web dashboard with real-time metrics display

## Implementation Details

### 1. Prometheus Exporter (`src/prometheus_exporter.py`)

Comprehensive metrics collection with Prometheus client integration:

```python
# Metrics defined
fix_attempts_total = Counter('autofix_attempts_total', ...)
fix_duration_seconds = Histogram('autofix_duration_seconds', ...)
confidence_score = Histogram('autofix_confidence_score', ...)
queue_size = Gauge('autofix_queue_size', ...)
active_fixes = Gauge('autofix_active_fixes', ...)
rollback_total = Counter('autofix_rollback_total', ...)
llm_calls_total = Counter('autofix_llm_calls_total', ...)
llm_call_duration = Histogram('autofix_llm_call_duration_seconds', ...)
validation_total = Counter('autofix_validation_total', ...)
learning_outcomes = Counter('autofix_learning_outcomes_total', ...)

class MetricsCollector:
    @staticmethod
    def record_fix_attempt(severity, success, duration, violation_type): ...
    @staticmethod
    def record_confidence(score): ...
    @staticmethod
    def update_queue_size(size): ...
    @staticmethod
    def record_llm_call(model, success, duration): ...
    @staticmethod
    def record_validation(check_type, passed): ...
    @staticmethod
    def record_learning_outcome(template, success): ...

class MetricsServer:
    def start(self, background=True): ...
    def stop(self): ...

class MetricsContext:
    # Context manager for timing operations
    def __enter__(self): ...
    def __exit__(self, ...): ...
    def set_success(success): ...
```

Features:
- All standard Prometheus metric types (Counter, Histogram, Gauge)
- Thread-safe static methods for recording metrics
- Standalone HTTP server for `/metrics` endpoint
- Context manager for easy timing of operations
- Graceful fallback when prometheus_client not installed
- Labels for severity, model, template, violation type

### 2. Enhanced Dashboard (`src/dashboard.py`)

Flask-based web dashboard with modern UI:

```python
class Dashboard:
    def __init__(self, config): ...
    def create_app(self) -> Flask: ...
    def run(self, port, host, debug): ...

# API endpoints:
# / - Dashboard home page (HTML)
# /health - Health check
# /api/metrics/summary - Metrics summary
# /api/metrics/by_severity - By severity breakdown
# /api/metrics/by_model - By model breakdown
# /api/queue/status - Queue status
# /api/learning/stats - Learning system stats
# /api/events/recent - Recent events
# /metrics - Prometheus metrics endpoint
```

Dashboard Features:
- Real-time metrics display with auto-refresh (30 seconds)
- Success rate visualization with progress bar
- Queue status monitoring
- By-severity and by-model breakdowns
- Learning system statistics (Thompson sampling)
- Recent activity feed with event details
- Modern dark theme UI
- Responsive design

### 3. Integration Points

The dashboard integrates with:
- **Telemetry** - Gets fix attempt metrics
- **FixTracker** - Gets recent outcomes and statistics
- **PersistentQueue** - Gets queue size and status
- **PromptTemplateManager** - Gets template effectiveness stats
- **PrometheusExporter** - Exposes `/metrics` endpoint

## Configuration

New config options under `metrics` section:

```yaml
metrics:
  # Dashboard settings
  dashboard_port: 8080
  dashboard_host: '0.0.0.0'

  # Prometheus metrics server (optional, separate from dashboard)
  prometheus_port: 9090
  prometheus_host: '0.0.0.0'
```

## Files Created/Modified

### Created:
- `src/prometheus_exporter.py` - Prometheus metrics module (620 lines)
- `src/dashboard.py` - Flask dashboard module (533 lines)
- `tests/test_prometheus_exporter.py` - 43 comprehensive tests
- `tests/test_dashboard.py` - 37 comprehensive tests

## Testing

```bash
# Run all dashboard tests
pytest tests/test_prometheus_exporter.py tests/test_dashboard.py -v

# Results: 80 tests passed
```

Test Coverage:
- MetricsCollector static methods
- Metric recording (fix attempts, LLM calls, validations)
- MetricsServer initialization
- MetricsContext timing and success tracking
- Thread safety for concurrent recording
- Edge cases (extreme values, special characters)
- Dashboard initialization and configuration
- All API endpoints
- Dashboard metrics aggregation
- Mock integration tests
- Error handling

## Acceptance Criteria

- [x] Prometheus metrics for fix attempts, duration, confidence
- [x] Prometheus metrics for LLM calls and validation
- [x] Prometheus metrics for learning outcomes
- [x] Standalone metrics HTTP server
- [x] Context manager for timing operations
- [x] Flask-based web dashboard
- [x] API endpoints for programmatic access
- [x] Integration with telemetry, fix_tracker, queue
- [x] Graceful fallback when dependencies unavailable
- [x] Unit tests (80 tests)
- [x] DOCGEN markers on all new code

## Usage Examples

### Recording Metrics

```python
from src.prometheus_exporter import MetricsCollector, MetricsContext

# Record a fix attempt
MetricsCollector.record_fix_attempt(
    severity=3,
    success=True,
    duration=2.5,
    violation_type="E302"
)

# Record LLM call
MetricsCollector.record_llm_call(
    model="qwen2.5-coder:7b",
    success=True,
    duration=5.0
)

# Use context manager for timing
with MetricsContext('fix', severity=3, violation_type='E302') as ctx:
    result = perform_fix()
    ctx.set_success(result.success)
```

### Starting Metrics Server

```python
from src.prometheus_exporter import MetricsServer

# Start standalone metrics server
server = MetricsServer(port=9090)
server.start(background=True)

# Stop when done
server.stop()
```

### Running Dashboard

```python
from src.dashboard import Dashboard

# Create and run dashboard
dashboard = Dashboard(config)
dashboard.run(port=8080, debug=False)

# Or use factory function
from src.dashboard import create_app
app = create_app(config)
# Deploy with WSGI server
```

### Accessing APIs

```bash
# Get metrics summary
curl http://localhost:8080/api/metrics/summary

# Get queue status
curl http://localhost:8080/api/queue/status

# Get Prometheus metrics
curl http://localhost:8080/metrics
```

## Metrics Exposed

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| autofix_attempts_total | Counter | severity, outcome, violation_type | Total fix attempts |
| autofix_duration_seconds | Histogram | severity | Fix duration in seconds |
| autofix_confidence_score | Histogram | - | Confidence score distribution |
| autofix_queue_size | Gauge | - | Current queue depth |
| autofix_active_fixes | Gauge | - | Fixes currently processing |
| autofix_rollback_total | Counter | reason | Rollback events |
| autofix_llm_calls_total | Counter | model, outcome | LLM API calls |
| autofix_llm_call_duration_seconds | Histogram | model | LLM call latency |
| autofix_validation_total | Counter | check_type, outcome | Validation checks |
| autofix_learning_outcomes_total | Counter | template, outcome | Learning system outcomes |

## Dashboard Screenshots

The dashboard provides:
- **Fix Attempts Card** - Total fix attempts count
- **Success Rate Card** - Visual progress bar with percentage
- **Queue Status Card** - Items currently in queue
- **Avg Duration Card** - Average fix time
- **By Severity Table** - Breakdown by severity level
- **By Model Table** - Breakdown by LLM model
- **Learning Stats Table** - Thompson sampling template effectiveness
- **Recent Activity Table** - Last 10 events with file, status, duration

## Notes

- Prometheus client library is optional (graceful fallback)
- Flask is optional (graceful fallback)
- Dashboard integrates with all existing monitoring components
- Metrics are thread-safe for concurrent recording
- HTTP server uses daemon threads for clean shutdown
- Dashboard auto-refreshes every 30 seconds

## Related Tasks

- TASKCARD-014: Fix Success Learning (provides learning stats)
- TASKCARD-015: Persistent Queue (provides queue metrics)
- TASKCARD-016: Sandbox & Secrets (integrated in validation metrics)
- TASKCARD-017: CI Integration (benefits from observability)
