"""Disk-backed event queue for crash recovery.

Persists fix events to survive crashes and restarts, with graceful
recovery of interrupted operations.

DOCGEN:LLM-FIRST
Purpose: Persist fix events to disk for crash recovery and resume
Usage: queue = PersistentQueue(path); queue.enqueue(event); event = queue.dequeue()
Context: Critical infrastructure for system resilience during crashes
Dependencies: json, pathlib, dataclasses, uuid, time, contextlib
Returns: PersistentQueue instance with persistent event storage
"""

import json
import logging
import os
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class QueuedEvent:
    """A queued auto-fix event.

    DOCGEN:LLM-FIRST
    Purpose: Data container for fix events with status tracking
    Usage: Created when violations detected, passed through queue lifecycle
    Context: Core data structure for persistent queue system
    Dependencies: dataclasses, uuid, time
    Returns: QueuedEvent instance with event metadata
    """

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    file_path: str = ""
    violation: str = ""
    severity: int = 3  # Default SEV-3
    status: str = "pending"  # pending, processing, completed, failed
    retries: int = 0
    started_at: Optional[float] = None
    error_message: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QueuedEvent":
        """Create event from dictionary."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return asdict(self)


class FileLock:
    """Cross-platform file locking.

    DOCGEN:LLM-FIRST
    Purpose: Provide thread-safe file access across platforms
    Usage: with FileLock(path): ... operations ...
    Context: Ensures single-writer access to queue file
    Dependencies: msvcrt (Windows), fcntl (Unix)
    Returns: FileLock instance usable as context manager
    """

    def __init__(self, lock_path: Path):
        """Initialize lock with path."""
        self.lock_path = lock_path
        self.lock_file = None

    def __enter__(self):
        """Acquire lock."""
        self.lock_file = open(self.lock_path, "w")

        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(self.lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_EX)

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Release lock."""
        if self.lock_file:
            if sys.platform == "win32":
                import msvcrt
                try:
                    msvcrt.locking(self.lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                except Exception:
                    pass
            else:
                import fcntl
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_UN)

            self.lock_file.close()
            self.lock_file = None

        return False


class PersistentQueue:
    """Thread-safe persistent queue for fix events.

    DOCGEN:LLM-FIRST
    Purpose: Disk-backed event queue with crash recovery
    Usage: queue = PersistentQueue(path); queue.enqueue(event)
    Context: Central queue for all fix operations with persistence
    Dependencies: json, pathlib, FileLock, QueuedEvent
    Returns: PersistentQueue instance with CRUD operations
    """

    DEFAULT_PATH = Path.home() / ".autofix" / "queue.json"

    def __init__(
        self,
        queue_path: Optional[Path] = None,
        max_retries: int = 3,
        stuck_timeout_minutes: int = 5,
    ):
        """Initialize persistent queue.

        DOCGEN:LLM-FIRST
        Purpose: Configure queue with path and retry settings
        Usage: PersistentQueue() or PersistentQueue(custom_path)
        Context: Called once at startup to initialize queue
        Dependencies: Path
        Returns: None (initializes instance state)

        Args:
            queue_path: Path to queue JSON file. Uses default if None.
            max_retries: Maximum retry attempts before marking failed.
            stuck_timeout_minutes: Minutes before processing event is considered stuck.
        """
        self.queue_path = queue_path or self.DEFAULT_PATH
        self.queue_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.queue_path.with_suffix(".lock")
        self.max_retries = max_retries
        self.stuck_timeout_seconds = stuck_timeout_minutes * 60

        # Initialize empty queue file if doesn't exist
        if not self.queue_path.exists():
            self._save([])

        logger.info(f"[*] PersistentQueue initialized at: {self.queue_path}")

    @contextmanager
    def _lock(self):
        """Context manager for file locking."""
        lock = FileLock(self.lock_path)
        try:
            lock.__enter__()
            yield
        finally:
            lock.__exit__(None, None, None)

    def _load(self) -> List[QueuedEvent]:
        """Load events from disk."""
        try:
            with open(self.queue_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return [QueuedEvent.from_dict(e) for e in data]
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _save(self, events: List[QueuedEvent]) -> None:
        """Save events to disk."""
        with open(self.queue_path, "w", encoding="utf-8") as f:
            json.dump([e.to_dict() for e in events], f, indent=2)

    def enqueue(self, event: QueuedEvent) -> None:
        """Add event to queue.

        DOCGEN:LLM-FIRST
        Purpose: Add new fix event to persistent queue
        Usage: queue.enqueue(QueuedEvent(...))
        Context: Called when new violation detected
        Dependencies: QueuedEvent, FileLock
        Returns: None (modifies queue file)

        Args:
            event: Event to add to queue
        """
        with self._lock():
            events = self._load()

            # Check for duplicate (same file + violation)
            for existing in events:
                if (
                    existing.file_path == event.file_path
                    and existing.violation == event.violation
                    and existing.status in ("pending", "processing")
                ):
                    logger.debug(f"[*] Duplicate event skipped: {event.file_path}")
                    return

            events.append(event)
            self._save(events)
            logger.debug(f"[+] Enqueued: {event.file_path} ({event.violation})")

    def dequeue(self) -> Optional[QueuedEvent]:
        """Get next pending event and mark as processing.

        DOCGEN:LLM-FIRST
        Purpose: Get next event for processing, mark as in-progress
        Usage: event = queue.dequeue(); if event: process(event)
        Context: Called by worker to get next fix job
        Dependencies: QueuedEvent, FileLock, time
        Returns: QueuedEvent if available, None if queue empty

        Returns:
            Next pending event, or None if queue is empty
        """
        with self._lock():
            events = self._load()

            # Find first pending event (priority by severity)
            events.sort(key=lambda e: (e.severity, e.timestamp))

            for event in events:
                if event.status == "pending":
                    event.status = "processing"
                    event.started_at = time.time()
                    self._save(events)
                    logger.debug(f"[>] Dequeued: {event.file_path}")
                    return event

            return None

    def complete(self, event_id: str) -> None:
        """Mark event as completed.

        DOCGEN:LLM-FIRST
        Purpose: Mark fix event as successfully completed
        Usage: queue.complete(event.id) after successful fix
        Context: Called after fix validation passes
        Dependencies: FileLock
        Returns: None (modifies queue file)

        Args:
            event_id: ID of event to complete
        """
        with self._lock():
            events = self._load()
            for event in events:
                if event.id == event_id:
                    event.status = "completed"
                    logger.info(f"[+] Completed: {event.file_path}")
                    break
            self._save(events)

    def fail(self, event_id: str, error_message: Optional[str] = None) -> bool:
        """Mark event as failed or schedule retry.

        DOCGEN:LLM-FIRST
        Purpose: Handle fix failure with retry logic
        Usage: queue.fail(event.id, "validation failed")
        Context: Called when fix fails validation or errors
        Dependencies: FileLock, max_retries setting
        Returns: True if will retry, False if max retries exceeded

        Args:
            event_id: ID of event that failed
            error_message: Optional error description

        Returns:
            True if event will be retried, False if max retries exceeded
        """
        with self._lock():
            events = self._load()
            will_retry = False

            for event in events:
                if event.id == event_id:
                    event.retries += 1
                    event.error_message = error_message
                    event.started_at = None

                    if event.retries >= self.max_retries:
                        event.status = "failed"
                        logger.warning(
                            f"[-] Failed (max retries): {event.file_path}"
                        )
                    else:
                        event.status = "pending"  # Retry
                        will_retry = True
                        logger.info(
                            f"[!] Retry scheduled ({event.retries}/{self.max_retries}): "
                            f"{event.file_path}"
                        )
                    break

            self._save(events)
            return will_retry

    def recover_stuck_events(self) -> int:
        """Find and reset events stuck in processing state.

        DOCGEN:LLM-FIRST
        Purpose: Recover events stuck due to crash during processing
        Usage: count = queue.recover_stuck_events() on startup
        Context: Critical for crash recovery - resets stuck events
        Dependencies: FileLock, time, stuck_timeout_seconds
        Returns: Number of events recovered

        Returns:
            Number of events recovered
        """
        with self._lock():
            events = self._load()
            recovered = 0
            now = time.time()

            for event in events:
                if event.status == "processing" and event.started_at:
                    elapsed = now - event.started_at
                    if elapsed > self.stuck_timeout_seconds:
                        event.retries += 1
                        if event.retries >= self.max_retries:
                            event.status = "failed"
                            event.error_message = "Stuck timeout exceeded"
                            logger.warning(
                                f"[-] Stuck event failed (max retries): {event.file_path}"
                            )
                        else:
                            event.status = "pending"
                            event.started_at = None
                            recovered += 1
                            logger.info(
                                f"[!] Recovered stuck event: {event.file_path}"
                            )

            self._save(events)

            if recovered > 0:
                logger.info(f"[*] Recovered {recovered} stuck event(s)")

            return recovered

    def cleanup_completed(self, max_age_hours: int = 24) -> int:
        """Remove completed events older than threshold.

        DOCGEN:LLM-FIRST
        Purpose: Clean up old completed events to prevent queue growth
        Usage: removed = queue.cleanup_completed(max_age_hours=48)
        Context: Maintenance operation, can be called periodically
        Dependencies: FileLock, time
        Returns: Number of events removed

        Args:
            max_age_hours: Remove events older than this many hours

        Returns:
            Number of events removed
        """
        with self._lock():
            events = self._load()
            cutoff = time.time() - (max_age_hours * 3600)

            original_count = len(events)
            events = [
                e
                for e in events
                if e.status != "completed" or e.timestamp > cutoff
            ]
            removed = original_count - len(events)

            if removed > 0:
                self._save(events)
                logger.info(f"[*] Cleaned up {removed} old completed event(s)")

            return removed

    def get_stats(self) -> Dict[str, int]:
        """Get queue statistics.

        DOCGEN:LLM-FIRST
        Purpose: Report queue status for monitoring
        Usage: stats = queue.get_stats()
        Context: Used for dashboard and telemetry
        Dependencies: None
        Returns: Dict with counts by status

        Returns:
            Dict with counts by status
        """
        with self._lock():
            events = self._load()

            stats = {
                "total": len(events),
                "pending": 0,
                "processing": 0,
                "completed": 0,
                "failed": 0,
            }

            for event in events:
                if event.status in stats:
                    stats[event.status] += 1

            return stats

    def get_pending_count(self) -> int:
        """Get count of pending events."""
        return self.get_stats()["pending"]

    def get_all_events(self, status: Optional[str] = None) -> List[QueuedEvent]:
        """Get all events, optionally filtered by status.

        Args:
            status: Optional status filter

        Returns:
            List of events
        """
        with self._lock():
            events = self._load()
            if status:
                return [e for e in events if e.status == status]
            return events

    def clear_all(self) -> int:
        """Clear all events from queue.

        DANGER: Use only for testing/reset.

        Returns:
            Number of events cleared
        """
        with self._lock():
            events = self._load()
            count = len(events)
            self._save([])
            logger.warning(f"[!] Cleared {count} event(s) from queue")
            return count


# CLI for testing
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(message)s"
    )

    print("[*] PersistentQueue Test")
    print()

    # Use temp path for testing
    test_path = Path("/tmp/test_queue.json") if sys.platform != "win32" else Path.home() / ".autofix" / "test_queue.json"

    queue = PersistentQueue(test_path)

    # Test enqueue
    event = QueuedEvent(
        file_path="test_file.py",
        violation="E302: expected 2 blank lines",
        severity=1,
    )
    print(f"[*] Enqueueing: {event.file_path}")
    queue.enqueue(event)

    # Test stats
    stats = queue.get_stats()
    print(f"[*] Stats: {stats}")

    # Test dequeue
    dequeued = queue.dequeue()
    if dequeued:
        print(f"[*] Dequeued: {dequeued.file_path} (status={dequeued.status})")

        # Test complete
        queue.complete(dequeued.id)
        print(f"[*] Completed: {dequeued.id}")

    # Final stats
    stats = queue.get_stats()
    print(f"[*] Final stats: {stats}")

    # Cleanup
    queue.cleanup_completed(max_age_hours=0)
    print("[*] Test complete")
