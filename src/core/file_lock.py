"""Cross-platform file locking for concurrent access safety.

DOCGEN:LLM-FIRST
Purpose: Provide cross-platform file locking to prevent concurrent file modifications
Usage: Use file_lock() context manager to safely acquire/release locks
Context: Prevents race conditions between watcher and MCP fix_file operations
Dependencies: sys, pathlib, contextlib, msvcrt (Windows), fcntl (Unix)
Returns: Context manager for safe file locking across platforms
"""

import sys
import logging
from pathlib import Path
from contextlib import contextmanager
from typing import IO

logger = logging.getLogger(__name__)

# Platform-specific imports and lock functions
if sys.platform == 'win32':
    import msvcrt

    def _lock_file(fd: IO):
        """Lock file on Windows using msvcrt.

        DOCGEN:LLM-FIRST
        Purpose: Acquire exclusive lock on Windows using msvcrt module
        Usage: Called internally by file_lock context manager on Windows
        Context: Windows-specific implementation using msvcrt.locking
        Dependencies: msvcrt (Windows-only)
        Returns: None (locks file descriptor)
        """
        try:
            msvcrt.locking(fd.fileno(), msvcrt.LK_LOCK, 1)
        except OSError as e:
            logger.error(f"Failed to acquire Windows file lock: {e}")
            raise

    def _unlock_file(fd: IO):
        """Unlock file on Windows.

        DOCGEN:LLM-FIRST
        Purpose: Release exclusive lock on Windows using msvcrt module
        Usage: Called internally by file_lock context manager on Windows
        Context: Windows-specific implementation using msvcrt.locking
        Dependencies: msvcrt (Windows-only)
        Returns: None (unlocks file descriptor)
        """
        try:
            msvcrt.locking(fd.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError as e:
            logger.error(f"Failed to release Windows file lock: {e}")
            raise

else:
    import fcntl

    def _lock_file(fd: IO):
        """Lock file on Unix using fcntl.

        DOCGEN:LLM-FIRST
        Purpose: Acquire exclusive lock on Unix/Linux using fcntl module
        Usage: Called internally by file_lock context manager on Unix
        Context: Unix-specific implementation using fcntl.flock
        Dependencies: fcntl (Unix-only)
        Returns: None (locks file descriptor)
        """
        try:
            fcntl.flock(fd.fileno(), fcntl.LOCK_EX)
        except OSError as e:
            logger.error(f"Failed to acquire Unix file lock: {e}")
            raise

    def _unlock_file(fd: IO):
        """Unlock file on Unix.

        DOCGEN:LLM-FIRST
        Purpose: Release exclusive lock on Unix/Linux using fcntl module
        Usage: Called internally by file_lock context manager on Unix
        Context: Unix-specific implementation using fcntl.flock
        Dependencies: fcntl (Unix-only)
        Returns: None (unlocks file descriptor)
        """
        try:
            fcntl.flock(fd.fileno(), fcntl.LOCK_UN)
        except OSError as e:
            logger.error(f"Failed to release Unix file lock: {e}")
            raise


@contextmanager
def file_lock(lock_path: Path):
    """Cross-platform file locking context manager.

    Provides exclusive file locking that works on both Windows (msvcrt) and
    Unix (fcntl). Prevents concurrent modifications by multiple processes.

    DOCGEN:LLM-FIRST
    Purpose: Provide cross-platform file locking via context manager
    Usage: Use with statement to acquire/release locks safely
    Context: Prevents race conditions in multi-process scenarios (watcher + MCP)
    Dependencies: pathlib, contextlib, platform-specific lock functions
    Returns: Context manager yielding None while lock is held

    Args:
        lock_path: Path to lock file (will be created if doesn't exist)

    Yields:
        None (lock is held during context)

    Example:
        >>> with file_lock(Path('.autofix/locks/utils.py.lock')):
        ...     # Safe to modify file - lock is held
        ...     process_file()

    Raises:
        OSError: If lock cannot be acquired or released
    """
    # Ensure lock directory exists
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    # Open lock file for writing
    lock_fd = open(lock_path, 'w')

    try:
        # Acquire platform-specific lock
        _lock_file(lock_fd)
        logger.debug(f"[2] Acquired lock: {lock_path.name}")
        yield
    finally:
        # Release lock and close file
        try:
            _unlock_file(lock_fd)
            logger.debug(f"[unlock] Released lock: {lock_path.name}")
        finally:
            lock_fd.close()
