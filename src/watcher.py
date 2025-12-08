"""
File watcher for the Auto-Fix System.

Monitors project directories for file changes and triggers automated fixes.
Integrates with EventQueue for throttled, safe fix processing.

DOCGEN:LLM-FIRST
Purpose: Monitor file system for changes and queue automated fixes
Usage: Instantiate FileWatcher with project path and call watch()
Context: Main entry point for file monitoring with event queue integration
Dependencies: logging, pathlib, ConfigLoader, EventQueue, subprocess
Returns: FileWatcher instance managing file system monitoring
"""

import argparse
import logging
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

from src.config_loader import ConfigLoader
from src.event_queue import EventQueue, FixEvent

logger = logging.getLogger(__name__)


class FileWatcher:
    """
    File system watcher for detecting code changes.

    Monitors project directories and triggers auto-fix pipeline when
    code quality issues are detected. Supports dry-run mode and git-aware filtering.

    DOCGEN:
    Purpose: Monitor file system for changes and trigger automated fix pipeline
    Usage: Instantiate with project path and start monitoring with watch()
    Context: Main entry point for file monitoring, will be expanded with watchdog integration
    Dependencies: pathlib, logging, ConfigLoader, subprocess
    Returns: FileWatcher instance for monitoring a project directory
    """

    def __init__(
        self,
        project_path: Path,
        config: Optional[ConfigLoader] = None,
        dry_run: bool = False
    ):
        """
        Initialize file watcher for a project directory.

        DOCGEN:LLM-FIRST
        Purpose: Initialize watcher with project path, config, event queue, and dry-run mode
        Usage: Create instance with project root path to monitor
        Context: Sets up watcher state, loads config, initializes event queue
        Dependencies: Path, ConfigLoader, EventQueue
        Returns: None (initializes instance state)

        Args:
            project_path: Path to project directory to watch
            config: Optional ConfigLoader instance (creates one if not provided)
            dry_run: If True, violations are logged but no fixes are applied
        """
        self.project_path = Path(project_path).resolve()
        self.config = config or ConfigLoader()
        self.dry_run = dry_run

        # Validate project path exists
        if not self.project_path.exists():
            raise ValueError(f"Project path does not exist: {self.project_path}")

        if not self.project_path.is_dir():
            raise ValueError(f"Project path is not a directory: {self.project_path}")

        logger.info(f"Initialized FileWatcher for: {self.project_path}")

        if self.dry_run:
            logger.info("DRY-RUN MODE: No fixes will be applied")

        # Load project-specific config if it exists
        project_config_path = self.project_path / '.autofix.yaml'
        if project_config_path.exists():
            logger.info(f"Found project config: {project_config_path}")
            self.config = ConfigLoader(project_config_path)

        # Load exclude patterns from config
        self.exclude_patterns: List[str] = self.config.get_nested(
            'watcher', 'exclude_patterns', default=['__pycache__', '*.pyc', '.git', 'node_modules']
        )

        # Initialize event queue with config settings (only if not dry-run)
        if not self.dry_run:
            self.event_queue = EventQueue(
                debounce_seconds=self.config.get_nested('queue', 'debounce_seconds', default=2.0),
                batch_mode=self.config.get_nested('queue', 'batch_mode', default=True),
                batch_wait_seconds=self.config.get_nested('queue', 'batch_wait_seconds', default=3.0),
                lock_dir=self.project_path / '.autofix' / 'locks'
            )
            self.event_queue.start()
            logger.info("Event queue started with debouncing and batch mode")
        else:
            self.event_queue = None
            logger.info("Event queue disabled in dry-run mode")

    def should_process_file(self, file_path: Path) -> bool:
        """Check if file should be processed.

        DOCGEN:LLM-FIRST
        Purpose: Determine if a file should be processed based on exclusion rules
        Usage: if watcher.should_process_file(path): process(path)
        Context: Filters out ignored files, .git directory, and binary files
        Dependencies: Path, _is_git_ignored, exclude_patterns
        Returns: True if file should be processed, False otherwise

        Args:
            file_path: Path to file to check

        Returns:
            True if file should be processed
        """
        # Resolve to absolute path
        file_path = Path(file_path).resolve()

        # Check if in .git directory
        if '.git' in file_path.parts:
            logger.debug(f"Skipping .git file: {file_path.name}")
            return False

        # Check if file matches exclude patterns
        for pattern in self.exclude_patterns:
            if file_path.match(pattern):
                logger.debug(f"Skipping excluded file: {file_path.name} (matches {pattern})")
                return False

        # Check .gitignore
        if self._is_git_ignored(file_path):
            logger.debug(f"Skipping gitignored file: {file_path.name}")
            return False

        # Only process Python files
        if file_path.suffix != '.py':
            logger.debug(f"Skipping non-Python file: {file_path.name}")
            return False

        return True

    def _is_git_ignored(self, file_path: Path) -> bool:
        """Check if file is ignored by .gitignore.

        DOCGEN:LLM-FIRST
        Purpose: Use git check-ignore to determine if file is gitignored
        Usage: Internal method called by should_process_file
        Context: Respects .gitignore to avoid processing build artifacts
        Dependencies: subprocess, git CLI
        Returns: True if file is gitignored, False otherwise

        Args:
            file_path: Path to file to check

        Returns:
            True if file is gitignored
        """
        try:
            result = subprocess.run(
                ['git', 'check-ignore', '-q', str(file_path)],
                capture_output=True,
                timeout=5,
                cwd=self.project_path
            )
            # Return code 0 means file is ignored
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError):
            # If git not available or times out, assume not ignored
            return False

    def on_file_changed(self, file_path: Path) -> Optional[dict]:
        """Handle file change event.

        DOCGEN:LLM-FIRST
        Purpose: Process file change and enqueue fix event if needed
        Usage: Called when file modification detected (future watchdog integration)
        Context: Entry point for file change events, validates and queues fixes
        Dependencies: Path, FixEvent, time, should_process_file
        Returns: Dict with event info in dry-run mode, None otherwise

        Args:
            file_path: Path to changed file

        Returns:
            Event info dict in dry-run mode, None in normal mode
        """
        file_path = Path(file_path).resolve()

        # Check if file should be processed (git-aware filtering)
        if not self.should_process_file(file_path):
            return None

        logger.info(f"File changed: {file_path.name}")

        # Run validation to detect violations
        violations = self._run_validation(file_path)
        if not violations:
            logger.debug(f"No violations found in {file_path.name}")
            return None

        # Classify severity
        severity = self._classify_severity(violations)

        # Dry-run mode: log what would happen but don't apply fixes
        if self.dry_run:
            logger.info(f"  [DRY-RUN] Would fix: {file_path.name} (SEV-{severity})")
            logger.info(f"  [DRY-RUN] Violations: {violations}")
            return {
                'file_path': str(file_path),
                'violations': violations,
                'severity': severity,
                'action': 'would_fix'
            }

        # Normal mode: create and enqueue fix event
        event = FixEvent(
            file_path=file_path,
            violations=violations,
            timestamp=time.time(),
            severity=severity,
            model_tier="fast" if severity <= 2 else "smart"
        )
        self.event_queue.enqueue(event)
        return None

    def _run_validation(self, file_path: Path) -> str:
        """Run validation on file to detect violations.

        DOCGEN:LLM-FIRST
        Purpose: Execute validation checks on file to find code quality issues
        Usage: Internal method called by on_file_changed
        Context: Integrates with Validator component for violation detection
        Dependencies: Validator (optional), flake8
        Returns: String describing violations found, empty string if none

        Args:
            file_path: Path to file to validate

        Returns:
            Violations description string
        """
        try:
            from src.validator import Validator
            config = self.config.merged_config if hasattr(self.config, 'merged_config') else {}
            validator = Validator(config)
            violations = validator.scan_file(file_path)
            if violations:
                return '; '.join(v.get('violation', str(v)) for v in violations)
            return ""
        except ImportError:
            # Validator not available, return empty
            return ""
        except Exception as e:
            logger.warning(f"Validation error for {file_path.name}: {e}")
            return ""

    def _classify_severity(self, violations: str) -> int:
        """Classify severity of violations.

        DOCGEN:LLM-FIRST
        Purpose: Determine severity level (1-6) based on violation content
        Usage: Internal method called by on_file_changed
        Context: Routes to appropriate fix handler based on severity
        Dependencies: SeverityClassifier
        Returns: Severity level 1-6

        Args:
            violations: String describing violations

        Returns:
            Severity level (1=formatting, 6=architecture)
        """
        try:
            from src.severity_classifier import SeverityClassifier
            config = self.config.merged_config if hasattr(self.config, 'merged_config') else {}
            classifier = SeverityClassifier(config)
            classification = classifier.classify(Path('temp.py'), violations)
            return classification.severity
        except ImportError:
            # Classifier not available, default to SEV-3
            return 3
        except Exception as e:
            logger.warning(f"Classification error: {e}")
            return 3

    def on_file_deleted(self, file_path: Path):
        """Handle file deletion event.

        DOCGEN:LLM-FIRST
        Purpose: Process file deletion and remove pending events
        Usage: Called when file deletion detected (future watchdog integration)
        Context: Cleans up queue and state for deleted files
        Dependencies: Path
        Returns: None (removes pending events)

        Args:
            file_path: Path to deleted file
        """
        logger.info(f"File deleted: {file_path.name}")

        if self.dry_run:
            logger.info(f"  [DRY-RUN] Would remove pending events for: {file_path.name}")
            return

        if self.event_queue:
            self.event_queue.remove_pending(file_path)

    def watch(self) -> None:
        """
        Start watching for file changes.

        DOCGEN:LLM-FIRST
        Purpose: Begin monitoring file system for changes in project directory
        Usage: Call to start the main watch loop (blocking operation)
        Context: Main execution loop with event queue integration
        Dependencies: time, ConfigLoader, EventQueue
        Returns: None (runs indefinitely until interrupted)
        """
        mode_str = "[DRY-RUN] " if self.dry_run else ""
        logger.info(f"{mode_str}Starting file watcher...")
        logger.info("Configuration loaded:")
        logger.info(f"  - GPU enabled: {self.config.get_nested('gpu', 'enabled', default=True)}")
        logger.info(f"  - Safety checks: {self.config.get_nested('safety', 'require_git_snapshot', default=True)}")
        logger.info(f"  - Lazy model loading: {self.config.get_nested('ollama', 'lazy_load', default=True)}")
        logger.info(f"  - Dry-run mode: {self.dry_run}")

        if self.event_queue:
            logger.info(f"  - Event queue: debounce={self.event_queue.debounce_seconds}s, batch_mode={self.event_queue.batch_mode}")
        else:
            logger.info("  - Event queue: disabled (dry-run mode)")

        logger.info("[+] File watcher initialized")
        logger.info(f"{mode_str}Watching directory: %s", self.project_path)
        logger.info("Press Ctrl+C to stop...")

        try:
            # Skeleton: Just wait for interruption
            # In future taskcards, this will be replaced with watchdog event loop
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Watcher stopped by user")

    def stop(self) -> None:
        """
        Stop the file watcher.

        DOCGEN:LLM-FIRST
        Purpose: Gracefully stop file monitoring and cleanup resources
        Usage: Call to stop watcher and event queue during shutdown
        Context: Cleanup method for graceful shutdown
        Dependencies: EventQueue
        Returns: None (stops monitoring and event queue)
        """
        logger.info("Stopping file watcher...")
        if self.event_queue:
            self.event_queue.stop()
            logger.info("Event queue stopped")
        else:
            logger.info("No event queue to stop (dry-run mode)")


def main():
    """
    Main entry point for the file watcher.

    DOCGEN:
    Purpose: CLI entry point for starting the file watcher application
    Usage: Run as script with project path argument: python watcher.py /path/to/project [--dry-run]
    Context: Handles command line arguments and starts watcher
    Dependencies: sys, Path, ConfigLoader, FileWatcher, argparse
    Returns: None (exits with status code)
    """
    parser = argparse.ArgumentParser(
        description='ArtifactGuard File Watcher - Monitor project for code quality issues'
    )
    parser.add_argument(
        'project_path',
        type=Path,
        help='Path to project directory to watch'
    )
    parser.add_argument(
        '--dry-run', '-n',
        action='store_true',
        help='Dry-run mode: detect violations but do not apply fixes'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )

    args = parser.parse_args()

    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    try:
        watcher = FileWatcher(args.project_path, dry_run=args.dry_run)
        watcher.watch()
    except KeyboardInterrupt:
        logger.info("Watcher interrupted by user")
        sys.exit(0)
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Watcher failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
