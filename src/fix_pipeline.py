"""Main fix pipeline orchestrator that integrates all components.

Coordinates the complete fix workflow from detection to application:
1. Severity classification (SeverityClassifier)
2. Git snapshot creation (GitManager)
3. Patch validation (PatchGuard)
4. Fix generation routing (SmartRouter)
5. Fix application (FixApplicator)
6. Test validation (TestRunner)
7. Commit or rollback based on results
8. Telemetry logging throughout (Telemetry)

DOCGEN:LLM-FIRST
Purpose: Orchestrate complete fix pipeline from violation detection to validated application
Usage: pipeline = FixPipeline(config); result = pipeline.execute_fix(file_path, violations)
Context: Main entry point for autonomous fix execution in production workflow
Dependencies: All core components (classifier, git, guard, router, applicator, runner, telemetry)
Returns: FixPipeline instance with execute_fix method for complete workflow
"""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Any, Optional

from src.config_loader import ConfigLoader
from src.severity_classifier import SeverityClassifier
from src.git_manager import GitManager
from src.patch_guard import PatchGuard
from src.smart_router import SmartRouter
from src.fix_applicator import FixApplicator, FilePatch
from src.test_runner import TestRunner
from src.telemetry import Telemetry
from src.direct_fixes import DirectFixer
from src.llm_fixer import LLMFixer
from src.notifications import NotificationManager


@dataclass
class PipelineResult:
    """Result of complete fix pipeline execution.

    DOCGEN:LLM-FIRST
    Purpose: Encapsulate complete pipeline execution results with detailed status
    Usage: result = PipelineResult(success=True, stage='test_validation', message='All tests passed')
    Context: Returned by execute_fix_pipeline to communicate outcome and details
    Dependencies: dataclasses
    Returns: Dataclass instance with success status, stage completed, and details
    """
    success: bool
    stage: str  # Stage where pipeline completed or failed
    message: str
    file_path: Optional[Path] = None
    severity: Optional[int] = None
    handler: Optional[str] = None
    duration: float = 0.0
    snapshot_id: Optional[str] = None
    error: Optional[str] = None


class FixPipeline:
    """Main orchestrator for the autonomous fix pipeline.

    DOCGEN:LLM-FIRST
    Purpose: Coordinate all components to execute complete fix workflow with safety gates
    Usage: pipeline = FixPipeline(config); result = pipeline.execute_fix(file_path, violations)
    Context: Central orchestration layer that implements WF-1 through WF-4 workflows
    Dependencies: All core components from TASKCARD-002 through TASKCARD-009
    Returns: FixPipeline instance configured with all necessary components
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize fix pipeline with all required components.

        DOCGEN:LLM-FIRST
        Purpose: Initialize all pipeline components with shared configuration
        Usage: pipeline = FixPipeline(config_dict) or FixPipeline() for defaults
        Context: Called at system startup to prepare complete fix infrastructure
        Dependencies: ConfigLoader, all component classes
        Returns: None (initializes instance state with all components)

        Args:
            config: Optional configuration dictionary, defaults to ConfigLoader
        """
        # Load configuration
        if config is None:
            config_loader = ConfigLoader()
            config = config_loader.get_all()

        self.config = config

        # Initialize all components
        print("[*] Initializing Fix Pipeline...")

        # Core components (in order of dependency)
        self.telemetry = Telemetry(config)
        print("  [+] Telemetry initialized")

        self.classifier = SeverityClassifier(config)
        print("  [+] Severity Classifier initialized")

        # Use project_root from config, fallback to cwd
        project_root_cfg = config.get('project_root')
        if project_root_cfg:
            self.project_root = Path(project_root_cfg)
        else:
            self.project_root = Path.cwd()

        self.git_manager = GitManager(
            project_root=self.project_root,
            strategy=config.get('git', {}).get('snapshot_strategy', 'lightweight')
        )
        print("  [+] Git Manager initialized")

        self.patch_guard = PatchGuard(config)
        print("  [+] Patch Guard initialized")

        self.fix_applicator = FixApplicator(self.git_manager)
        print("  [+] Fix Applicator initialized")

        self.test_runner = TestRunner({
            **config,
            'project_root': self.project_root
        })
        print("  [+] Test Runner initialized")

        # Fix generators
        self.direct_fixer = DirectFixer(config)
        print("  [+] Direct Fixer initialized")

        # Initialize LLM fixer if enabled
        self.llm_fixer = None
        if config.get('ollama', {}).get('enabled', True):
            try:
                self.llm_fixer = LLMFixer(config)
                print("  [+] LLM Fixer initialized")
            except Exception as e:
                print(f"  [!] LLM Fixer initialization failed: {e}")
                print("     AI-powered fixes will be unavailable")

        # Smart router (integrates all fixers)
        self.smart_router = SmartRouter(
            config=config,
            classifier=self.classifier,
            direct_fixer=self.direct_fixer,
            fix_applicator=self.fix_applicator,
            test_runner=self.test_runner,
            llm_fixer=self.llm_fixer
        )
        print("  [+] Smart Router initialized")

        # Notification manager for alerts
        self.notifications = NotificationManager(config)
        print("  [+] Notification Manager initialized")

        print("[+] Fix Pipeline ready\n")

    def _notify_result(self, result: PipelineResult) -> None:
        """Send notification based on pipeline result.

        DOCGEN:LLM-FIRST
        Purpose: Send appropriate notification after fix pipeline completes
        Usage: Called internally after execute_fix completes
        Context: Routes to notify_fix_applied, notify_fix_failed, or notify_rollback
        Dependencies: NotificationManager, PipelineResult
        Returns: None (sends notification asynchronously)
        """
        if not hasattr(self, 'notifications') or self.notifications is None:
            return

        if result.success:
            if result.file_path:
                self.notifications.notify_fix_applied(
                    file_path=result.file_path,
                    handler=result.handler or 'unknown'
                )
        else:
            if result.file_path:
                if result.stage == 'rollback':
                    self.notifications.notify_rollback(
                        file_path=result.file_path,
                        reason=result.error or result.message
                    )
                else:
                    self.notifications.notify_fix_failed(
                        file_path=result.file_path,
                        error=result.error or result.message
                    )

    def execute_fix(self, file_path: Path, violations: str) -> PipelineResult:
        """Execute complete fix pipeline for a file with violations.

        DOCGEN:LLM-FIRST
        Purpose: Main entry point for executing complete fix workflow from detection to commit
        Usage: result = pipeline.execute_fix(Path('src/module.py'), 'missing docstring on function foo')
        Context: Implements complete WF-1/WF-2/WF-3/WF-4 workflow with all safety gates
        Dependencies: All pipeline components and methods
        Returns: PipelineResult with success status, stage reached, and execution details

        Complete workflow:
        1. Classify severity
        2. Check fix attempt limits
        3. Create git snapshot
        4. Read file content
        5. Route to appropriate fixer
        6. Validate generated patch
        7. Apply fix atomically
        8. Run tests
        9. Commit or rollback
        10. Log telemetry

        Args:
            file_path: Path to file with violations
            violations: Description of violations to fix

        Returns:
            PipelineResult with execution outcome
        """
        start_time = time.time()

        print(f"\n{'='*60}")
        print(f"[>] Starting Fix Pipeline")
        print(f"{'='*60}")
        print(f"[i] File: {file_path}")
        print(f"[!] Violations: {violations[:100]}...")
        print()

        try:
            # Stage 1: Classify severity
            print("[1] Stage 1: Severity Classification")
            classification = self.classifier.classify(file_path, violations)
            print(f"  SEV-{classification.severity}: {classification.handler}")
            print(f"  Description: {classification.description[:80]}...")

            # Log fix attempt
            self.telemetry.log_fix_attempt(
                file_path=str(file_path),
                severity=classification.severity,
                handler=classification.handler,
                metadata={'violations': violations}
            )

            # Stage 2: Check fix attempt limits (loop prevention)
            print("\n[2] Stage 2: Fix Attempt Validation")
            should_fix, reason = self.classifier.should_attempt_fix(file_path, classification)
            if not should_fix:
                print(f"  [X] Fix blocked: {reason}")
                duration = time.time() - start_time
                self.telemetry.log_fix_failure(
                    file_path=str(file_path),
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    error_message=f"Fix blocked: {reason}"
                )
                return PipelineResult(
                    success=False,
                    stage='fix_attempt_validation',
                    message=f"Fix blocked: {reason}",
                    file_path=file_path,
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    error=reason
                )
            print(f"  [+] Fix attempt allowed: {reason}")

            # Stage 3: Create git snapshot
            print("\n[3] Stage 3: Git Snapshot")
            snapshot_id = self.git_manager.create_snapshot(
                file_path=file_path,
                reason=f"SEV-{classification.severity}: {violations[:50]}"
            )
            print(f"  [+] Snapshot created: {snapshot_id}")

            # Stage 4: Read file content
            print("\n[4] Stage 4: Read File Content")
            try:
                old_content = file_path.read_text(encoding='utf-8')
                print(f"  [+] Read {len(old_content)} characters")
            except Exception as e:
                print(f"  [-] Failed to read file: {e}")
                duration = time.time() - start_time
                self.telemetry.log_fix_failure(
                    file_path=str(file_path),
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    error_message=f"Failed to read file: {e}"
                )
                return PipelineResult(
                    success=False,
                    stage='read_file',
                    message=f"Failed to read file: {e}",
                    file_path=file_path,
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    snapshot_id=snapshot_id,
                    error=str(e)
                )

            # Stage 5: Generate fix via SmartRouter
            print("\n[5] Stage 5: Fix Generation")
            fix_result = self.smart_router.route_fix(
                file_path=file_path,
                classification=classification,
                old_content=old_content
            )

            if not fix_result.success:
                print(f"  [-] Fix generation failed: {fix_result.message}")
                duration = time.time() - start_time
                self.telemetry.log_fix_failure(
                    file_path=str(file_path),
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    error_message=fix_result.error or fix_result.message
                )
                # Rollback snapshot
                self.git_manager.rollback_snapshot(snapshot_id)
                return PipelineResult(
                    success=False,
                    stage='fix_generation',
                    message=fix_result.message,
                    file_path=file_path,
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    snapshot_id=snapshot_id,
                    error=fix_result.error
                )

            new_content = fix_result.content
            print(f"  [+] Fix generated by {fix_result.handler}")

            # Stage 6: Validate patch with PatchGuard
            print("\n[6] Stage 6: Patch Validation")
            validation = self.patch_guard.validate_patch(
                file_path=file_path,
                old_content=old_content,
                new_content=new_content
            )

            if not validation.valid:
                print(f"  [-] Patch rejected: {validation.reason}")
                duration = time.time() - start_time
                self.telemetry.log_patch_rejection(
                    file_path=str(file_path),
                    severity=classification.severity,
                    handler=classification.handler,
                    rejection_reason=validation.reason
                )
                # Rollback snapshot
                self.git_manager.rollback_snapshot(snapshot_id)
                return PipelineResult(
                    success=False,
                    stage='patch_validation',
                    message=f"Patch rejected: {validation.reason}",
                    file_path=file_path,
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    snapshot_id=snapshot_id,
                    error=validation.reason
                )
            print(f"  [+] Patch validated ({validation.severity})")

            # Stage 7: Apply fix atomically
            print("\n[7] Stage 7: Apply Fix")
            patch = FilePatch(
                file_path=file_path,
                old_content=old_content,
                new_content=new_content
            )

            apply_success = self.fix_applicator.apply_single_file(
                file_path=file_path,
                old_content=old_content,
                new_content=new_content
            )

            if not apply_success:
                print(f"  [-] Fix application failed")
                duration = time.time() - start_time
                self.telemetry.log_fix_failure(
                    file_path=str(file_path),
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    error_message="Fix application failed"
                )
                # Rollback already handled by FixApplicator
                return PipelineResult(
                    success=False,
                    stage='fix_application',
                    message="Fix application failed",
                    file_path=file_path,
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    snapshot_id=snapshot_id,
                    error="Atomic application failed"
                )
            print(f"  [+] Fix applied successfully")

            # Stage 8: Run tests
            print("\n[8] Stage 8: Test Validation")
            test_result = self.test_runner.run_tests(file_path)

            if not test_result.success:
                print(f"  [-] Tests failed: {test_result.failure_type}")
                if test_result.failed_tests:
                    print(f"     Failed: {', '.join(test_result.failed_tests[:3])}")

                duration = time.time() - start_time
                self.telemetry.log_test_failure(
                    file_path=str(file_path),
                    severity=classification.severity,
                    handler=classification.handler,
                    failure_type=test_result.failure_type or 'unknown',
                    test_count=len(test_result.failed_tests) if test_result.failed_tests else 0,
                    failed_test_count=len(test_result.failed_tests) if test_result.failed_tests else 0
                )

                # Rollback fix
                print("  [~] Rolling back fix...")
                self.git_manager.rollback_snapshot(snapshot_id)

                return PipelineResult(
                    success=False,
                    stage='test_validation',
                    message=f"Tests failed: {test_result.failure_type}",
                    file_path=file_path,
                    severity=classification.severity,
                    handler=classification.handler,
                    duration=duration,
                    snapshot_id=snapshot_id,
                    error=f"Test failure: {test_result.failure_type}"
                )
            print(f"  [+] Tests passed ({test_result.duration:.1f}s)")

            # Stage 9: Success - reset tracker and log
            print("\n[9] Stage 9: Finalization")
            duration = time.time() - start_time

            # Reset fix tracker for this file (successful fix)
            self.classifier.reset_tracker(file_path)
            print("  [+] Fix tracker reset")

            # Log success
            self.telemetry.log_fix_success(
                file_path=str(file_path),
                severity=classification.severity,
                handler=classification.handler,
                duration=duration,
                patch_size_lines=len(new_content.splitlines()) - len(old_content.splitlines())
            )

            print(f"\n{'='*60}")
            print(f"[+] Fix Pipeline Complete ({duration:.2f}s)")
            print(f"{'='*60}\n")

            result = PipelineResult(
                success=True,
                stage='complete',
                message="Fix applied and validated successfully",
                file_path=file_path,
                severity=classification.severity,
                handler=classification.handler,
                duration=duration,
                snapshot_id=snapshot_id
            )
            self._notify_result(result)
            return result

        except Exception as e:
            # Catch-all for unexpected errors
            print(f"\n[-] Unexpected error: {e}")
            duration = time.time() - start_time

            self.telemetry.log_fix_failure(
                file_path=str(file_path),
                severity=classification.severity if 'classification' in locals() else 0,
                handler='unknown',
                duration=duration,
                error_message=str(e)
            )

            # Attempt rollback if snapshot exists
            if 'snapshot_id' in locals():
                try:
                    self.git_manager.rollback_snapshot(snapshot_id)
                except Exception as rollback_error:
                    print(f"  [!] Rollback failed: {rollback_error}")

            result = PipelineResult(
                success=False,
                stage='error',
                message=f"Unexpected error: {e}",
                file_path=file_path,
                severity=classification.severity if 'classification' in locals() else 0,
                handler='unknown',
                duration=duration,
                snapshot_id=locals().get('snapshot_id'),
                error=str(e)
            )
            self._notify_result(result)
            return result

    def get_pipeline_stats(self) -> Dict[str, Any]:
        """Get statistics about pipeline execution.

        DOCGEN:LLM-FIRST
        Purpose: Return aggregated metrics from all pipeline components
        Usage: stats = pipeline.get_pipeline_stats()
        Context: Provides comprehensive view of system performance and health
        Dependencies: Telemetry, SeverityClassifier, SmartRouter, TestRunner
        Returns: Dictionary with metrics from all components

        Returns:
            Dict with pipeline statistics
        """
        return {
            'telemetry': self.telemetry.get_metrics(),
            'classifier': self.classifier.get_tracking_stats(),
            'router': self.smart_router.get_stats(),
            'git': {
                'is_git_repo': self.git_manager._is_git,
                'snapshot_strategy': self.git_manager.strategy
            }
        }

    def health_check(self) -> Dict[str, Any]:
        """Check health of all pipeline components.

        DOCGEN:LLM-FIRST
        Purpose: Verify all components are initialized and functioning
        Usage: health = pipeline.health_check()
        Context: Diagnostic method for system status monitoring
        Dependencies: All pipeline components
        Returns: Dictionary with health status of each component

        Returns:
            Dict with component health status
        """
        health = {
            'pipeline': 'healthy',
            'components': {}
        }

        # Check each component
        try:
            health['components']['telemetry'] = 'healthy' if self.telemetry else 'missing'
            health['components']['classifier'] = 'healthy' if self.classifier else 'missing'
            health['components']['git_manager'] = 'healthy' if self.git_manager else 'missing'
            health['components']['patch_guard'] = 'healthy' if self.patch_guard else 'missing'
            health['components']['fix_applicator'] = 'healthy' if self.fix_applicator else 'missing'
            health['components']['test_runner'] = 'healthy' if self.test_runner else 'missing'
            health['components']['direct_fixer'] = 'healthy' if self.direct_fixer else 'missing'
            health['components']['llm_fixer'] = 'healthy' if self.llm_fixer else 'unavailable'
            health['components']['smart_router'] = 'healthy' if self.smart_router else 'missing'

            # Check if git repo
            health['git_repository'] = self.git_manager._is_git

            # Check available direct fix tools
            if self.direct_fixer:
                health['direct_fix_tools'] = self.direct_fixer.get_available_tools()

            # Check LLM models if available
            if self.llm_fixer:
                try:
                    health['llm_models'] = self.llm_fixer.list_available_models()
                    health['gpu_info'] = self.llm_fixer.get_gpu_info()
                except Exception as e:
                    health['llm_error'] = str(e)

        except Exception as e:
            health['pipeline'] = 'unhealthy'
            health['error'] = str(e)

        return health


def execute_fix_pipeline(
    file_path: Path,
    violations: str,
    config: Optional[Dict[str, Any]] = None
) -> PipelineResult:
    """Standalone function to execute fix pipeline.

    DOCGEN:LLM-FIRST
    Purpose: Convenience function for one-off fix execution without managing pipeline instance
    Usage: result = execute_fix_pipeline(Path('src/module.py'), 'missing docstring')
    Context: Simplified interface for scripts and testing
    Dependencies: FixPipeline class
    Returns: PipelineResult with execution outcome

    Creates pipeline instance, executes fix, and returns result.
    Use this for one-off fixes or testing. For batch fixes, create
    a FixPipeline instance and reuse it.

    Args:
        file_path: Path to file with violations
        violations: Description of violations
        config: Optional configuration override

    Returns:
        PipelineResult with execution outcome
    """
    pipeline = FixPipeline(config)
    return pipeline.execute_fix(file_path, violations)
