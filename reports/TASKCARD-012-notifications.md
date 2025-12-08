# TASKCARD-012: Desktop & Slack Notifications

## Status: COMPLETED

## Priority: HIGH

## Estimated Effort: 2 hours

---

## Overview

Implement real-time notifications to alert developers when auto-fix runs, especially for fixes requiring human review.

## Problem Statement

Developers need real-time awareness when auto-fix runs, especially for:
- Fixes that modify their code
- Fixes that require manual review (low confidence)
- Errors or failures in the fix pipeline

Without notifications, developers may not notice important changes to their codebase.

## Requirements

### 1. Desktop Notifications
- Windows: Toast notifications via `win10toast` or `plyer`
- macOS: Native notification center via `osascript`
- Linux: `notify-send` command

### 2. Slack Integration (Optional)
- Webhook-based notifications
- Configurable webhook URL
- Rich message formatting with fix details

### 3. Notification Types
- `fix_applied`: Fix was automatically applied
- `review_required`: Fix needs human review (low confidence)
- `fix_failed`: Fix attempt failed
- `rollback`: Fix was rolled back

### 4. Configuration
```yaml
notifications:
  desktop_enabled: true
  slack_enabled: false
  slack_webhook_url: ""
  notify_on:
    - fix_applied
    - review_required
    - fix_failed
```

## Implementation Plan

1. Create `src/notifications.py` with:
   - `NotificationManager` class
   - Platform-specific desktop notification methods
   - Slack webhook integration
   - Notification filtering based on config

2. Integrate with FixPipeline to send notifications after fixes

3. Add notification config to `.auto-fix.yaml` schema

## Files to Create/Modify

- **Create:** `src/notifications.py`
- **Modify:** `src/fix_pipeline.py` (add notification calls)
- **Modify:** `src/config_loader.py` (add notification config)

## Testing

```bash
# Test desktop notification
python -c "from src.notifications import NotificationManager; n = NotificationManager({}); n.notify_desktop('Test', 'Hello')"

# Test with mock Slack
pytest tests/test_notifications.py
```

## Acceptance Criteria

- [x] Desktop notifications work on Windows
- [x] Desktop notifications work on macOS (if available)
- [x] Desktop notifications work on Linux (if available)
- [x] Slack webhook integration works
- [x] Notifications are configurable
- [x] Notifications include relevant fix details
- [x] Tests cover all notification types (26 tests)
- [x] Integration with FixPipeline

## Notes

- Use `plyer` for cross-platform notifications (fallback to platform-specific)
- Slack messages use Block Kit for rich formatting
- Notifications are non-blocking (async or fire-and-forget)
