"""Telemetry and metrics collection for the auto-fix system.

Comprehensive telemetry system for monitoring fix attempts, success rates,
model performance, and system health. Logs events in JSONL format for
efficient analysis and exports aggregated metrics.

DOCGEN:LLM-FIRST
Purpose: Track all fix attempts and provide metrics for monitoring auto-fix system performance
Usage: telemetry = Telemetry(config); telemetry.log_fix_attempt(event); metrics = telemetry.get_metrics()
Context: Core observability layer that enables system monitoring, debugging, and optimization
Dependencies: json, datetime, pathlib, dataclasses, typing, collections
Returns: Telemetry instance with event logging and metrics aggregation capabilities
"""

import json
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import Dict, List, Optional, Any
from collections import defaultdict


@dataclass
class FixEvent:
    """Telemetry event for a fix attempt.

    DOCGEN:LLM-FIRST
    Purpose: Encapsulate all data for a single fix attempt event for logging and metrics
    Usage: event = FixEvent(event_type='fix_attempt', file_path='src/module.py', severity=3)
    Context: Data container for fix events logged to JSONL and aggregated into metrics
    Dependencies: dataclasses, datetime, typing
    Returns: Dataclass instance with complete fix event metadata
    """
    event_type: str  # 'fix_attempt', 'fix_success', 'fix_failure', 'patch_rejection', 'test_failure'
    timestamp: str
    file_path: str
    severity: Optional[int] = None
    handler: Optional[str] = None  # 'direct', 'ollama_small', 'ollama_medium', 'ollama_large', 'manual'
    model_name: Optional[str] = None  # Ollama model used
    success: bool = False
    duration: Optional[float] = None  # seconds
    error_message: Optional[str] = None
    rejection_reason: Optional[str] = None
    failure_type: Optional[str] = None  # 'syntax_error', 'import_error', 'test_failure', 'timeout'
    patch_size_lines: Optional[int] = None
    test_count: Optional[int] = None
    failed_test_count: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class Telemetry:
    """Telemetry and metrics collection for monitoring the auto-fix system.

    DOCGEN:LLM-FIRST
    Purpose: Centralized telemetry system for logging events and computing aggregated metrics
    Usage: Initialize with config, call log_*() methods during fix pipeline, export metrics periodically
    Context: Core observability component that tracks system health and performance
    Dependencies: json, pathlib, datetime, collections for logging and aggregation
    Returns: Telemetry instance with event logging and metrics computation capabilities
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize telemetry system with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Configure telemetry log directory and initialize metrics tracking state
        Usage: telemetry = Telemetry(global_config) during system initialization
        Context: Sets up log file paths and initializes in-memory metrics aggregation
        Dependencies: pathlib.Path for log directory creation, Dict from config
        Returns: None (initializes instance state and creates log directory)

        Args:
            config: Global configuration with optional telemetry section
        """
        self.config = config
        telemetry_config = config.get('telemetry', {})

        # Log directory configuration
        log_dir = telemetry_config.get('log_dir', telemetry_config.get('log_directory', 'telemetry'))
        self.log_dir = Path(log_dir).expanduser()
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Current log file (date-based)
        self.log_file = self._get_log_file_path()

        # In-memory metrics aggregation
        self.events: List[FixEvent] = []
        self.metrics: Dict[str, Any] = self._init_metrics()

    def _get_log_file_path(self) -> Path:
        """Get path to current JSONL log file based on date.

        DOCGEN:LLM-FIRST
        Purpose: Generate date-based log file path for JSONL event storage
        Usage: Called internally by __init__ and log rotation logic
        Context: Implements daily log rotation by date-based file naming
        Dependencies: datetime for date formatting, pathlib.Path
        Returns: Path to JSONL log file for current date (e.g., autofix_20250105.jsonl)
        """
        today = datetime.now().strftime('%Y%m%d')
        return self.log_dir / f"autofix_{today}.jsonl"

    def _init_metrics(self) -> Dict[str, Any]:
        """Initialize empty metrics structure.

        DOCGEN:LLM-FIRST
        Purpose: Create initial metrics dictionary with all tracked counters and aggregations
        Usage: Called by __init__ to set up metrics tracking structure
        Context: Defines complete metrics schema for auto-fix system monitoring
        Dependencies: defaultdict for nested counter structures
        Returns: Dictionary with initialized metrics counters and aggregation structures
        """
        return {
            'total_attempts': 0,
            'total_successes': 0,
            'total_failures': 0,
            'by_severity': defaultdict(lambda: {
                'attempts': 0,
                'successes': 0,
                'failures': 0,
                'success_rate': 0.0
            }),
            'by_handler': defaultdict(lambda: {
                'attempts': 0,
                'successes': 0,
                'failures': 0,
                'success_rate': 0.0
            }),
            'by_model': defaultdict(lambda: {
                'attempts': 0,
                'successes': 0,
                'failures': 0,
                'success_rate': 0.0,
                'avg_duration': 0.0
            }),
            'patch_rejections': {
                'total': 0,
                'by_reason': defaultdict(int)
            },
            'test_failures': {
                'total': 0,
                'by_type': defaultdict(int)
            },
            'performance': {
                'avg_fix_duration': 0.0,
                'min_fix_duration': float('inf'),
                'max_fix_duration': 0.0,
                'total_fix_time': 0.0
            },
            'files_modified': set(),
            'session_start': datetime.now().isoformat(),
            'last_updated': datetime.now().isoformat()
        }

    def log_fix_attempt(
        self,
        file_path: str,
        severity: int,
        handler: str,
        model_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a fix attempt event.

        DOCGEN:LLM-FIRST
        Purpose: Record the start of a fix attempt with context and routing information
        Usage: telemetry.log_fix_attempt('src/module.py', severity=3, handler='ollama_small', model_name='qwen2.5-coder:7b')
        Context: Called at the beginning of fix pipeline to track attempt initiation
        Dependencies: FixEvent dataclass, _write_jsonl for persistence
        Returns: None (logs event to JSONL and updates in-memory metrics)

        Args:
            file_path: Path to file being fixed
            severity: Severity level (1-6)
            handler: Handler type ('direct', 'ollama_small', etc.)
            model_name: Ollama model name if using LLM handler
            metadata: Additional context data
        """
        event = FixEvent(
            event_type='fix_attempt',
            timestamp=datetime.now().isoformat(),
            file_path=file_path,
            severity=severity,
            handler=handler,
            model_name=model_name,
            metadata=metadata or {}
        )

        self._write_jsonl(event)
        self.events.append(event)

        # Update metrics
        self.metrics['total_attempts'] += 1
        self.metrics['by_severity'][severity]['attempts'] += 1
        self.metrics['by_handler'][handler]['attempts'] += 1
        if model_name:
            self.metrics['by_model'][model_name]['attempts'] += 1
        self.metrics['last_updated'] = datetime.now().isoformat()

    def log_fix_success(
        self,
        file_path: str,
        severity: int,
        handler: str,
        duration: float,
        model_name: Optional[str] = None,
        patch_size_lines: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a successful fix completion.

        DOCGEN:LLM-FIRST
        Purpose: Record successful fix completion with duration and patch details
        Usage: telemetry.log_fix_success('src/module.py', severity=3, handler='ollama_small', duration=2.5)
        Context: Called after patch validation and test success to record fix completion
        Dependencies: FixEvent dataclass, _write_jsonl, _update_metrics
        Returns: None (logs event and updates success rate metrics)

        Args:
            file_path: Path to file that was fixed
            severity: Severity level (1-6)
            handler: Handler type used
            duration: Time taken in seconds
            model_name: Ollama model name if applicable
            patch_size_lines: Number of lines changed
            metadata: Additional context data
        """
        event = FixEvent(
            event_type='fix_success',
            timestamp=datetime.now().isoformat(),
            file_path=file_path,
            severity=severity,
            handler=handler,
            model_name=model_name,
            success=True,
            duration=duration,
            patch_size_lines=patch_size_lines,
            metadata=metadata or {}
        )

        self._write_jsonl(event)
        self.events.append(event)

        # Update metrics
        self.metrics['total_successes'] += 1
        self.metrics['by_severity'][severity]['successes'] += 1
        self.metrics['by_handler'][handler]['successes'] += 1

        if model_name:
            self.metrics['by_model'][model_name]['successes'] += 1
            self._update_model_duration(model_name, duration)

        # Update performance metrics
        self._update_performance_metrics(duration)

        # Track modified files
        self.metrics['files_modified'].add(file_path)

        # Recalculate success rates
        self._recalculate_success_rates()
        self.metrics['last_updated'] = datetime.now().isoformat()

    def log_fix_failure(
        self,
        file_path: str,
        severity: int,
        handler: str,
        duration: float,
        error_message: str,
        model_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a failed fix attempt.

        DOCGEN:LLM-FIRST
        Purpose: Record fix failure with error details for debugging and metrics
        Usage: telemetry.log_fix_failure('src/module.py', severity=3, handler='ollama_small', duration=1.2, error_message='Syntax error')
        Context: Called when fix attempt fails at any stage (generation, validation, tests)
        Dependencies: FixEvent dataclass, _write_jsonl
        Returns: None (logs failure event and updates failure rate metrics)

        Args:
            file_path: Path to file where fix failed
            severity: Severity level (1-6)
            handler: Handler type used
            duration: Time taken before failure
            error_message: Description of failure reason
            model_name: Ollama model name if applicable
            metadata: Additional context data
        """
        event = FixEvent(
            event_type='fix_failure',
            timestamp=datetime.now().isoformat(),
            file_path=file_path,
            severity=severity,
            handler=handler,
            model_name=model_name,
            success=False,
            duration=duration,
            error_message=error_message,
            metadata=metadata or {}
        )

        self._write_jsonl(event)
        self.events.append(event)

        # Update metrics
        self.metrics['total_failures'] += 1
        self.metrics['by_severity'][severity]['failures'] += 1
        self.metrics['by_handler'][handler]['failures'] += 1

        if model_name:
            self.metrics['by_model'][model_name]['failures'] += 1
            self._update_model_duration(model_name, duration)

        # Recalculate success rates
        self._recalculate_success_rates()
        self.metrics['last_updated'] = datetime.now().isoformat()

    def log_patch_rejection(
        self,
        file_path: str,
        severity: int,
        handler: str,
        rejection_reason: str,
        model_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a patch rejection by Patch Guard.

        DOCGEN:LLM-FIRST
        Purpose: Record when Patch Guard rejects a generated fix for safety reasons
        Usage: telemetry.log_patch_rejection('src/module.py', severity=3, handler='ollama_small', rejection_reason='Patch too large')
        Context: Called when validation fails before applying patch
        Dependencies: FixEvent dataclass, _write_jsonl
        Returns: None (logs rejection and updates rejection reason counters)

        Args:
            file_path: Path to file where patch was rejected
            severity: Severity level (1-6)
            handler: Handler type used
            rejection_reason: Reason for rejection from Patch Guard
            model_name: Ollama model name if applicable
            metadata: Additional context data
        """
        event = FixEvent(
            event_type='patch_rejection',
            timestamp=datetime.now().isoformat(),
            file_path=file_path,
            severity=severity,
            handler=handler,
            model_name=model_name,
            success=False,
            rejection_reason=rejection_reason,
            metadata=metadata or {}
        )

        self._write_jsonl(event)
        self.events.append(event)

        # Update metrics
        self.metrics['patch_rejections']['total'] += 1
        self.metrics['patch_rejections']['by_reason'][rejection_reason] += 1
        self.metrics['last_updated'] = datetime.now().isoformat()

    def log_test_failure(
        self,
        file_path: str,
        severity: int,
        handler: str,
        failure_type: str,
        test_count: Optional[int] = None,
        failed_test_count: Optional[int] = None,
        model_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a test failure after applying fix.

        DOCGEN:LLM-FIRST
        Purpose: Record test failures with failure type classification for debugging
        Usage: telemetry.log_test_failure('src/module.py', severity=3, handler='ollama_small', failure_type='syntax_error')
        Context: Called when tests fail after patch application, triggers rollback
        Dependencies: FixEvent dataclass, _write_jsonl
        Returns: None (logs test failure and updates failure type counters)

        Args:
            file_path: Path to file where tests failed
            severity: Severity level (1-6)
            handler: Handler type used
            failure_type: Type of failure ('syntax_error', 'import_error', 'test_failure', 'timeout')
            test_count: Total number of tests run
            failed_test_count: Number of tests that failed
            model_name: Ollama model name if applicable
            metadata: Additional context data
        """
        event = FixEvent(
            event_type='test_failure',
            timestamp=datetime.now().isoformat(),
            file_path=file_path,
            severity=severity,
            handler=handler,
            model_name=model_name,
            success=False,
            failure_type=failure_type,
            test_count=test_count,
            failed_test_count=failed_test_count,
            metadata=metadata or {}
        )

        self._write_jsonl(event)
        self.events.append(event)

        # Update metrics
        self.metrics['test_failures']['total'] += 1
        self.metrics['test_failures']['by_type'][failure_type] += 1
        self.metrics['last_updated'] = datetime.now().isoformat()

    def get_metrics(self) -> Dict[str, Any]:
        """Get current aggregated metrics.

        DOCGEN:LLM-FIRST
        Purpose: Return complete metrics snapshot for monitoring and reporting
        Usage: metrics = telemetry.get_metrics() to get current system performance data
        Context: Called periodically for dashboards, CLI output, or metric export
        Dependencies: None (returns in-memory metrics state)
        Returns: Dictionary with all aggregated metrics including success rates and performance

        Returns:
            Dict with all aggregated metrics
        """
        # Convert defaultdicts to regular dicts for serialization
        serializable_metrics = self._make_serializable(self.metrics)
        return serializable_metrics

    def export_metrics(self, output_path: Optional[Path] = None) -> Path:
        """Export metrics to JSON file.

        DOCGEN:LLM-FIRST
        Purpose: Persist aggregated metrics to JSON file for external analysis
        Usage: path = telemetry.export_metrics() or telemetry.export_metrics(Path('metrics.json'))
        Context: Called for periodic metric snapshots or end-of-session export
        Dependencies: json.dump, pathlib.Path
        Returns: Path to exported JSON metrics file

        Args:
            output_path: Optional custom output path, defaults to log_dir/metrics_YYYYMMDD_HHMMSS.json

        Returns:
            Path to exported metrics file
        """
        if output_path is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = self.log_dir / f"metrics_{timestamp}.json"

        metrics = self.get_metrics()

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(metrics, f, indent=2, default=str)

        return output_path

    def _write_jsonl(self, event: FixEvent) -> None:
        """Write event to JSONL log file.

        DOCGEN:LLM-FIRST
        Purpose: Append event as JSON line to daily log file for persistent event storage
        Usage: Called internally by all log_*() methods to persist events
        Context: Implements JSONL format (one JSON object per line) for efficient log parsing
        Dependencies: json.dumps, pathlib.Path file operations
        Returns: None (writes to log file on disk)

        Args:
            event: FixEvent to log
        """
        # Check if log file needs rotation (date changed)
        current_log_file = self._get_log_file_path()
        if current_log_file != self.log_file:
            self.log_file = current_log_file

        # Convert event to dict and write as JSON line
        event_dict = asdict(event)

        with open(self.log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(event_dict, default=str) + '\n')

    def _update_performance_metrics(self, duration: float) -> None:
        """Update performance timing metrics.

        DOCGEN:LLM-FIRST
        Purpose: Maintain aggregated performance statistics (min, max, avg duration)
        Usage: Called internally by log_fix_success to update timing metrics
        Context: Tracks fix performance over time for optimization insights
        Dependencies: None (updates metrics dictionary)
        Returns: None (modifies self.metrics['performance'])

        Args:
            duration: Fix duration in seconds
        """
        perf = self.metrics['performance']
        perf['total_fix_time'] += duration
        perf['min_fix_duration'] = min(perf['min_fix_duration'], duration)
        perf['max_fix_duration'] = max(perf['max_fix_duration'], duration)

        # Calculate average (only for successful fixes)
        if self.metrics['total_successes'] > 0:
            perf['avg_fix_duration'] = perf['total_fix_time'] / self.metrics['total_successes']

    def _update_model_duration(self, model_name: str, duration: float) -> None:
        """Update per-model duration metrics.

        DOCGEN:LLM-FIRST
        Purpose: Track average duration for each Ollama model to compare performance
        Usage: Called internally by log_fix_success and log_fix_failure
        Context: Enables model performance comparison and optimization decisions
        Dependencies: None (updates metrics dictionary)
        Returns: None (modifies self.metrics['by_model'][model_name])

        Args:
            model_name: Ollama model name
            duration: Duration in seconds
        """
        model_metrics = self.metrics['by_model'][model_name]
        attempts = model_metrics['attempts']

        if attempts > 0:
            # Calculate new average using existing average and new duration
            current_total = model_metrics['avg_duration'] * (attempts - 1)
            model_metrics['avg_duration'] = (current_total + duration) / attempts

    def _recalculate_success_rates(self) -> None:
        """Recalculate success rates for all categories.

        DOCGEN:LLM-FIRST
        Purpose: Update success rate percentages after new successes or failures
        Usage: Called internally after logging success or failure events
        Context: Maintains accurate success rate metrics for monitoring
        Dependencies: None (updates metrics dictionary)
        Returns: None (modifies success_rate fields in metrics)
        """
        # By severity
        for severity, stats in self.metrics['by_severity'].items():
            if stats['attempts'] > 0:
                stats['success_rate'] = (stats['successes'] / stats['attempts']) * 100

        # By handler
        for handler, stats in self.metrics['by_handler'].items():
            if stats['attempts'] > 0:
                stats['success_rate'] = (stats['successes'] / stats['attempts']) * 100

        # By model
        for model, stats in self.metrics['by_model'].items():
            if stats['attempts'] > 0:
                stats['success_rate'] = (stats['successes'] / stats['attempts']) * 100

    def _make_serializable(self, obj: Any) -> Any:
        """Convert metrics structure to JSON-serializable format.

        DOCGEN:LLM-FIRST
        Purpose: Convert defaultdicts and sets to standard types for JSON export
        Usage: Called by get_metrics() and export_metrics() for serialization
        Context: Enables metric export to JSON by handling non-serializable types
        Dependencies: isinstance for type checking
        Returns: JSON-serializable version of metrics structure

        Args:
            obj: Object to make serializable

        Returns:
            Serializable version (dicts instead of defaultdicts, lists instead of sets)
        """
        if isinstance(obj, defaultdict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, set):
            return list(obj)
        else:
            return obj
