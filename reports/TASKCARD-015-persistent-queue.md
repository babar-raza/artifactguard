# TASKCARD-015: Persistent Queue & Graceful Recovery

## Status: COMPLETED

## Priority: CRITICAL

## Estimated Effort: 2 hours

---

## Overview

Implement a disk-backed event queue that persists fix events to survive crashes and restarts, with graceful recovery of interrupted operations.

## Problem Statement

If the watcher process crashes mid-fix, queued fix events are lost. There's no mechanism to:
- Recover events that were in-progress when crash occurred
- Resume processing after restart
- Track retry counts for failed fixes

## Requirements

### 1. Persistent Storage

- Store queue events in JSON file (simple, human-readable)
- File locking to prevent corruption from concurrent access
- Cross-platform compatibility (Windows + Unix)

### 2. QueuedEvent Data Structure

```python
@dataclass
class QueuedEvent:
    id: str               # UUID
    timestamp: float      # Unix timestamp
    file_path: str        # Target file
    violation: str        # Violation description
    severity: int         # SEV-1 through SEV-6
    status: str           # pending, processing, completed, failed
    retries: int          # Retry count
    started_at: float     # When processing started (for timeout detection)
```

### 3. Queue Operations

- `enqueue(event)` - Add event to queue
- `dequeue()` - Get next pending event, mark as processing
- `complete(event_id)` - Mark event as completed
- `fail(event_id)` - Mark as failed or schedule retry
- `recover_stuck_events()` - Find and reset stuck events on startup
- `cleanup_old_events(max_age)` - Remove completed events older than threshold

### 4. Crash Recovery Logic

On startup:
1. Find events stuck in 'processing' state
2. If stuck > 5 minutes, reset to 'pending' for retry
3. Events that exceed max_retries → mark as 'failed'

## Implementation

### File Structure

```
~/.autofix/
├── queue.json           # Persistent queue
├── queue.lock           # Lock file
└── queue_archive.json   # Completed events archive (optional)
```

### Event Lifecycle

```
pending → processing → completed
              ↓
           failed (after max_retries)
              ↓
           pending (retry)
```

## Files Created

- `src/persistent_queue.py` - Main implementation

## Testing

```bash
# Test enqueue/dequeue
python -c "
from src.persistent_queue import PersistentQueue, QueuedEvent
from pathlib import Path
import uuid, time

q = PersistentQueue(Path('/tmp/test_queue.json'))
e = QueuedEvent(
    id=str(uuid.uuid4()),
    timestamp=time.time(),
    file_path='test.py',
    violation='E302',
    severity=1,
    status='pending',
    retries=0,
    started_at=None
)
q.enqueue(e)
print('Enqueued:', e.id)

event = q.dequeue()
print('Dequeued:', event.id if event else None)
"
```

## Acceptance Criteria

- [x] QueuedEvent dataclass implemented
- [x] PersistentQueue with file-based storage
- [x] Thread-safe operations with file locking
- [x] Cross-platform locking (Windows + Unix)
- [x] Crash recovery on startup
- [x] Configurable max retries and timeout
- [x] Integration with EventQueue
- [x] Unit tests for all operations (35 tests)

## Notes

- Uses JSON for human-readable debugging
- File locking ensures single-writer safety
- Windows uses msvcrt, Unix uses fcntl for locking
