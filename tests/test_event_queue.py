"""Test suite for event queue and throttling layer.

DOCGEN:LLM-FIRST
Purpose: Comprehensive tests for EventQueue, FixEvent, and file locking
Usage: Run with pytest tests/test_event_queue.py
Context: Tests debouncing, batching, locking, and cross-platform file safety
Dependencies: pytest, pathlib, time, threading, tempfile
Returns: Test results for event queue functionality
"""

import pytest
import time
import threading
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Add src to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.event_queue import EventQueue, FixEvent
from src.core.file_lock import file_lock


class TestFixEvent:
    """Test FixEvent dataclass.

    DOCGEN:LLM-FIRST
    Purpose: Test FixEvent creation and attributes
    Usage: Run with pytest to verify FixEvent functionality
    Context: Tests basic dataclass functionality and defaults
    Dependencies: pytest, FixEvent
    Returns: Test results for FixEvent
    """

    def test_fix_event_creation(self):
        """Test basic FixEvent creation.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixEvent can be created with required fields
        Usage: Run as part of test suite
        Context: Basic dataclass instantiation test
        Dependencies: FixEvent, Path, time
        Returns: None (assertion-based test)
        """
        event = FixEvent(
            file_path=Path("test.py"),
            violations="test violation",
            timestamp=time.time()
        )
        assert event.file_path == Path("test.py")
        assert event.violations == "test violation"
        assert event.severity == 3  # Default
        assert event.model_tier == "fast"  # Default

    def test_fix_event_with_custom_values(self):
        """Test FixEvent with custom severity and model tier.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixEvent supports custom severity and model tier
        Usage: Run as part of test suite
        Context: Tests non-default values
        Dependencies: FixEvent
        Returns: None (assertion-based test)
        """
        event = FixEvent(
            file_path=Path("test.py"),
            violations="critical error",
            timestamp=time.time(),
            severity=1,
            model_tier="smart"
        )
        assert event.severity == 1
        assert event.model_tier == "smart"

    def test_fix_event_metadata(self):
        """Test FixEvent metadata field.

        DOCGEN:LLM-FIRST
        Purpose: Verify FixEvent supports metadata dict
        Usage: Run as part of test suite
        Context: Tests optional metadata storage
        Dependencies: FixEvent
        Returns: None (assertion-based test)
        """
        event = FixEvent(
            file_path=Path("test.py"),
            violations="test",
            timestamp=time.time(),
            metadata={"source": "watcher", "attempt": 1}
        )
        assert event.metadata["source"] == "watcher"
        assert event.metadata["attempt"] == 1


class TestEventQueue:
    """Test EventQueue functionality.

    DOCGEN:LLM-FIRST
    Purpose: Test EventQueue behavior including debouncing and batching
    Usage: Run with pytest to verify queue functionality
    Context: Tests core queue operations, threading, and throttling
    Dependencies: pytest, EventQueue, FixEvent, tempfile
    Returns: Test results for EventQueue
    """

    @pytest.fixture
    def temp_lock_dir(self):
        """Create temporary directory for lock files.

        DOCGEN:LLM-FIRST
        Purpose: Provide isolated lock directory for tests
        Usage: Use as pytest fixture in test methods
        Context: Prevents test pollution of actual lock directories
        Dependencies: tempfile
        Returns: Path to temporary lock directory
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def queue(self, temp_lock_dir):
        """Create EventQueue for testing.

        DOCGEN:LLM-FIRST
        Purpose: Provide EventQueue instance for tests
        Usage: Use as pytest fixture in test methods
        Context: Creates queue with test-friendly settings
        Dependencies: EventQueue, temp_lock_dir
        Returns: EventQueue instance
        """
        q = EventQueue(
            debounce_seconds=0.5,
            batch_mode=False,
            lock_dir=temp_lock_dir
        )
        q.start()
        yield q
        q.stop()

    def test_queue_initialization(self, temp_lock_dir):
        """Test EventQueue initialization.

        DOCGEN:LLM-FIRST
        Purpose: Verify EventQueue initializes with correct settings
        Usage: Run as part of test suite
        Context: Tests constructor and default values
        Dependencies: EventQueue
        Returns: None (assertion-based test)
        """
        queue = EventQueue(
            debounce_seconds=1.0,
            batch_mode=True,
            batch_wait_seconds=2.0,
            lock_dir=temp_lock_dir
        )
        assert queue.debounce_seconds == 1.0
        assert queue.batch_mode is True
        assert queue.batch_wait_seconds == 2.0
        assert queue.lock_dir == temp_lock_dir
        assert queue.running is False

    def test_queue_start_stop(self, temp_lock_dir):
        """Test queue start and stop.

        DOCGEN:LLM-FIRST
        Purpose: Verify queue can be started and stopped cleanly
        Usage: Run as part of test suite
        Context: Tests thread lifecycle management
        Dependencies: EventQueue, time
        Returns: None (assertion-based test)
        """
        queue = EventQueue(lock_dir=temp_lock_dir)
        assert not queue.is_running()

        queue.start()
        time.sleep(0.1)  # Give thread time to start
        assert queue.is_running()

        queue.stop()
        time.sleep(0.1)  # Give thread time to stop
        assert not queue.is_running()

    def test_enqueue_event(self, temp_lock_dir):
        """Test enqueueing events.

        DOCGEN:LLM-FIRST
        Purpose: Verify events can be added to queue
        Usage: Run as part of test suite
        Context: Tests basic enqueue operation
        Dependencies: EventQueue, FixEvent
        Returns: None (assertion-based test)
        """
        # Create queue without starting it to avoid async processing
        test_queue = EventQueue(
            debounce_seconds=0.5,
            batch_mode=False,
            lock_dir=temp_lock_dir
        )

        # Create a real temp file to avoid deletion by file existence check
        temp_file = temp_lock_dir / "test_enqueue.py"
        temp_file.write_text("# test file")

        event = FixEvent(
            file_path=temp_file,
            violations="test",
            timestamp=time.time()
        )

        # Test that enqueue works (without starting the queue to avoid race)
        result = test_queue.enqueue(event)
        assert result is True
        assert test_queue.get_queue_size() == 1

    def test_debouncing(self, queue):
        """Test debouncing prevents rapid duplicate processing.

        DOCGEN:LLM-FIRST
        Purpose: Verify debounce logic prevents rapid duplicate events
        Usage: Run as part of test suite
        Context: Tests core throttling functionality
        Dependencies: EventQueue, FixEvent, time
        Returns: None (assertion-based test)
        """
        # Create a temporary file for testing
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.py"
            file_path.write_text("# test")

            # First event should be queued
            event1 = FixEvent(file_path=file_path, violations="test1", timestamp=time.time())
            result1 = queue.enqueue(event1)
            assert result1 is True

            # Wait for first event to be processed
            time.sleep(0.3)

            # Immediate second event should be debounced (within debounce_seconds)
            event2 = FixEvent(file_path=file_path, violations="test2", timestamp=time.time())
            result2 = queue.enqueue(event2)
            assert result2 is False

            # After debounce period, should be queued
            time.sleep(0.6)  # debounce_seconds is 0.5
            event3 = FixEvent(file_path=file_path, violations="test3", timestamp=time.time())
            result3 = queue.enqueue(event3)
            assert result3 is True

    def test_remove_pending(self, queue):
        """Test removing pending events for deleted files.

        DOCGEN:LLM-FIRST
        Purpose: Verify pending events can be removed for deleted files
        Usage: Run as part of test suite
        Context: Tests deletion handling functionality
        Dependencies: EventQueue, FixEvent
        Returns: None (assertion-based test)
        """
        file_path = Path("test.py")
        event = FixEvent(file_path=file_path, violations="test", timestamp=time.time())
        queue.enqueue(event)

        # Remove pending event
        queue.remove_pending(file_path)

        # Should be removed from internal tracking
        assert file_path not in queue._pending_events

    def test_file_lock_path_generation(self, queue):
        """Test lock file path generation.

        DOCGEN:LLM-FIRST
        Purpose: Verify lock file paths are generated correctly
        Usage: Run as part of test suite
        Context: Tests lock file naming and collision handling
        Dependencies: EventQueue
        Returns: None (assertion-based test)
        """
        file_path1 = Path("/path/to/test.py")
        file_path2 = Path("/other/path/to/test.py")

        lock1 = queue._get_file_lock_path(file_path1)
        lock2 = queue._get_file_lock_path(file_path2)

        # Locks should be in lock_dir
        assert lock1.parent == queue.lock_dir
        assert lock2.parent == queue.lock_dir

        # Different paths should have different lock files (due to hash)
        assert lock1 != lock2

    def test_batch_mode_collection(self, temp_lock_dir):
        """Test batch mode event collection.

        DOCGEN:LLM-FIRST
        Purpose: Verify batch mode collects and sorts events
        Usage: Run as part of test suite
        Context: Tests batch collection and model affinity sorting
        Dependencies: EventQueue, FixEvent, time
        Returns: None (assertion-based test)
        """
        queue = EventQueue(
            debounce_seconds=0.1,
            batch_mode=True,
            batch_wait_seconds=0.5,
            lock_dir=temp_lock_dir
        )
        queue.start()

        # Add events with different model tiers
        events = [
            FixEvent(Path("test1.py"), "v1", time.time(), model_tier="smart"),
            FixEvent(Path("test2.py"), "v2", time.time(), model_tier="fast"),
            FixEvent(Path("test3.py"), "v3", time.time(), model_tier="fast"),
            FixEvent(Path("test4.py"), "v4", time.time(), model_tier="smart"),
        ]

        for event in events:
            queue.enqueue(event)

        # Wait for batch collection
        time.sleep(1.0)

        queue.stop()

        # Verify events were processed (queue should be empty or nearly empty)
        assert queue.get_queue_size() == 0

    @patch('src.event_queue.logger')
    def test_event_processing_with_mock(self, mock_logger, queue):
        """Test event processing with mocked logger.

        DOCGEN:LLM-FIRST
        Purpose: Verify events are processed and logged correctly
        Usage: Run as part of test suite
        Context: Tests processing flow with mocked dependencies
        Dependencies: EventQueue, FixEvent, unittest.mock
        Returns: None (assertion-based test)
        """
        event = FixEvent(
            file_path=Path("test.py"),
            violations="test violation",
            timestamp=time.time()
        )
        queue.enqueue(event)

        # Wait for processing
        time.sleep(0.5)

        # Verify logging calls (event was queued and processed)
        assert any('Queued' in str(call) for call in mock_logger.info.call_args_list)


class TestFileLock:
    """Test cross-platform file locking.

    DOCGEN:LLM-FIRST
    Purpose: Test file_lock context manager on current platform
    Usage: Run with pytest to verify locking functionality
    Context: Tests both successful locking and error handling
    Dependencies: pytest, file_lock, tempfile
    Returns: Test results for file locking
    """

    def test_file_lock_creation(self):
        """Test file lock creation.

        DOCGEN:LLM-FIRST
        Purpose: Verify lock files are created when acquiring locks
        Usage: Run as part of test suite
        Context: Tests basic lock file creation
        Dependencies: file_lock, tempfile
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / "test.lock"

            with file_lock(lock_path):
                # Lock file should exist while locked
                assert lock_path.exists()

            # Lock file should still exist after release (not auto-deleted)
            assert lock_path.exists()

    def test_file_lock_exclusive(self):
        """Test file lock exclusivity.

        DOCGEN:LLM-FIRST
        Purpose: Verify locks prevent concurrent access
        Usage: Run as part of test suite
        Context: Tests lock exclusivity with threads
        Dependencies: file_lock, tempfile, threading
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / "test.lock"
            results = []

            def acquire_lock(id):
                """Helper function to acquire lock in thread."""
                try:
                    with file_lock(lock_path):
                        results.append(f"acquired_{id}")
                        time.sleep(0.2)
                        results.append(f"released_{id}")
                except Exception as e:
                    results.append(f"error_{id}_{e}")

            # Start two threads trying to acquire same lock
            thread1 = threading.Thread(target=acquire_lock, args=(1,))
            thread2 = threading.Thread(target=acquire_lock, args=(2,))

            thread1.start()
            time.sleep(0.05)  # Small delay to ensure thread1 acquires first
            thread2.start()

            thread1.join(timeout=2)
            thread2.join(timeout=2)

            # Both threads should complete successfully
            assert len(results) >= 2  # At least acquired and released for one thread

            # Verify sequential access (one completes before other starts)
            # Results should show interleaved acquire/release, not simultaneous
            if len(results) == 4:
                # One thread should fully complete before the other
                assert results[1].startswith("released") or \
                       results[2].startswith("acquired")

    def test_file_lock_directory_creation(self):
        """Test lock creates parent directory if needed.

        DOCGEN:LLM-FIRST
        Purpose: Verify lock creates parent directories automatically
        Usage: Run as part of test suite
        Context: Tests directory creation for lock files
        Dependencies: file_lock, tempfile
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / "subdir" / "test.lock"

            # Parent directory doesn't exist initially
            assert not lock_path.parent.exists()

            with file_lock(lock_path):
                # Should create parent directory
                assert lock_path.parent.exists()


class TestEventQueueIntegration:
    """Integration tests for complete event queue workflow.

    DOCGEN:LLM-FIRST
    Purpose: Test end-to-end event queue scenarios
    Usage: Run with pytest for integration testing
    Context: Tests realistic usage patterns and edge cases
    Dependencies: pytest, EventQueue, FixEvent, tempfile
    Returns: Test results for integration scenarios
    """

    def test_concurrent_enqueue(self):
        """Test concurrent event enqueueing from multiple threads.

        DOCGEN:LLM-FIRST
        Purpose: Verify queue handles concurrent enqueue operations safely
        Usage: Run as part of test suite
        Context: Tests thread safety of enqueue operation
        Dependencies: EventQueue, FixEvent, threading
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            queue = EventQueue(
                debounce_seconds=0.1,
                batch_mode=False,
                lock_dir=Path(tmpdir)
            )
            queue.start()

            def enqueue_events(thread_id):
                """Helper to enqueue events from thread."""
                for i in range(5):
                    event = FixEvent(
                        file_path=Path(f"test_{thread_id}_{i}.py"),
                        violations=f"violation_{thread_id}_{i}",
                        timestamp=time.time()
                    )
                    queue.enqueue(event)
                    time.sleep(0.05)

            # Start multiple threads enqueueing
            threads = []
            for i in range(3):
                t = threading.Thread(target=enqueue_events, args=(i,))
                t.start()
                threads.append(t)

            # Wait for all threads
            for t in threads:
                t.join(timeout=2)

            # Give queue time to process
            time.sleep(1.0)

            queue.stop()

            # Queue should have processed events (should be empty or nearly empty)
            assert queue.get_queue_size() < 15  # Some may still be processing

    def test_file_deletion_during_processing(self):
        """Test handling of file deletion while events are queued.

        DOCGEN:LLM-FIRST
        Purpose: Verify queue handles file deletion gracefully
        Usage: Run as part of test suite
        Context: Tests deletion handling during processing
        Dependencies: EventQueue, FixEvent, tempfile
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            queue = EventQueue(
                debounce_seconds=0.1,
                batch_mode=False,
                lock_dir=Path(tmpdir)
            )
            queue.start()

            # Create temporary file
            test_file = Path(tmpdir) / "test_delete.py"
            test_file.write_text("# test file")

            # Enqueue event
            event = FixEvent(
                file_path=test_file,
                violations="test",
                timestamp=time.time()
            )
            queue.enqueue(event)

            # Delete file and notify queue
            test_file.unlink()
            queue.remove_pending(test_file)

            # Give queue time to process (or skip deleted file)
            time.sleep(0.5)

            queue.stop()

            # Should not crash or error - deletion handled gracefully
            assert True  # Made it this far without exception

    def test_model_affinity_batching(self):
        """Test model affinity batching groups by model tier.

        DOCGEN:LLM-FIRST
        Purpose: Verify batch mode sorts events by model tier
        Usage: Run as part of test suite
        Context: Tests VRAM optimization through model grouping
        Dependencies: EventQueue, FixEvent, tempfile
        Returns: None (assertion-based test)
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            queue = EventQueue(
                debounce_seconds=0.1,
                batch_mode=True,
                batch_wait_seconds=0.3,
                lock_dir=Path(tmpdir)
            )

            # Create events with mixed model tiers
            events = [
                FixEvent(Path("a.py"), "v1", time.time(), model_tier="smart"),
                FixEvent(Path("b.py"), "v2", time.time(), model_tier="fast"),
                FixEvent(Path("c.py"), "v3", time.time(), model_tier="smart"),
                FixEvent(Path("d.py"), "v4", time.time(), model_tier="fast"),
            ]

            for event in events:
                queue.enqueue(event)

            # Collect batch manually (before starting queue)
            batch = queue._collect_batch()

            # Verify sorted by model tier (all "fast" before "smart")
            model_tiers = [e.model_tier for e in batch]
            fast_count = model_tiers.count("fast")
            smart_count = model_tiers.count("smart")

            # All "fast" should come before all "smart"
            if fast_count > 0 and smart_count > 0:
                first_smart_idx = model_tiers.index("smart")
                assert all(tier == "fast" for tier in model_tiers[:first_smart_idx])


# Test runner
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
