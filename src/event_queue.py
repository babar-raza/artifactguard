"""Event queue with throttling and global lock.

Ensures fixes are processed one at a time and prevents rapid-fire chaos.
Optionally persists events to disk for crash recovery via PersistentQueue.

DOCGEN:LLM-FIRST
Purpose: Provide event queue with debouncing, batching, file-level locking, and optional persistence
Usage: Create EventQueue instance, start(), enqueue FixEvent objects
Context: Prevents race conditions and model thrashing during auto-fix operations
Dependencies: time, queue, threading, pathlib, dataclasses, core.file_lock, persistent_queue
Returns: Thread-safe event queue for processing fix events sequentially
"""

import time
import queue
import threading
import logging
from pathlib import Path
from typing import Optional, Dict, List, Callable
from dataclasses import dataclass, field
from datetime import datetime

from src.core.file_lock import file_lock
from src.persistent_queue import PersistentQueue, QueuedEvent

logger = logging.getLogger(__name__)


@dataclass
class FixEvent:
    """Represents a fix request event.

    DOCGEN:LLM-FIRST
    Purpose: Encapsulate all data needed to process a single fix request
    Usage: Create with file_path, violations, timestamp for queuing
    Context: Data structure passed through event queue to fix pipeline
    Dependencies: pathlib, dataclasses
    Returns: FixEvent instance with file, violations, severity, and model tier

    Attributes:
        file_path: Path to file requiring fixes
        violations: String containing validation errors/warnings
        timestamp: Unix timestamp when event was created
        severity: Severity level (1=critical, 5=minor), default 3
        model_tier: Model to use ("fast"=7B, "smart"=16B+), default "fast"
        metadata: Optional dict for additional context
    """
    file_path: Path
    violations: str
    timestamp: float
    severity: int = 3  # Default severity
    model_tier: str = "fast"  # "fast" (7B) or "smart" (16B+)
    metadata: Dict = field(default_factory=dict)


class EventQueue:
    """Thread-safe event queue with throttling, global lock, and optional persistence.

    Implements:
    - Global lock: Only one fix runs at a time
    - Debouncing: Prevents processing same file too frequently
    - Batch mode: Waits for edit pause before processing
    - File-level locks: Cross-process safety (watcher vs MCP)
    - Model affinity batching: Groups by model tier to minimize VRAM swaps
    - Deletion handling: Removes deleted files from queue
    - Disk persistence: Optional crash recovery via PersistentQueue
    - Stuck event recovery: Automatic recovery of interrupted events on startup

    DOCGEN:LLM-FIRST
    Purpose: Manage fix event queue with throttling, safe concurrent access, and crash recovery
    Usage: Instantiate with persistent=True for crash recovery, call start(), enqueue FixEvent objects
    Context: Central orchestrator preventing rapid-fire fixes and race conditions
    Dependencies: queue, threading, pathlib, core.file_lock, time, PersistentQueue
    Returns: EventQueue instance managing background processing thread with optional persistence
    """

    def __init__(
        self,
        debounce_seconds: float = 2.0,
        batch_mode: bool = True,
        batch_wait_seconds: float = 3.0,
        lock_dir: Optional[Path] = None,
        persistent: bool = False,
        persistent_queue_path: Optional[Path] = None,
        fix_callback: Optional[Callable[[FixEvent], bool]] = None
    ):
        """Initialize event queue.

        DOCGEN:LLM-FIRST
        Purpose: Initialize event queue with configurable throttling and optional persistence
        Usage: Create with desired debounce and batch settings, enable persistence for crash recovery
        Context: Sets up thread-safe queue, locks, processing state, and optional disk persistence
        Dependencies: queue, threading, pathlib, PersistentQueue
        Returns: None (initializes instance state)

        Args:
            debounce_seconds: Minimum time between processing same file
            batch_mode: If True, wait for edit pause before processing
            batch_wait_seconds: Pause duration to trigger batch processing
            lock_dir: Directory for lock files (default: .autofix/locks)
            persistent: Enable disk persistence for crash recovery
            persistent_queue_path: Path to persistent queue file (default: ~/.autofix/queue.json)
            fix_callback: Optional callback function to process fixes (receives FixEvent, returns success bool)
        """
        self.queue = queue.Queue()
        self.lock = threading.Lock()  # Global lock: one fix at a time
        self.last_processed: Dict[Path, float] = {}
        self.debounce_seconds = debounce_seconds
        self.batch_mode = batch_mode
        self.batch_wait_seconds = batch_wait_seconds
        self.running = False
        self.worker_thread: Optional[threading.Thread] = None
        self.fix_callback = fix_callback

        # File-level locks for cross-process safety
        if lock_dir is None:
            lock_dir = Path('.autofix/locks')
        self.lock_dir = lock_dir
        self.lock_dir.mkdir(parents=True, exist_ok=True)

        # Track pending events by file path for deletion handling
        self._pending_events: Dict[Path, FixEvent] = {}
        self._pending_lock = threading.Lock()

        # Persistent queue for crash recovery
        self.persistent = persistent
        self._persistent_queue: Optional[PersistentQueue] = None
        if persistent:
            self._persistent_queue = PersistentQueue(
                queue_path=persistent_queue_path,
                max_retries=3,
                stuck_timeout_minutes=5
            )
            logger.info("[+] Persistence enabled for crash recovery")

        logger.info(f"EventQueue initialized: debounce={debounce_seconds}s, "
                   f"batch_mode={batch_mode}, batch_wait={batch_wait_seconds}s, "
                   f"persistent={persistent}")

    def start(self):
        """Start queue processor thread.

        DOCGEN:LLM-FIRST
        Purpose: Launch background thread to process queued events, recover stuck events if persistent
        Usage: Call once after initialization to begin processing
        Context: Starts daemon thread running _process_queue loop, recovers crash-interrupted events
        Dependencies: threading, PersistentQueue
        Returns: None (starts background thread)
        """
        if self.running:
            logger.warning("EventQueue already running")
            return

        # Recover stuck events from previous crash if persistence enabled
        if self._persistent_queue:
            recovered = self._persistent_queue.recover_stuck_events()
            if recovered > 0:
                logger.info(f"[*] Recovered {recovered} stuck event(s) from previous session")
                # Re-enqueue recovered events to in-memory queue
                self._reload_pending_events()

        self.running = True
        self.worker_thread = threading.Thread(target=self._process_queue, daemon=True)
        self.worker_thread.start()
        logger.info("[+] Event queue started")

    def _reload_pending_events(self):
        """Reload pending events from persistent queue to in-memory queue.

        DOCGEN:LLM-FIRST
        Purpose: Sync pending events from disk to in-memory queue after recovery
        Usage: Called internally after recovering stuck events on startup
        Context: Ensures recovered events are processed by the worker thread
        Dependencies: PersistentQueue
        Returns: None (populates in-memory queue)
        """
        if not self._persistent_queue:
            return

        pending = self._persistent_queue.get_all_events(status="pending")
        for queued_event in pending:
            # Convert QueuedEvent to FixEvent
            fix_event = FixEvent(
                file_path=Path(queued_event.file_path),
                violations=queued_event.violation,
                timestamp=queued_event.timestamp,
                severity=queued_event.severity,
                metadata={"persistent_id": queued_event.id}
            )
            self.queue.put(fix_event)
            with self._pending_lock:
                self._pending_events[fix_event.file_path] = fix_event

        if pending:
            logger.info(f"[*] Reloaded {len(pending)} pending event(s) from persistent queue")

    def stop(self):
        """Stop queue processor.

        DOCGEN:LLM-FIRST
        Purpose: Gracefully shutdown queue processing and cleanup resources
        Usage: Call during application shutdown to stop background thread
        Context: Stops worker thread and waits for completion
        Dependencies: threading
        Returns: None (stops background thread)
        """
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=5)
        logger.info("[STOP] Event queue stopped")

    def enqueue(self, event: FixEvent) -> bool:
        """Add event to queue if not debounced.

        DOCGEN:LLM-FIRST
        Purpose: Add fix event to queue with debounce check, persist to disk if enabled
        Usage: Call with FixEvent when file changes detected
        Context: Checks debounce timer before queuing to prevent duplicate processing
        Dependencies: time, queue, PersistentQueue
        Returns: True if event was queued, False if debounced

        Args:
            event: FixEvent to process

        Returns:
            bool: True if event was queued, False if debounced
        """
        now = time.time()
        last_time = self.last_processed.get(event.file_path, 0)

        # Debounce check
        if now - last_time < self.debounce_seconds:
            logger.info(f"[skip] Skipping {event.file_path.name} (debounced)")
            return False

        # Persist to disk if enabled
        persistent_id = None
        if self._persistent_queue:
            queued_event = QueuedEvent(
                file_path=str(event.file_path),
                violation=event.violations,
                severity=event.severity,
                timestamp=event.timestamp
            )
            self._persistent_queue.enqueue(queued_event)
            persistent_id = queued_event.id
            event.metadata["persistent_id"] = persistent_id

        # Track pending event for deletion handling
        with self._pending_lock:
            self._pending_events[event.file_path] = event

        self.queue.put(event)
        logger.info(f"[+] Queued: {event.file_path.name} (queue size: {self.queue.qsize()})")
        return True

    def remove_pending(self, file_path: Path):
        """Remove pending events for deleted file.

        DOCGEN:LLM-FIRST
        Purpose: Remove queued events for a file that was deleted
        Usage: Call when file deletion detected to prevent processing stale events
        Context: Prevents FileNotFoundError when processing deleted files
        Dependencies: threading, pathlib
        Returns: None (removes pending events from internal tracking)

        Args:
            file_path: Path to deleted file
        """
        with self._pending_lock:
            if file_path in self._pending_events:
                del self._pending_events[file_path]
                logger.info(f"[-]️  Removed pending events for deleted file: {file_path.name}")

        # Also clear from last_processed to allow re-processing if file recreated
        if file_path in self.last_processed:
            del self.last_processed[file_path]

    def _get_file_lock_path(self, file_path: Path) -> Path:
        """Get lock file path for given source file.

        DOCGEN:LLM-FIRST
        Purpose: Generate lock file path for a source file
        Usage: Called internally to get lock file path before acquiring lock
        Context: Maps source files to lock files in lock directory
        Dependencies: pathlib
        Returns: Path to lock file in lock directory

        Args:
            file_path: Path to source file

        Returns:
            Path: Lock file path
        """
        # Use file name + hash of full path to handle duplicate names
        import hashlib
        path_hash = hashlib.md5(str(file_path.absolute()).encode()).hexdigest()[:8]
        lock_file = self.lock_dir / f"{file_path.stem}_{path_hash}.lock"
        return lock_file

    def _process_queue(self):
        """Main queue processing loop (runs in thread).

        DOCGEN:LLM-FIRST
        Purpose: Background thread loop processing queued events
        Usage: Runs automatically in background thread after start()
        Context: Implements batch mode, model affinity batching, and safe processing
        Dependencies: queue, threading, time, file_lock
        Returns: None (runs until self.running is False)
        """
        while self.running:
            try:
                if self.batch_mode:
                    # Batch mode: collect events and sort by model tier
                    events = self._collect_batch()
                    if not events:
                        continue

                    # Process batch with model affinity (minimize VRAM swaps)
                    for event in events:
                        if not self.running:
                            break
                        self._process_single_event(event)
                else:
                    # Non-batch mode: process events one at a time
                    try:
                        event = self.queue.get(timeout=1.0)
                        self._process_single_event(event)
                        self.queue.task_done()
                    except queue.Empty:
                        continue

            except Exception as e:
                logger.error(f"[-] Queue processing error: {e}", exc_info=True)

    def _collect_batch(self) -> List[FixEvent]:
        """Collect pending events and sort by model tier.

        DOCGEN:LLM-FIRST
        Purpose: Collect pending events with batch wait and sort by model tier
        Usage: Called internally in batch mode to gather events before processing
        Context: Implements batch wait logic and model affinity batching
        Dependencies: queue, time
        Returns: List of FixEvent objects sorted by model tier

        Returns:
            List[FixEvent]: Events sorted by (model_tier, timestamp)
        """
        # Wait for first event
        try:
            first_event = self.queue.get(timeout=1.0)
        except queue.Empty:
            return []

        events = [first_event]

        # Wait for pause in activity (batch_wait_seconds)
        batch_start = time.time()
        while time.time() - batch_start < self.batch_wait_seconds:
            try:
                event = self.queue.get(timeout=0.1)
                events.append(event)
                # Reset batch timer on new event
                batch_start = time.time()
            except queue.Empty:
                # Check if we've waited long enough
                if time.time() - batch_start >= self.batch_wait_seconds:
                    break

        # Sort by model tier (all "fast" first, then "smart") to minimize VRAM swaps
        events.sort(key=lambda e: (e.model_tier, e.timestamp))
        logger.info(f"[*] Collected batch of {len(events)} events")

        return events

    def _process_single_event(self, event: FixEvent):
        """Process single event with global and file-level locks.

        DOCGEN:LLM-FIRST
        Purpose: Process one fix event with proper locking and safety checks
        Usage: Called internally to process each event from queue
        Context: Acquires global and file locks before calling fix pipeline
        Dependencies: threading, file_lock, pathlib
        Returns: None (processes event or logs errors)

        Args:
            event: FixEvent to process
        """
        # Check if file was deleted
        with self._pending_lock:
            if event.file_path not in self._pending_events:
                logger.info(f"⏭️  Skipping deleted file: {event.file_path.name}")
                return

        # Check if file still exists
        if not event.file_path.exists():
            logger.warning(f"[!]  File no longer exists: {event.file_path}")
            self.remove_pending(event.file_path)
            return

        # Global lock: only one fix at a time
        with self.lock:
            logger.info(f"\n[2] Global lock acquired for: {event.file_path.name}")

            # File-level lock: prevent concurrent edits (watcher vs MCP)
            lock_file_path = self._get_file_lock_path(event.file_path)
            try:
                with file_lock(lock_file_path):
                    logger.info(f"[*] File lock acquired: {event.file_path.name}")
                    self._process_event(event)
                    self.last_processed[event.file_path] = time.time()

                    # Remove from pending tracking
                    with self._pending_lock:
                        if event.file_path in self._pending_events:
                            del self._pending_events[event.file_path]

            except Exception as e:
                logger.error(f"[-] Failed to process {event.file_path.name}: {e}", exc_info=True)
            finally:
                logger.info(f"[unlock] Global lock released\n")

    def _process_event(self, event: FixEvent):
        """Process single fix event (calls fix pipeline).

        DOCGEN:LLM-FIRST
        Purpose: Execute fix pipeline for a single event, sync with persistent queue
        Usage: Called internally after locks acquired to run actual fix
        Context: Calls fix_callback if provided, marks completion/failure in persistent queue
        Dependencies: fix_callback, PersistentQueue
        Returns: None (executes fix or logs placeholder message)

        Args:
            event: FixEvent to process
        """
        logger.info(f"[*] Processing fix for: {event.file_path.name}")
        logger.info(f"   Severity: {event.severity}, Model: {event.model_tier}")
        logger.info(f"   Violations: {event.violations[:100]}...")

        persistent_id = event.metadata.get("persistent_id")
        success = False

        try:
            # Call fix callback if provided
            if self.fix_callback:
                success = self.fix_callback(event)
            else:
                # Placeholder: Just log for now
                logger.info(f"[*] No fix_callback configured, skipping actual fix")
                success = True

            # Update persistent queue
            if self._persistent_queue and persistent_id:
                if success:
                    self._persistent_queue.complete(persistent_id)
                    logger.info(f"[+] Fix completed for: {event.file_path.name}")
                else:
                    will_retry = self._persistent_queue.fail(persistent_id, "Fix callback returned False")
                    if will_retry:
                        logger.info(f"[!] Fix failed, will retry: {event.file_path.name}")
                    else:
                        logger.warning(f"[-] Fix failed (max retries): {event.file_path.name}")
            else:
                logger.info(f"[+] Fix completed for: {event.file_path.name}")

        except Exception as e:
            logger.error(f"[-] Fix error for {event.file_path.name}: {e}")
            if self._persistent_queue and persistent_id:
                self._persistent_queue.fail(persistent_id, str(e))

    def get_queue_size(self) -> int:
        """Get current queue size.

        DOCGEN:LLM-FIRST
        Purpose: Return number of pending events in queue
        Usage: Call to monitor queue depth for debugging or metrics
        Context: Useful for monitoring queue backlog
        Dependencies: queue
        Returns: Integer count of pending events

        Returns:
            int: Number of events in queue
        """
        return self.queue.qsize()

    def is_running(self) -> bool:
        """Check if queue is running.

        DOCGEN:LLM-FIRST
        Purpose: Return whether queue processor is currently running
        Usage: Call to check queue status before operations
        Context: Useful for health checks and monitoring
        Dependencies: None
        Returns: True if running, False otherwise

        Returns:
            bool: True if queue is running
        """
        return self.running

    def get_persistent_stats(self) -> Optional[Dict[str, int]]:
        """Get statistics from persistent queue.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve persistent queue statistics for monitoring
        Usage: stats = queue.get_persistent_stats()
        Context: Used for dashboard and telemetry when persistence enabled
        Dependencies: PersistentQueue
        Returns: Dict with counts by status, or None if persistence disabled

        Returns:
            Dict with counts by status (total, pending, processing, completed, failed)
            or None if persistence is not enabled
        """
        if self._persistent_queue:
            return self._persistent_queue.get_stats()
        return None

    def cleanup_completed(self, max_age_hours: int = 24) -> int:
        """Clean up old completed events from persistent queue.

        DOCGEN:LLM-FIRST
        Purpose: Remove old completed events to prevent queue file growth
        Usage: removed = queue.cleanup_completed(max_age_hours=48)
        Context: Maintenance operation, can be called periodically or on shutdown
        Dependencies: PersistentQueue
        Returns: Number of events removed

        Args:
            max_age_hours: Remove events older than this many hours

        Returns:
            Number of events removed, 0 if persistence disabled
        """
        if self._persistent_queue:
            return self._persistent_queue.cleanup_completed(max_age_hours)
        return 0
