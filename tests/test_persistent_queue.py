"""Unit tests for PersistentQueue.

DOCGEN:LLM-FIRST
Purpose: Comprehensive test suite for persistent queue crash recovery system
Usage: pytest tests/test_persistent_queue.py -v
Context: Tests queue operations, crash recovery, retry logic, and cleanup
Dependencies: pytest, pathlib, tempfile, time, src.persistent_queue
Returns: Test results via pytest
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from src.persistent_queue import (
    PersistentQueue,
    QueuedEvent,
    FileLock,
)


class TestQueuedEvent:
    """Tests for QueuedEvent dataclass."""

    def test_default_values(self):
        """Test QueuedEvent default field values."""
        event = QueuedEvent()

        assert event.id is not None
        assert len(event.id) == 36  # UUID format
        assert event.timestamp > 0
        assert event.file_path == ""
        assert event.violation == ""
        assert event.severity == 3
        assert event.status == "pending"
        assert event.retries == 0
        assert event.started_at is None
        assert event.error_message is None

    def test_custom_values(self):
        """Test QueuedEvent with custom values."""
        event = QueuedEvent(
            id="test-id",
            timestamp=1234567890.0,
            file_path="test.py",
            violation="E302",
            severity=1,
            status="processing",
            retries=2,
            started_at=1234567800.0,
            error_message="Test error"
        )

        assert event.id == "test-id"
        assert event.file_path == "test.py"
        assert event.severity == 1
        assert event.retries == 2

    def test_to_dict(self):
        """Test QueuedEvent serialization to dict."""
        event = QueuedEvent(
            file_path="test.py",
            violation="E302",
            severity=1
        )

        data = event.to_dict()

        assert isinstance(data, dict)
        assert data["file_path"] == "test.py"
        assert data["violation"] == "E302"
        assert data["severity"] == 1

    def test_from_dict(self):
        """Test QueuedEvent deserialization from dict."""
        data = {
            "id": "test-id",
            "timestamp": 1234567890.0,
            "file_path": "test.py",
            "violation": "E302",
            "severity": 1,
            "status": "pending",
            "retries": 0,
            "started_at": None,
            "error_message": None
        }

        event = QueuedEvent.from_dict(data)

        assert event.id == "test-id"
        assert event.file_path == "test.py"
        assert event.severity == 1

    def test_from_dict_ignores_extra_fields(self):
        """Test that from_dict ignores unknown fields."""
        data = {
            "id": "test-id",
            "file_path": "test.py",
            "unknown_field": "should be ignored",
            "violation": "",
            "timestamp": time.time(),
            "severity": 3,
            "status": "pending",
            "retries": 0,
            "started_at": None,
            "error_message": None
        }

        event = QueuedEvent.from_dict(data)

        assert event.id == "test-id"
        assert not hasattr(event, "unknown_field")


class TestPersistentQueue:
    """Tests for PersistentQueue operations."""

    @pytest.fixture
    def temp_queue_path(self):
        """Create temporary queue file path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir) / "test_queue.json"

    @pytest.fixture
    def queue(self, temp_queue_path):
        """Create PersistentQueue instance."""
        return PersistentQueue(
            queue_path=temp_queue_path,
            max_retries=3,
            stuck_timeout_minutes=1
        )

    def test_initialization_creates_file(self, temp_queue_path):
        """Test that initialization creates queue file."""
        queue = PersistentQueue(temp_queue_path)

        assert temp_queue_path.exists()
        with open(temp_queue_path) as f:
            assert json.load(f) == []

    def test_initialization_creates_parent_directories(self, temp_queue_path):
        """Test that initialization creates parent directories."""
        nested_path = temp_queue_path.parent / "nested" / "queue.json"

        queue = PersistentQueue(nested_path)

        assert nested_path.parent.exists()

    def test_enqueue_adds_event(self, queue, temp_queue_path):
        """Test enqueue adds event to queue file."""
        event = QueuedEvent(
            file_path="test.py",
            violation="E302",
            severity=1
        )

        queue.enqueue(event)

        with open(temp_queue_path) as f:
            data = json.load(f)

        assert len(data) == 1
        assert data[0]["file_path"] == "test.py"

    def test_enqueue_skips_duplicates(self, queue):
        """Test enqueue skips duplicate events."""
        event1 = QueuedEvent(
            file_path="test.py",
            violation="E302",
            severity=1
        )
        event2 = QueuedEvent(
            file_path="test.py",
            violation="E302",
            severity=1
        )

        queue.enqueue(event1)
        queue.enqueue(event2)

        stats = queue.get_stats()
        assert stats["total"] == 1

    def test_enqueue_allows_different_violations(self, queue):
        """Test enqueue allows same file with different violations."""
        event1 = QueuedEvent(
            file_path="test.py",
            violation="E302",
            severity=1
        )
        event2 = QueuedEvent(
            file_path="test.py",
            violation="W503",
            severity=2
        )

        queue.enqueue(event1)
        queue.enqueue(event2)

        stats = queue.get_stats()
        assert stats["total"] == 2

    def test_dequeue_returns_pending_event(self, queue):
        """Test dequeue returns next pending event."""
        event = QueuedEvent(
            file_path="test.py",
            violation="E302",
            severity=1
        )
        queue.enqueue(event)

        dequeued = queue.dequeue()

        assert dequeued is not None
        assert dequeued.file_path == "test.py"
        assert dequeued.status == "processing"

    def test_dequeue_returns_none_when_empty(self, queue):
        """Test dequeue returns None for empty queue."""
        result = queue.dequeue()

        assert result is None

    def test_dequeue_marks_event_as_processing(self, queue):
        """Test dequeue marks event as processing."""
        event = QueuedEvent(
            file_path="test.py",
            violation="E302"
        )
        queue.enqueue(event)

        dequeued = queue.dequeue()

        assert dequeued.status == "processing"
        assert dequeued.started_at is not None

    def test_dequeue_priority_by_severity(self, queue):
        """Test dequeue prioritizes by severity (lower = higher priority)."""
        event_sev3 = QueuedEvent(file_path="sev3.py", violation="E302", severity=3)
        event_sev1 = QueuedEvent(file_path="sev1.py", violation="E302", severity=1)
        event_sev2 = QueuedEvent(file_path="sev2.py", violation="E302", severity=2)

        queue.enqueue(event_sev3)
        queue.enqueue(event_sev1)
        queue.enqueue(event_sev2)

        first = queue.dequeue()
        second = queue.dequeue()
        third = queue.dequeue()

        assert first.severity == 1
        assert second.severity == 2
        assert third.severity == 3

    def test_complete_marks_event_completed(self, queue):
        """Test complete marks event as completed."""
        event = QueuedEvent(file_path="test.py", violation="E302")
        queue.enqueue(event)
        dequeued = queue.dequeue()

        queue.complete(dequeued.id)

        stats = queue.get_stats()
        assert stats["completed"] == 1
        assert stats["processing"] == 0

    def test_fail_schedules_retry(self, queue):
        """Test fail schedules retry when retries < max."""
        event = QueuedEvent(file_path="test.py", violation="E302")
        queue.enqueue(event)
        dequeued = queue.dequeue()

        will_retry = queue.fail(dequeued.id, "Test error")

        assert will_retry is True
        stats = queue.get_stats()
        assert stats["pending"] == 1
        assert stats["failed"] == 0

    def test_fail_marks_failed_after_max_retries(self, queue):
        """Test fail marks as failed after max retries."""
        event = QueuedEvent(file_path="test.py", violation="E302", retries=2)
        queue.enqueue(event)
        dequeued = queue.dequeue()

        will_retry = queue.fail(dequeued.id, "Test error")

        assert will_retry is False
        stats = queue.get_stats()
        assert stats["failed"] == 1

    def test_fail_stores_error_message(self, queue):
        """Test fail stores error message."""
        event = QueuedEvent(file_path="test.py", violation="E302")
        queue.enqueue(event)
        dequeued = queue.dequeue()

        queue.fail(dequeued.id, "Custom error message")

        events = queue.get_all_events()
        assert events[0].error_message == "Custom error message"

    def test_recover_stuck_events_resets_old_processing(self, queue):
        """Test recover_stuck_events resets stuck events."""
        # Create event that looks stuck (started > timeout ago)
        event = QueuedEvent(
            file_path="stuck.py",
            violation="E302",
            status="processing",
            started_at=time.time() - 120  # 2 minutes ago
        )
        queue.enqueue(event)

        # Set timeout to 1 minute for test
        queue.stuck_timeout_seconds = 60

        recovered = queue.recover_stuck_events()

        assert recovered == 1
        stats = queue.get_stats()
        assert stats["pending"] == 1
        assert stats["processing"] == 0

    def test_recover_stuck_events_ignores_recent(self, queue):
        """Test recover_stuck_events ignores recently started events."""
        event = QueuedEvent(
            file_path="recent.py",
            violation="E302",
            status="processing",
            started_at=time.time() - 10  # 10 seconds ago
        )
        queue.enqueue(event)

        queue.stuck_timeout_seconds = 60
        recovered = queue.recover_stuck_events()

        assert recovered == 0

    def test_recover_stuck_events_fails_after_max_retries(self, queue):
        """Test recover marks as failed after max retries."""
        event = QueuedEvent(
            file_path="stuck.py",
            violation="E302",
            status="processing",
            started_at=time.time() - 120,
            retries=2
        )
        queue.enqueue(event)

        queue.stuck_timeout_seconds = 60
        recovered = queue.recover_stuck_events()

        assert recovered == 0
        stats = queue.get_stats()
        assert stats["failed"] == 1

    def test_cleanup_completed_removes_old_events(self, queue):
        """Test cleanup_completed removes old completed events."""
        old_event = QueuedEvent(
            file_path="old.py",
            violation="E302",
            status="completed",
            timestamp=time.time() - 48 * 3600  # 48 hours ago
        )
        queue.enqueue(old_event)

        removed = queue.cleanup_completed(max_age_hours=24)

        assert removed == 1
        stats = queue.get_stats()
        assert stats["total"] == 0

    def test_cleanup_completed_keeps_recent_events(self, queue):
        """Test cleanup_completed keeps recent completed events."""
        recent_event = QueuedEvent(
            file_path="recent.py",
            violation="E302",
            status="completed",
            timestamp=time.time() - 1 * 3600  # 1 hour ago
        )
        queue.enqueue(recent_event)

        removed = queue.cleanup_completed(max_age_hours=24)

        assert removed == 0
        stats = queue.get_stats()
        assert stats["total"] == 1

    def test_cleanup_completed_keeps_non_completed_events(self, queue):
        """Test cleanup_completed keeps pending/failed events."""
        pending_event = QueuedEvent(
            file_path="pending.py",
            violation="E302",
            status="pending",
            timestamp=time.time() - 48 * 3600
        )
        queue.enqueue(pending_event)

        removed = queue.cleanup_completed(max_age_hours=24)

        assert removed == 0

    def test_get_stats(self, queue):
        """Test get_stats returns correct counts."""
        queue.enqueue(QueuedEvent(file_path="pending.py", violation="E302"))
        queue.enqueue(QueuedEvent(file_path="completed.py", violation="E302", status="completed"))
        queue.enqueue(QueuedEvent(file_path="failed.py", violation="E302", status="failed"))

        stats = queue.get_stats()

        assert stats["total"] == 3
        assert stats["pending"] == 1
        assert stats["completed"] == 1
        assert stats["failed"] == 1

    def test_get_pending_count(self, queue):
        """Test get_pending_count returns correct count."""
        queue.enqueue(QueuedEvent(file_path="p1.py", violation="E302"))
        queue.enqueue(QueuedEvent(file_path="p2.py", violation="E302"))
        queue.enqueue(QueuedEvent(file_path="c1.py", violation="E302", status="completed"))

        count = queue.get_pending_count()

        assert count == 2

    def test_get_all_events(self, queue):
        """Test get_all_events returns all events."""
        queue.enqueue(QueuedEvent(file_path="a.py", violation="E302"))
        queue.enqueue(QueuedEvent(file_path="b.py", violation="E302"))

        events = queue.get_all_events()

        assert len(events) == 2

    def test_get_all_events_filtered(self, queue):
        """Test get_all_events with status filter."""
        queue.enqueue(QueuedEvent(file_path="pending.py", violation="E302"))
        queue.enqueue(QueuedEvent(file_path="completed.py", violation="E302", status="completed"))

        pending = queue.get_all_events(status="pending")
        completed = queue.get_all_events(status="completed")

        assert len(pending) == 1
        assert len(completed) == 1

    def test_clear_all(self, queue):
        """Test clear_all removes all events."""
        queue.enqueue(QueuedEvent(file_path="a.py", violation="E302"))
        queue.enqueue(QueuedEvent(file_path="b.py", violation="E302"))

        cleared = queue.clear_all()

        assert cleared == 2
        assert queue.get_stats()["total"] == 0


class TestFileLock:
    """Tests for FileLock cross-platform locking."""

    @pytest.fixture
    def temp_lock_path(self):
        """Create temporary lock file path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir) / "test.lock"

    def test_lock_creates_file(self, temp_lock_path):
        """Test that lock creates lock file."""
        lock = FileLock(temp_lock_path)

        with lock:
            assert temp_lock_path.exists()

    def test_lock_context_manager(self, temp_lock_path):
        """Test lock works as context manager."""
        lock = FileLock(temp_lock_path)

        with lock:
            # Should be able to write while locked
            assert True

        # Lock should be released
        assert lock.lock_file is None

    def test_lock_releases_on_exception(self, temp_lock_path):
        """Test lock releases even on exception."""
        lock = FileLock(temp_lock_path)

        try:
            with lock:
                raise ValueError("Test exception")
        except ValueError:
            pass

        assert lock.lock_file is None


class TestEventQueueIntegration:
    """Integration tests for EventQueue with PersistentQueue."""

    @pytest.fixture
    def temp_queue_path(self):
        """Create temporary queue file path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir) / "test_queue.json"

    def test_event_queue_with_persistence(self, temp_queue_path):
        """Test EventQueue creates and uses PersistentQueue."""
        from src.event_queue import EventQueue, FixEvent

        eq = EventQueue(
            debounce_seconds=0.1,
            batch_mode=False,
            persistent=True,
            persistent_queue_path=temp_queue_path
        )

        assert eq._persistent_queue is not None
        assert temp_queue_path.exists()

    def test_enqueue_persists_to_disk(self, temp_queue_path):
        """Test enqueue writes to persistent queue."""
        from src.event_queue import EventQueue, FixEvent

        eq = EventQueue(
            debounce_seconds=0.1,
            batch_mode=False,
            persistent=True,
            persistent_queue_path=temp_queue_path
        )

        event = FixEvent(
            file_path=Path("test.py"),
            violations="E302",
            timestamp=time.time(),
            severity=1
        )

        eq.enqueue(event)

        with open(temp_queue_path) as f:
            data = json.load(f)

        assert len(data) == 1
        assert data[0]["file_path"] == "test.py"

    def test_persistent_id_stored_in_metadata(self, temp_queue_path):
        """Test persistent_id is stored in event metadata."""
        from src.event_queue import EventQueue, FixEvent

        eq = EventQueue(
            debounce_seconds=0.1,
            batch_mode=False,
            persistent=True,
            persistent_queue_path=temp_queue_path
        )

        event = FixEvent(
            file_path=Path("test.py"),
            violations="E302",
            timestamp=time.time()
        )

        eq.enqueue(event)

        assert "persistent_id" in event.metadata


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
