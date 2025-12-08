"""Tests for telemetry and metrics collection.

DOCGEN:LLM-FIRST
Purpose: Comprehensive test suite for telemetry event logging and metrics aggregation
Usage: pytest tests/test_telemetry.py to validate telemetry functionality
Context: Ensures telemetry system correctly logs events and computes metrics
Dependencies: pytest, pathlib, json, tempfile, datetime
Returns: Test results showing telemetry correctness
"""

import json
import pytest
from pathlib import Path
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory

from src.telemetry import Telemetry, FixEvent


class TestFixEvent:
    """Test FixEvent dataclass.

    DOCGEN:LLM-FIRST
    Purpose: Validate FixEvent dataclass creation and serialization
    Usage: Run via pytest to test event data structure
    Context: Ensures events can be created and converted to dict correctly
    Dependencies: pytest, FixEvent
    Returns: Test results for FixEvent dataclass
    """

    def test_fix_event_creation(self):
        """Test creating a FixEvent with required fields.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixEvent can be instantiated with minimal required fields
        Usage: Called by pytest to test basic event creation
        Context: Validates dataclass constructor and default values
        Dependencies: FixEvent
        Returns: None (assertion-based test)
        """
        event = FixEvent(
            event_type='fix_attempt',
            timestamp='2025-01-05T10:00:00',
            file_path='src/test.py'
        )

        assert event.event_type == 'fix_attempt'
        assert event.timestamp == '2025-01-05T10:00:00'
        assert event.file_path == 'src/test.py'
        assert event.success is False
        assert event.metadata == {}

    def test_fix_event_with_all_fields(self):
        """Test creating a FixEvent with all fields populated.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixEvent can store all optional fields correctly
        Usage: Called by pytest to test complete event data
        Context: Validates all dataclass fields work as expected
        Dependencies: FixEvent
        Returns: None (assertion-based test)
        """
        event = FixEvent(
            event_type='fix_success',
            timestamp='2025-01-05T10:00:00',
            file_path='src/test.py',
            severity=3,
            handler='ollama_small',
            model_name='qwen2.5-coder:7b',
            success=True,
            duration=2.5,
            patch_size_lines=15,
            metadata={'extra': 'data'}
        )

        assert event.severity == 3
        assert event.handler == 'ollama_small'
        assert event.model_name == 'qwen2.5-coder:7b'
        assert event.success is True
        assert event.duration == 2.5
        assert event.patch_size_lines == 15
        assert event.metadata == {'extra': 'data'}


class TestTelemetryInitialization:
    """Test Telemetry initialization.

    DOCGEN:LLM-FIRST
    Purpose: Validate Telemetry class initialization and configuration
    Usage: Run via pytest to test telemetry setup
    Context: Ensures telemetry initializes with correct defaults and creates log directory
    Dependencies: pytest, Telemetry, tempfile
    Returns: Test results for initialization
    """

    def test_initialization_with_default_config(self):
        """Test Telemetry initialization with minimal config.

        DOCGEN:LLM-FIRST
        Purpose: Verify telemetry can initialize with empty config using defaults
        Usage: Called by pytest to test default configuration
        Context: Validates default log directory and metrics structure
        Dependencies: Telemetry, tempfile
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {
                'telemetry': {
                    'log_directory': tmpdir
                }
            }
            telemetry = Telemetry(config)

            assert telemetry.log_dir == Path(tmpdir)
            assert telemetry.log_dir.exists()
            assert telemetry.metrics['total_attempts'] == 0
            assert telemetry.metrics['total_successes'] == 0
            assert telemetry.metrics['total_failures'] == 0

    def test_log_directory_creation(self):
        """Test that log directory is created if it doesn't exist.

        DOCGEN:LLM-FIRST
        Purpose: Verify telemetry creates log directory on initialization
        Usage: Called by pytest to test directory creation
        Context: Ensures log directory setup works for new installations
        Dependencies: Telemetry, tempfile, pathlib
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            log_dir = Path(tmpdir) / 'nonexistent' / 'logs'
            config = {
                'telemetry': {
                    'log_directory': str(log_dir)
                }
            }
            telemetry = Telemetry(config)

            assert log_dir.exists()
            assert log_dir.is_dir()

    def test_log_file_path_format(self):
        """Test that log file path follows expected format.

        DOCGEN:LLM-FIRST
        Purpose: Verify log file naming follows YYYYMMDD date pattern
        Usage: Called by pytest to test file naming convention
        Context: Ensures daily log rotation works correctly
        Dependencies: Telemetry, datetime
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {
                'telemetry': {
                    'log_directory': tmpdir
                }
            }
            telemetry = Telemetry(config)

            today = datetime.now().strftime('%Y%m%d')
            expected_name = f"autofix_{today}.jsonl"

            assert telemetry.log_file.name == expected_name


class TestEventLogging:
    """Test event logging methods.

    DOCGEN:LLM-FIRST
    Purpose: Validate all event logging methods write correct data
    Usage: Run via pytest to test event logging
    Context: Ensures events are logged to JSONL and metrics updated
    Dependencies: pytest, Telemetry, json, pathlib
    Returns: Test results for event logging
    """

    def test_log_fix_attempt(self):
        """Test logging a fix attempt.

        DOCGEN:LLM-FIRST
        Purpose: Verify log_fix_attempt writes event to JSONL and updates metrics
        Usage: Called by pytest to test attempt logging
        Context: Validates attempt event structure and metric increments
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            telemetry.log_fix_attempt(
                file_path='src/test.py',
                severity=3,
                handler='ollama_small',
                model_name='qwen2.5-coder:7b'
            )

            # Check metrics updated
            assert telemetry.metrics['total_attempts'] == 1
            assert telemetry.metrics['by_severity'][3]['attempts'] == 1
            assert telemetry.metrics['by_handler']['ollama_small']['attempts'] == 1
            assert telemetry.metrics['by_model']['qwen2.5-coder:7b']['attempts'] == 1

            # Check event logged
            assert len(telemetry.events) == 1
            assert telemetry.events[0].event_type == 'fix_attempt'

            # Check JSONL file
            with open(telemetry.log_file, 'r') as f:
                line = f.readline()
                event_data = json.loads(line)
                assert event_data['event_type'] == 'fix_attempt'
                assert event_data['file_path'] == 'src/test.py'
                assert event_data['severity'] == 3

    def test_log_fix_success(self):
        """Test logging a successful fix.

        DOCGEN:LLM-FIRST
        Purpose: Verify log_fix_success updates success metrics and rates
        Usage: Called by pytest to test success logging
        Context: Validates success tracking and performance metrics
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log attempt first
            telemetry.log_fix_attempt('src/test.py', 3, 'ollama_small', 'qwen2.5-coder:7b')

            # Log success
            telemetry.log_fix_success(
                file_path='src/test.py',
                severity=3,
                handler='ollama_small',
                duration=2.5,
                model_name='qwen2.5-coder:7b',
                patch_size_lines=15
            )

            # Check metrics
            assert telemetry.metrics['total_successes'] == 1
            assert telemetry.metrics['by_severity'][3]['successes'] == 1
            assert telemetry.metrics['by_handler']['ollama_small']['successes'] == 1
            assert telemetry.metrics['by_model']['qwen2.5-coder:7b']['successes'] == 1

            # Check success rate
            assert telemetry.metrics['by_severity'][3]['success_rate'] == 100.0

            # Check performance metrics
            assert telemetry.metrics['performance']['avg_fix_duration'] == 2.5
            assert telemetry.metrics['performance']['min_fix_duration'] == 2.5
            assert telemetry.metrics['performance']['max_fix_duration'] == 2.5

            # Check file tracked
            assert 'src/test.py' in telemetry.metrics['files_modified']

    def test_log_fix_failure(self):
        """Test logging a failed fix.

        DOCGEN:LLM-FIRST
        Purpose: Verify log_fix_failure updates failure metrics and rates
        Usage: Called by pytest to test failure logging
        Context: Validates failure tracking and error message storage
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log attempt
            telemetry.log_fix_attempt('src/test.py', 3, 'ollama_small', 'qwen2.5-coder:7b')

            # Log failure
            telemetry.log_fix_failure(
                file_path='src/test.py',
                severity=3,
                handler='ollama_small',
                duration=1.2,
                error_message='Syntax error in generated code',
                model_name='qwen2.5-coder:7b'
            )

            # Check metrics
            assert telemetry.metrics['total_failures'] == 1
            assert telemetry.metrics['by_severity'][3]['failures'] == 1
            assert telemetry.metrics['by_handler']['ollama_small']['failures'] == 1
            assert telemetry.metrics['by_model']['qwen2.5-coder:7b']['failures'] == 1

            # Check success rate (0% with 1 attempt, 0 successes)
            assert telemetry.metrics['by_severity'][3]['success_rate'] == 0.0

            # Check event
            assert len(telemetry.events) == 2
            assert telemetry.events[1].error_message == 'Syntax error in generated code'

    def test_log_patch_rejection(self):
        """Test logging a patch rejection.

        DOCGEN:LLM-FIRST
        Purpose: Verify log_patch_rejection tracks rejection reasons
        Usage: Called by pytest to test rejection logging
        Context: Validates rejection tracking by reason category
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            telemetry.log_patch_rejection(
                file_path='src/test.py',
                severity=3,
                handler='ollama_small',
                rejection_reason='Patch too large: 45.0% > 30%',
                model_name='qwen2.5-coder:7b'
            )

            # Check metrics
            assert telemetry.metrics['patch_rejections']['total'] == 1
            assert telemetry.metrics['patch_rejections']['by_reason']['Patch too large: 45.0% > 30%'] == 1

            # Check event
            assert len(telemetry.events) == 1
            assert telemetry.events[0].rejection_reason == 'Patch too large: 45.0% > 30%'

    def test_log_test_failure(self):
        """Test logging a test failure.

        DOCGEN:LLM-FIRST
        Purpose: Verify log_test_failure tracks failure types
        Usage: Called by pytest to test test failure logging
        Context: Validates test failure classification tracking
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            telemetry.log_test_failure(
                file_path='src/test.py',
                severity=3,
                handler='ollama_small',
                failure_type='syntax_error',
                test_count=5,
                failed_test_count=2,
                model_name='qwen2.5-coder:7b'
            )

            # Check metrics
            assert telemetry.metrics['test_failures']['total'] == 1
            assert telemetry.metrics['test_failures']['by_type']['syntax_error'] == 1

            # Check event
            assert len(telemetry.events) == 1
            assert telemetry.events[0].failure_type == 'syntax_error'
            assert telemetry.events[0].test_count == 5
            assert telemetry.events[0].failed_test_count == 2


class TestMetricsAggregation:
    """Test metrics aggregation and calculation.

    DOCGEN:LLM-FIRST
    Purpose: Validate metrics computation logic (success rates, averages, etc.)
    Usage: Run via pytest to test metrics calculations
    Context: Ensures aggregated metrics are computed correctly
    Dependencies: pytest, Telemetry
    Returns: Test results for metrics aggregation
    """

    def test_success_rate_calculation(self):
        """Test success rate calculation with multiple events.

        DOCGEN:LLM-FIRST
        Purpose: Verify success rate computed correctly from attempts and successes
        Usage: Called by pytest to test rate calculation
        Context: Validates percentage calculation for success metrics
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # 3 attempts, 2 successes, 1 failure = 66.67% success rate
            for i in range(3):
                telemetry.log_fix_attempt(f'src/test{i}.py', 3, 'ollama_small', 'qwen2.5-coder:7b')

            telemetry.log_fix_success('src/test0.py', 3, 'ollama_small', 1.0, 'qwen2.5-coder:7b')
            telemetry.log_fix_success('src/test1.py', 3, 'ollama_small', 1.5, 'qwen2.5-coder:7b')
            telemetry.log_fix_failure('src/test2.py', 3, 'ollama_small', 0.5, 'Error', 'qwen2.5-coder:7b')

            # Check success rate (2/3 = 66.67%)
            success_rate = telemetry.metrics['by_severity'][3]['success_rate']
            assert abs(success_rate - 66.67) < 0.1

    def test_average_duration_calculation(self):
        """Test average duration calculation.

        DOCGEN:LLM-FIRST
        Purpose: Verify average fix duration computed correctly
        Usage: Called by pytest to test duration averaging
        Context: Validates performance metric calculation
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log 3 successful fixes with different durations
            durations = [1.0, 2.0, 3.0]
            for i, duration in enumerate(durations):
                telemetry.log_fix_attempt(f'src/test{i}.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
                telemetry.log_fix_success(f'src/test{i}.py', 3, 'ollama_small', duration, 'qwen2.5-coder:7b')

            # Average should be 2.0
            avg_duration = telemetry.metrics['performance']['avg_fix_duration']
            assert avg_duration == 2.0

    def test_model_performance_tracking(self):
        """Test per-model performance tracking.

        DOCGEN:LLM-FIRST
        Purpose: Verify metrics tracked separately for each Ollama model
        Usage: Called by pytest to test model-specific metrics
        Context: Validates model comparison metrics
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Use two different models
            telemetry.log_fix_attempt('src/test1.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_fix_success('src/test1.py', 3, 'ollama_small', 1.0, 'qwen2.5-coder:7b')

            telemetry.log_fix_attempt('src/test2.py', 4, 'ollama_large', 'deepseek-coder-v2:16b')
            telemetry.log_fix_success('src/test2.py', 4, 'ollama_large', 3.0, 'deepseek-coder-v2:16b')

            # Check model-specific metrics
            assert telemetry.metrics['by_model']['qwen2.5-coder:7b']['attempts'] == 1
            assert telemetry.metrics['by_model']['qwen2.5-coder:7b']['successes'] == 1
            assert telemetry.metrics['by_model']['qwen2.5-coder:7b']['avg_duration'] == 1.0

            assert telemetry.metrics['by_model']['deepseek-coder-v2:16b']['attempts'] == 1
            assert telemetry.metrics['by_model']['deepseek-coder-v2:16b']['successes'] == 1
            assert telemetry.metrics['by_model']['deepseek-coder-v2:16b']['avg_duration'] == 3.0

    def test_handler_performance_tracking(self):
        """Test per-handler performance tracking.

        DOCGEN:LLM-FIRST
        Purpose: Verify metrics tracked separately for each handler type
        Usage: Called by pytest to test handler-specific metrics
        Context: Validates routing strategy metrics
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Direct handler - 2 attempts, 2 successes
            telemetry.log_fix_attempt('src/test1.py', 1, 'direct')
            telemetry.log_fix_success('src/test1.py', 1, 'direct', 0.1)
            telemetry.log_fix_attempt('src/test2.py', 2, 'direct')
            telemetry.log_fix_success('src/test2.py', 2, 'direct', 0.2)

            # Ollama handler - 1 attempt, 0 successes
            telemetry.log_fix_attempt('src/test3.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_fix_failure('src/test3.py', 3, 'ollama_small', 1.0, 'Error', 'qwen2.5-coder:7b')

            # Check handler metrics
            assert telemetry.metrics['by_handler']['direct']['attempts'] == 2
            assert telemetry.metrics['by_handler']['direct']['successes'] == 2
            assert telemetry.metrics['by_handler']['direct']['success_rate'] == 100.0

            assert telemetry.metrics['by_handler']['ollama_small']['attempts'] == 1
            assert telemetry.metrics['by_handler']['ollama_small']['successes'] == 0
            assert telemetry.metrics['by_handler']['ollama_small']['success_rate'] == 0.0


class TestJSONLFormat:
    """Test JSONL log format.

    DOCGEN:LLM-FIRST
    Purpose: Validate JSONL log file format and structure
    Usage: Run via pytest to test log file format
    Context: Ensures logs can be parsed by external tools
    Dependencies: pytest, Telemetry, json
    Returns: Test results for JSONL format
    """

    def test_jsonl_one_object_per_line(self):
        """Test that JSONL has one JSON object per line.

        DOCGEN:LLM-FIRST
        Purpose: Verify each log line is a valid JSON object
        Usage: Called by pytest to test JSONL format compliance
        Context: Validates log format for parsing tools
        Dependencies: Telemetry, json
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log multiple events
            for i in range(5):
                telemetry.log_fix_attempt(f'src/test{i}.py', 3, 'ollama_small')

            # Read JSONL file
            with open(telemetry.log_file, 'r') as f:
                lines = f.readlines()

            # Verify 5 lines
            assert len(lines) == 5

            # Verify each line is valid JSON
            for line in lines:
                event_data = json.loads(line)
                assert 'event_type' in event_data
                assert 'timestamp' in event_data
                assert 'file_path' in event_data

    def test_jsonl_event_structure(self):
        """Test that JSONL events have expected structure.

        DOCGEN:LLM-FIRST
        Purpose: Verify event JSON contains all expected fields
        Usage: Called by pytest to test event schema
        Context: Validates event data structure for consumers
        Dependencies: Telemetry, json
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            telemetry.log_fix_success(
                file_path='src/test.py',
                severity=3,
                handler='ollama_small',
                duration=2.5,
                model_name='qwen2.5-coder:7b',
                patch_size_lines=15,
                metadata={'key': 'value'}
            )

            # Read event
            with open(telemetry.log_file, 'r') as f:
                event_data = json.loads(f.readline())

            # Verify structure
            assert event_data['event_type'] == 'fix_success'
            assert event_data['file_path'] == 'src/test.py'
            assert event_data['severity'] == 3
            assert event_data['handler'] == 'ollama_small'
            assert event_data['model_name'] == 'qwen2.5-coder:7b'
            assert event_data['success'] is True
            assert event_data['duration'] == 2.5
            assert event_data['patch_size_lines'] == 15
            assert event_data['metadata'] == {'key': 'value'}


class TestLogRotation:
    """Test log rotation by date.

    DOCGEN:LLM-FIRST
    Purpose: Validate daily log file rotation mechanism
    Usage: Run via pytest to test log rotation
    Context: Ensures logs rotate to new files daily
    Dependencies: pytest, Telemetry, datetime
    Returns: Test results for log rotation
    """

    def test_log_file_name_includes_date(self):
        """Test that log file name includes current date.

        DOCGEN:LLM-FIRST
        Purpose: Verify log file naming convention with date
        Usage: Called by pytest to test file naming
        Context: Validates daily rotation file naming
        Dependencies: Telemetry, datetime
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            today = datetime.now().strftime('%Y%m%d')
            assert today in telemetry.log_file.name
            assert telemetry.log_file.name.startswith('autofix_')
            assert telemetry.log_file.name.endswith('.jsonl')

    def test_multiple_events_same_file(self):
        """Test that multiple events on same day go to same file.

        DOCGEN:LLM-FIRST
        Purpose: Verify events written to same log file within a day
        Usage: Called by pytest to test log file consistency
        Context: Validates single-file logging per day
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log multiple events
            for i in range(10):
                telemetry.log_fix_attempt(f'src/test{i}.py', 3, 'ollama_small')

            # Verify all in same file
            with open(telemetry.log_file, 'r') as f:
                lines = f.readlines()

            assert len(lines) == 10


class TestMetricsExport:
    """Test metrics export functionality.

    DOCGEN:LLM-FIRST
    Purpose: Validate metrics export to JSON file
    Usage: Run via pytest to test export functionality
    Context: Ensures metrics can be exported for external analysis
    Dependencies: pytest, Telemetry, json
    Returns: Test results for metrics export
    """

    def test_export_metrics_to_json(self):
        """Test exporting metrics to JSON file.

        DOCGEN:LLM-FIRST
        Purpose: Verify metrics export creates valid JSON file
        Usage: Called by pytest to test export functionality
        Context: Validates external metrics export
        Dependencies: Telemetry, json
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log some events
            telemetry.log_fix_attempt('src/test.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_fix_success('src/test.py', 3, 'ollama_small', 2.5, 'qwen2.5-coder:7b')

            # Export metrics
            export_path = telemetry.export_metrics()

            # Verify file created
            assert export_path.exists()
            assert export_path.name.startswith('metrics_')
            assert export_path.name.endswith('.json')

            # Verify content
            with open(export_path, 'r') as f:
                metrics = json.load(f)

            assert metrics['total_attempts'] == 1
            assert metrics['total_successes'] == 1
            assert 'by_severity' in metrics
            assert 'by_handler' in metrics
            assert 'by_model' in metrics

    def test_export_metrics_custom_path(self):
        """Test exporting metrics to custom path.

        DOCGEN:LLM-FIRST
        Purpose: Verify metrics can be exported to specified file path
        Usage: Called by pytest to test custom export path
        Context: Validates export path configuration
        Dependencies: Telemetry, json, pathlib
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log event
            telemetry.log_fix_attempt('src/test.py', 3, 'ollama_small')

            # Export to custom path
            custom_path = Path(tmpdir) / 'custom_metrics.json'
            export_path = telemetry.export_metrics(custom_path)

            assert export_path == custom_path
            assert custom_path.exists()

    def test_metrics_serialization(self):
        """Test that metrics can be serialized to JSON.

        DOCGEN:LLM-FIRST
        Purpose: Verify all metric types serialize correctly to JSON
        Usage: Called by pytest to test serialization
        Context: Validates no serialization errors with complex metrics
        Dependencies: Telemetry, json
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log various events
            telemetry.log_fix_attempt('src/test1.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_fix_success('src/test1.py', 3, 'ollama_small', 2.5, 'qwen2.5-coder:7b')
            telemetry.log_patch_rejection('src/test2.py', 3, 'ollama_small', 'Patch too large')
            telemetry.log_test_failure('src/test3.py', 3, 'ollama_small', 'syntax_error')

            # Get metrics
            metrics = telemetry.get_metrics()

            # Should be serializable (no error should occur)
            json_str = json.dumps(metrics, default=str)
            assert len(json_str) > 0

            # Should contain expected data
            metrics_parsed = json.loads(json_str)
            assert metrics_parsed['total_attempts'] == 1
            assert metrics_parsed['patch_rejections']['total'] == 1
            assert metrics_parsed['test_failures']['total'] == 1


class TestComplexScenarios:
    """Test complex real-world scenarios.

    DOCGEN:LLM-FIRST
    Purpose: Validate telemetry in realistic usage patterns
    Usage: Run via pytest to test end-to-end scenarios
    Context: Ensures telemetry works correctly in production-like conditions
    Dependencies: pytest, Telemetry
    Returns: Test results for complex scenarios
    """

    def test_mixed_severity_levels(self):
        """Test metrics with multiple severity levels.

        DOCGEN:LLM-FIRST
        Purpose: Verify metrics tracked correctly across all severity levels
        Usage: Called by pytest to test multi-severity tracking
        Context: Validates severity-based aggregation
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Log events at different severity levels
            severities = [1, 2, 3, 4, 5]
            for sev in severities:
                telemetry.log_fix_attempt(f'src/test{sev}.py', sev, 'direct')
                telemetry.log_fix_success(f'src/test{sev}.py', sev, 'direct', 1.0)

            # Verify metrics for each severity
            for sev in severities:
                assert telemetry.metrics['by_severity'][sev]['attempts'] == 1
                assert telemetry.metrics['by_severity'][sev]['successes'] == 1
                assert telemetry.metrics['by_severity'][sev]['success_rate'] == 100.0

    def test_complete_fix_pipeline(self):
        """Test telemetry through complete fix pipeline.

        DOCGEN:LLM-FIRST
        Purpose: Verify telemetry captures all events in fix workflow
        Usage: Called by pytest to test end-to-end pipeline
        Context: Validates complete fix attempt lifecycle tracking
        Dependencies: Telemetry
        Returns: None (assertion-based test)
        """
        with TemporaryDirectory() as tmpdir:
            config = {'telemetry': {'log_directory': tmpdir}}
            telemetry = Telemetry(config)

            # Complete successful fix
            telemetry.log_fix_attempt('src/success.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_fix_success('src/success.py', 3, 'ollama_small', 2.5, 'qwen2.5-coder:7b', 15)

            # Fix with patch rejection
            telemetry.log_fix_attempt('src/rejected.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_patch_rejection('src/rejected.py', 3, 'ollama_small', 'Syntax error')

            # Fix with test failure
            telemetry.log_fix_attempt('src/testfail.py', 3, 'ollama_small', 'qwen2.5-coder:7b')
            telemetry.log_test_failure('src/testfail.py', 3, 'ollama_small', 'test_failure', 5, 2)
            telemetry.log_fix_failure('src/testfail.py', 3, 'ollama_small', 1.0, 'Tests failed')

            # Verify complete picture
            assert telemetry.metrics['total_attempts'] == 3
            assert telemetry.metrics['total_successes'] == 1
            assert telemetry.metrics['total_failures'] == 1
            assert telemetry.metrics['patch_rejections']['total'] == 1
            assert telemetry.metrics['test_failures']['total'] == 1
            assert len(telemetry.events) == 7
