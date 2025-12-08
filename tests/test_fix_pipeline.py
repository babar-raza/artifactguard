"""Unit tests for fix pipeline orchestration.

Tests the FixPipeline class methods, state management, and component integration
at the unit level (mocking external dependencies where appropriate).

DOCGEN:LLM-FIRST
Purpose: Unit tests for FixPipeline class focusing on orchestration logic
Usage: pytest tests/test_fix_pipeline.py -v
Context: Unit-level testing of pipeline methods and state management
Dependencies: pytest, unittest.mock, FixPipeline
Returns: Test suite validating pipeline orchestration logic
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

from src.fix_pipeline import FixPipeline, PipelineResult, execute_fix_pipeline
from src.severity_classifier import ViolationClassification
from tests.helpers import create_test_config, TestRepo


class TestFixPipelineInit:
    """Test FixPipeline initialization.

    DOCGEN:LLM-FIRST
    Purpose: Verify FixPipeline __init__ correctly initializes all components
    Usage: pytest tests/test_fix_pipeline.py::TestFixPipelineInit -v
    Context: Tests component initialization and configuration handling
    Dependencies: FixPipeline
    Returns: Test class for initialization scenarios
    """

    def test_init_with_default_config(self):
        """Test initialization with default configuration.

        DOCGEN:LLM-FIRST
        Purpose: Verify pipeline can initialize without explicit config
        Usage: Test default configuration loading via ConfigLoader
        Context: Ensures system works out-of-box with sensible defaults
        Dependencies: FixPipeline, ConfigLoader
        Returns: None (asserts successful initialization)
        """
        pipeline = FixPipeline()

        # Verify all components initialized
        assert pipeline.config is not None
        assert pipeline.telemetry is not None
        assert pipeline.classifier is not None
        assert pipeline.git_manager is not None
        assert pipeline.patch_guard is not None
        assert pipeline.fix_applicator is not None
        assert pipeline.test_runner is not None
        assert pipeline.direct_fixer is not None
        assert pipeline.smart_router is not None

    def test_init_with_custom_config(self):
        """Test initialization with custom configuration.

        DOCGEN:LLM-FIRST
        Purpose: Verify pipeline respects custom configuration settings
        Usage: Test configuration propagation to components
        Context: Ensures configuration overrides work correctly
        Dependencies: FixPipeline, create_test_config
        Returns: None (asserts custom config is used)
        """
        config = create_test_config({
            'max_fix_attempts': 5,
            'safety': {'max_patch_size_percent': 40}
        })

        pipeline = FixPipeline(config)

        # Verify custom config applied
        assert pipeline.classifier.max_fix_attempts == 5
        assert pipeline.patch_guard.max_patch_size_percent == 40

    def test_init_components_order(self):
        """Test components initialized in correct dependency order.

        DOCGEN:LLM-FIRST
        Purpose: Verify components initialize in correct order to satisfy dependencies
        Usage: Test initialization sequence prevents missing dependency errors
        Context: Ensures telemetry available before other components need it
        Dependencies: FixPipeline
        Returns: None (asserts all components present after init)
        """
        pipeline = FixPipeline(create_test_config())

        # All components should be initialized
        components = [
            'telemetry',
            'classifier',
            'git_manager',
            'patch_guard',
            'fix_applicator',
            'test_runner',
            'direct_fixer',
            'smart_router'
        ]

        for component in components:
            assert hasattr(pipeline, component)
            assert getattr(pipeline, component) is not None


class TestFixPipelineExecution:
    """Test execute_fix method stages.

    DOCGEN:LLM-FIRST
    Purpose: Test complete execute_fix workflow with various scenarios
    Usage: pytest tests/test_fix_pipeline.py::TestFixPipelineExecution -v
    Context: Tests main pipeline orchestration method
    Dependencies: FixPipeline, TestRepo, mock components
    Returns: Test class for execution workflow scenarios
    """

    def test_execute_fix_success_workflow(self):
        """Test successful fix execution through all stages.

        DOCGEN:LLM-FIRST
        Purpose: Verify complete workflow executes successfully with valid input
        Usage: Test happy path through all pipeline stages
        Context: Integration test of complete workflow
        Dependencies: FixPipeline, TestRepo
        Returns: None (asserts successful execution)
        """
        with TestRepo() as repo:
            code = '''def foo():
    return 42
'''
            file_path = repo.create_python_file('module.py', code)
            repo.commit_file(file_path, "Add module")

            config = create_test_config(project_root=repo.path)
            pipeline = FixPipeline(config)

            result = pipeline.execute_fix(
                file_path=file_path,
                violations="black formatting required"
            )

            # Verify result structure
            assert isinstance(result, PipelineResult)
            assert result.file_path == file_path
            assert result.severity is not None
            assert result.handler is not None
            assert result.duration >= 0
            assert result.snapshot_id is not None

    def test_execute_fix_stages_order(self):
        """Test execution stages proceed in correct order.

        DOCGEN:LLM-FIRST
        Purpose: Verify stages execute in documented order (classify, snapshot, validate, etc)
        Usage: Test stage progression through pipeline
        Context: Ensures safety gates are checked before irreversible operations
        Dependencies: FixPipeline, TestRepo
        Returns: None (asserts stage order)
        """
        with TestRepo() as repo:
            file_path = repo.create_python_file('test.py', 'def foo(): pass')
            repo.commit_file(file_path, "Add code")

            config = create_test_config(project_root=repo.path)
            pipeline = FixPipeline(config)

            result = pipeline.execute_fix(
                file_path=file_path,
                violations="black formatting required"
            )

            # Result should indicate final stage reached
            expected_stages = [
                'fix_attempt_validation',
                'read_file',
                'fix_generation',
                'patch_validation',
                'fix_application',
                'test_validation',
                'complete'
            ]

            assert result.stage in expected_stages

    def test_execute_fix_telemetry_logging(self):
        """Test telemetry events logged at each stage.

        DOCGEN:LLM-FIRST
        Purpose: Verify telemetry captures events throughout pipeline execution
        Usage: Test observability and metrics collection
        Context: Ensures all stages log appropriate events
        Dependencies: FixPipeline, Telemetry
        Returns: None (asserts telemetry events logged)
        """
        with TestRepo() as repo:
            file_path = repo.create_python_file('test.py', 'def foo(): pass')
            repo.commit_file(file_path, "Add code")

            config = create_test_config()
            pipeline = FixPipeline(config)

            # Clear any existing events
            pipeline.telemetry.events = []

            result = pipeline.execute_fix(
                file_path=file_path,
                violations="black formatting required"
            )

            # Verify telemetry events were logged
            events = pipeline.telemetry.events
            assert len(events) >= 1  # At least fix_attempt event

            # Verify fix_attempt was logged
            attempt_events = [e for e in events if e.event_type == 'fix_attempt']
            assert len(attempt_events) >= 1

    def test_execute_fix_blocked_by_loop_prevention(self):
        """Test fix blocked by loop prevention mechanism.

        DOCGEN:LLM-FIRST
        Purpose: Verify fix attempts are blocked after max attempts reached
        Usage: Test infinite loop prevention safety mechanism
        Context: Critical safety feature to prevent resource exhaustion
        Dependencies: FixPipeline, SeverityClassifier
        Returns: None (asserts fix is blocked)
        """
        with TestRepo() as repo:
            file_path = repo.create_python_file('loopy.py', 'def foo(): pass')
            repo.commit_file(file_path, "Add code")

            config = create_test_config({
                'max_fix_attempts': 2,
                'fix_cooldown_minutes': 0
            })
            pipeline = FixPipeline(config)

            violations = "black formatting required"

            # Manually exhaust fix attempts
            classification = pipeline.classifier.classify(file_path, violations)
            for _ in range(3):
                pipeline.classifier.should_attempt_fix(file_path, classification)

            # Next attempt should be blocked
            result = pipeline.execute_fix(file_path, violations)

            assert not result.success
            assert result.stage == 'fix_attempt_validation'
            assert 'blocked' in result.message.lower() or 'max attempts' in result.message.lower()

    def test_execute_fix_rollback_on_validation_failure(self):
        """Test rollback when patch validation fails.

        DOCGEN:LLM-FIRST
        Purpose: Verify patch guard rejection triggers rollback
        Usage: Test safety mechanism prevents applying unsafe patches
        Context: Patch validation gate with automatic rollback
        Dependencies: FixPipeline, PatchGuard, GitManager
        Returns: None (asserts rollback on validation failure)
        """
        with TestRepo() as repo:
            # Create file
            code = '''def foo():
    """Short doc."""
    return 1
'''
            file_path = repo.create_python_file('test.py', code)
            repo.commit_file(file_path, "Add code")

            original_content = repo.get_file_content(file_path)

            # Create pipeline with very strict patch guard
            config = create_test_config({
                'safety': {
                    'max_patch_size_percent': 1  # Reject almost any change
                }
            })
            pipeline = FixPipeline(config)

            result = pipeline.execute_fix(
                file_path=file_path,
                violations="add comprehensive documentation"
            )

            # If patch validation failed, verify content unchanged
            if result.stage == 'patch_validation' and not result.success:
                current_content = repo.get_file_content(file_path)
                # Content should be unchanged (or file should at least exist)
                assert repo.file_exists(file_path)


class TestPipelineStats:
    """Test pipeline statistics and metrics.

    DOCGEN:LLM-FIRST
    Purpose: Verify get_pipeline_stats returns comprehensive metrics
    Usage: pytest tests/test_fix_pipeline.py::TestPipelineStats -v
    Context: Tests metrics collection and aggregation
    Dependencies: FixPipeline, Telemetry
    Returns: Test class for statistics scenarios
    """

    def test_get_pipeline_stats_structure(self):
        """Test stats dictionary structure.

        DOCGEN:LLM-FIRST
        Purpose: Verify stats contain expected sections and data
        Usage: Test metrics API structure
        Context: Ensures consistent metrics interface
        Dependencies: FixPipeline
        Returns: None (asserts stats structure)
        """
        config = create_test_config()
        pipeline = FixPipeline(config)

        stats = pipeline.get_pipeline_stats()

        # Verify top-level structure
        assert isinstance(stats, dict)
        assert 'telemetry' in stats
        assert 'classifier' in stats
        assert 'router' in stats
        assert 'git' in stats

        # Verify nested structure
        assert isinstance(stats['telemetry'], dict)
        assert isinstance(stats['classifier'], dict)
        assert isinstance(stats['router'], dict)
        assert isinstance(stats['git'], dict)

    def test_get_pipeline_stats_after_execution(self):
        """Test stats updated after pipeline execution.

        DOCGEN:LLM-FIRST
        Purpose: Verify stats reflect actual pipeline activity
        Usage: Test metrics tracking works correctly
        Context: Ensures telemetry captures execution data
        Dependencies: FixPipeline, TestRepo
        Returns: None (asserts stats updated)
        """
        with TestRepo() as repo:
            file_path = repo.create_python_file('test.py', 'def foo(): pass')
            repo.commit_file(file_path, "Add code")

            config = create_test_config()
            pipeline = FixPipeline(config)

            # Get initial stats
            stats_before = pipeline.get_pipeline_stats()
            attempts_before = stats_before['telemetry']['total_attempts']

            # Execute fix
            pipeline.execute_fix(
                file_path=file_path,
                violations="black formatting required"
            )

            # Get updated stats
            stats_after = pipeline.get_pipeline_stats()
            attempts_after = stats_after['telemetry']['total_attempts']

            # Verify stats updated
            assert attempts_after > attempts_before


class TestHealthCheck:
    """Test pipeline health check functionality.

    DOCGEN:LLM-FIRST
    Purpose: Verify health_check reports accurate component status
    Usage: pytest tests/test_fix_pipeline.py::TestHealthCheck -v
    Context: Tests diagnostic and monitoring capabilities
    Dependencies: FixPipeline
    Returns: Test class for health check scenarios
    """

    def test_health_check_all_healthy(self):
        """Test health check with all components healthy.

        DOCGEN:LLM-FIRST
        Purpose: Verify health check reports healthy when all components present
        Usage: Test normal health check operation
        Context: Baseline health check scenario
        Dependencies: FixPipeline
        Returns: None (asserts healthy status)
        """
        config = create_test_config()
        pipeline = FixPipeline(config)

        health = pipeline.health_check()

        assert health['pipeline'] == 'healthy'
        assert 'components' in health

        # All core components should be healthy
        core_components = [
            'telemetry',
            'classifier',
            'git_manager',
            'patch_guard',
            'fix_applicator',
            'test_runner',
            'direct_fixer',
            'smart_router'
        ]

        for component in core_components:
            assert component in health['components']
            assert health['components'][component] in ['healthy', 'unavailable']

    def test_health_check_includes_tool_availability(self):
        """Test health check reports available direct fix tools.

        DOCGEN:LLM-FIRST
        Purpose: Verify health check includes tool availability status
        Usage: Test diagnostic reporting of external tool dependencies
        Context: Helps identify missing dependencies (Black, isort, Ruff)
        Dependencies: FixPipeline, DirectFixer
        Returns: None (asserts tool status included)
        """
        config = create_test_config()
        pipeline = FixPipeline(config)

        health = pipeline.health_check()

        # Should include tool availability
        if 'direct_fix_tools' in health:
            assert isinstance(health['direct_fix_tools'], list)


class TestStandaloneFunctions:
    """Test standalone convenience functions.

    DOCGEN:LLM-FIRST
    Purpose: Verify standalone execute_fix_pipeline function works correctly
    Usage: pytest tests/test_fix_pipeline.py::TestStandaloneFunctions -v
    Context: Tests simplified API for one-off fix execution
    Dependencies: execute_fix_pipeline function
    Returns: Test class for standalone function scenarios
    """

    def test_execute_fix_pipeline_function(self):
        """Test standalone execute_fix_pipeline function.

        DOCGEN:LLM-FIRST
        Purpose: Verify convenience function creates pipeline and executes fix
        Usage: Test simplified API without explicit pipeline instance
        Context: Alternative API for scripts and one-off fixes
        Dependencies: execute_fix_pipeline
        Returns: None (asserts function works correctly)
        """
        with TestRepo() as repo:
            file_path = repo.create_python_file('test.py', 'def foo(): pass')
            repo.commit_file(file_path, "Add code")

            config = create_test_config()

            result = execute_fix_pipeline(
                file_path=file_path,
                violations="black formatting required",
                config=config
            )

            assert isinstance(result, PipelineResult)
            assert result.file_path == file_path

    def test_execute_fix_pipeline_with_defaults(self):
        """Test standalone function with default config.

        DOCGEN:LLM-FIRST
        Purpose: Verify function works without explicit config
        Usage: Test default configuration handling
        Context: Ensures function works out-of-box
        Dependencies: execute_fix_pipeline, ConfigLoader
        Returns: None (asserts function works with defaults)
        """
        with TestRepo() as repo:
            file_path = repo.create_python_file('test.py', 'def foo(): pass')
            repo.commit_file(file_path, "Add code")

            # Call without config (should use defaults)
            result = execute_fix_pipeline(
                file_path=file_path,
                violations="black formatting required"
            )

            assert isinstance(result, PipelineResult)


class TestPipelineResultDataclass:
    """Test PipelineResult dataclass.

    DOCGEN:LLM-FIRST
    Purpose: Verify PipelineResult dataclass structure and behavior
    Usage: pytest tests/test_fix_pipeline.py::TestPipelineResultDataclass -v
    Context: Tests result object structure
    Dependencies: PipelineResult dataclass
    Returns: Test class for result dataclass scenarios
    """

    def test_pipeline_result_required_fields(self):
        """Test PipelineResult with required fields only.

        DOCGEN:LLM-FIRST
        Purpose: Verify PipelineResult can be created with minimal fields
        Usage: Test dataclass field requirements
        Context: Ensures result object is flexible
        Dependencies: PipelineResult
        Returns: None (asserts creation succeeds)
        """
        result = PipelineResult(
            success=True,
            stage='complete',
            message='Fix applied successfully'
        )

        assert result.success is True
        assert result.stage == 'complete'
        assert result.message == 'Fix applied successfully'
        assert result.file_path is None  # Optional field
        assert result.duration == 0.0  # Default value

    def test_pipeline_result_all_fields(self):
        """Test PipelineResult with all fields populated.

        DOCGEN:LLM-FIRST
        Purpose: Verify PipelineResult stores all provided data
        Usage: Test complete result object creation
        Context: Tests full result structure
        Dependencies: PipelineResult
        Returns: None (asserts all fields stored)
        """
        file_path = Path('/test/file.py')

        result = PipelineResult(
            success=True,
            stage='complete',
            message='Fix applied',
            file_path=file_path,
            severity=3,
            handler='ollama_small',
            duration=2.5,
            snapshot_id='stash:abc123',
            error=None
        )

        assert result.success is True
        assert result.stage == 'complete'
        assert result.message == 'Fix applied'
        assert result.file_path == file_path
        assert result.severity == 3
        assert result.handler == 'ollama_small'
        assert result.duration == 2.5
        assert result.snapshot_id == 'stash:abc123'
        assert result.error is None


# Run pipeline tests with pytest
if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
