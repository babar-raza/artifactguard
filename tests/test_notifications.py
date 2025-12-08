"""Tests for notification system.

DOCGEN:LLM-FIRST
Purpose: Test NotificationManager desktop and Slack notification functionality
Usage: pytest tests/test_notifications.py -v
Context: Ensures notifications work across platforms and configurations
Dependencies: pytest, unittest.mock
Returns: Test results for notification scenarios
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch, Mock

import pytest

from src.notifications import (
    NotificationEvent,
    NotificationManager,
)


class TestNotificationEvent:
    """Tests for NotificationEvent dataclass."""

    def test_event_creation_minimal(self):
        """Create event with minimal required fields."""
        event = NotificationEvent(
            event_type='fix_applied',
            title='Test Title',
            message='Test message'
        )
        assert event.event_type == 'fix_applied'
        assert event.title == 'Test Title'
        assert event.message == 'Test message'
        assert event.file_path is None
        assert event.severity is None

    def test_event_creation_full(self):
        """Create event with all fields."""
        event = NotificationEvent(
            event_type='review_required',
            title='Review Needed',
            message='Low confidence fix',
            file_path=Path('/test/file.py'),
            severity=3,
            confidence=0.65,
            handler='ollama_small',
            error=None
        )
        assert event.event_type == 'review_required'
        assert event.file_path == Path('/test/file.py')
        assert event.severity == 3
        assert event.confidence == 0.65
        assert event.handler == 'ollama_small'


class TestNotificationManagerConfig:
    """Tests for NotificationManager configuration."""

    def test_default_config(self):
        """Manager with empty config uses defaults."""
        manager = NotificationManager({})
        assert manager.desktop_enabled is True
        assert manager.slack_enabled is False
        assert manager.slack_webhook_url == ''
        assert 'fix_applied' in manager.notify_on
        assert 'review_required' in manager.notify_on

    def test_desktop_disabled(self):
        """Desktop notifications can be disabled."""
        config = {
            'notifications': {
                'desktop_enabled': False
            }
        }
        manager = NotificationManager(config)
        assert manager.desktop_enabled is False

    def test_slack_enabled_with_webhook(self):
        """Slack enabled with webhook URL."""
        config = {
            'notifications': {
                'slack_enabled': True,
                'slack_webhook_url': 'https://hooks.slack.com/test'
            }
        }
        manager = NotificationManager(config)
        assert manager.slack_enabled is True
        assert manager.slack_webhook_url == 'https://hooks.slack.com/test'

    def test_custom_notify_on(self):
        """Custom notify_on list is respected."""
        config = {
            'notifications': {
                'notify_on': ['fix_failed']
            }
        }
        manager = NotificationManager(config)
        assert manager.notify_on == ['fix_failed']


class TestNotificationFiltering:
    """Tests for notification filtering by event type."""

    def test_notify_skipped_for_disabled_event_type(self):
        """Events not in notify_on are skipped."""
        config = {
            'notifications': {
                'notify_on': ['fix_failed'],  # Only notify on failures
                'desktop_enabled': True
            }
        }
        manager = NotificationManager(config)

        with patch.object(manager, '_send_desktop_notification') as mock_send:
            # This should be skipped
            manager.notify(NotificationEvent(
                event_type='fix_applied',  # Not in notify_on
                title='Test',
                message='Test'
            ))
            mock_send.assert_not_called()

    def test_notify_sent_for_enabled_event_type(self):
        """Events in notify_on are sent."""
        config = {
            'notifications': {
                'notify_on': ['fix_applied'],
                'desktop_enabled': True,
                'slack_enabled': False
            }
        }
        manager = NotificationManager(config)

        with patch.object(manager, '_send_desktop_notification') as mock_send:
            manager.notify(NotificationEvent(
                event_type='fix_applied',
                title='Test',
                message='Test'
            ))
            # Give thread time to start
            import time
            time.sleep(0.1)
            mock_send.assert_called_once()


class TestConvenienceMethods:
    """Tests for convenience notification methods."""

    @pytest.fixture
    def manager(self):
        """Create manager with desktop disabled for testing."""
        return NotificationManager({
            'notifications': {
                'desktop_enabled': False,
                'slack_enabled': False
            }
        })

    def test_notify_fix_applied(self, manager):
        """notify_fix_applied creates correct event."""
        with patch.object(manager, 'notify') as mock_notify:
            manager.notify_fix_applied(
                file_path=Path('/test/file.py'),
                handler='direct',
                confidence=0.95
            )
            mock_notify.assert_called_once()
            event = mock_notify.call_args[0][0]
            assert event.event_type == 'fix_applied'
            assert 'file.py' in event.message
            assert 'direct' in event.message
            assert '95%' in event.message

    def test_notify_review_required(self, manager):
        """notify_review_required creates correct event."""
        with patch.object(manager, 'notify') as mock_notify:
            manager.notify_review_required(
                file_path=Path('/test/file.py'),
                reason='Low confidence',
                confidence=0.55
            )
            mock_notify.assert_called_once()
            event = mock_notify.call_args[0][0]
            assert event.event_type == 'review_required'
            assert 'Low confidence' in event.message

    def test_notify_fix_failed(self, manager):
        """notify_fix_failed creates correct event."""
        with patch.object(manager, 'notify') as mock_notify:
            manager.notify_fix_failed(
                file_path=Path('/test/file.py'),
                error='Test failed'
            )
            mock_notify.assert_called_once()
            event = mock_notify.call_args[0][0]
            assert event.event_type == 'fix_failed'
            assert 'Test failed' in event.message

    def test_notify_rollback(self, manager):
        """notify_rollback creates correct event."""
        with patch.object(manager, 'notify') as mock_notify:
            manager.notify_rollback(
                file_path=Path('/test/file.py'),
                reason='Tests failed'
            )
            mock_notify.assert_called_once()
            event = mock_notify.call_args[0][0]
            assert event.event_type == 'rollback'


class TestDesktopNotifications:
    """Tests for platform-specific desktop notifications."""

    @pytest.fixture
    def manager(self):
        """Create manager with desktop enabled."""
        return NotificationManager({
            'notifications': {'desktop_enabled': True}
        })

    @pytest.fixture
    def event(self):
        """Create a test event."""
        return NotificationEvent(
            event_type='fix_applied',
            title='Test Title',
            message='Test message'
        )

    def test_windows_notification(self, manager, event):
        """Windows notification uses PowerShell."""
        manager.platform = 'windows'
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            result = manager._send_windows_notification(event)
            assert result is True
            mock_run.assert_called_once()
            call_args = mock_run.call_args
            assert 'powershell' in call_args[0][0][0].lower()

    def test_macos_notification(self, manager, event):
        """macOS notification uses osascript."""
        manager.platform = 'darwin'
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            result = manager._send_macos_notification(event)
            assert result is True
            mock_run.assert_called_once()
            call_args = mock_run.call_args
            assert 'osascript' in call_args[0][0]

    def test_linux_notification(self, manager, event):
        """Linux notification uses notify-send."""
        manager.platform = 'linux'
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            result = manager._send_linux_notification(event)
            assert result is True
            mock_run.assert_called_once()
            call_args = mock_run.call_args
            assert 'notify-send' in call_args[0][0]

    def test_unsupported_platform(self, manager, event):
        """Unsupported platforms return False."""
        manager.platform = 'unknown'
        result = manager._send_desktop_notification(event)
        assert result is False

    def test_notification_timeout_handling(self, manager, event):
        """Timeout during notification is handled gracefully."""
        manager.platform = 'windows'
        import subprocess
        with patch('subprocess.run', side_effect=subprocess.TimeoutExpired('cmd', 10)):
            result = manager._send_windows_notification(event)
            assert result is False


class TestSlackNotifications:
    """Tests for Slack webhook notifications."""

    @pytest.fixture
    def manager(self):
        """Create manager with Slack enabled."""
        return NotificationManager({
            'notifications': {
                'slack_enabled': True,
                'slack_webhook_url': 'https://hooks.slack.com/test'
            }
        })

    @pytest.fixture
    def event(self):
        """Create a test event."""
        return NotificationEvent(
            event_type='fix_applied',
            title='Fix Applied',
            message='Fixed test.py',
            file_path=Path('/test/file.py'),
            handler='direct',
            confidence=0.95,
            severity=2
        )

    def test_slack_payload_structure(self, manager, event):
        """Slack payload has correct structure."""
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_urlopen.return_value = MagicMock()
            manager._send_slack_notification(event)

            # Get the payload that was sent
            call_args = mock_urlopen.call_args
            request = call_args[0][0]
            payload = json.loads(request.data.decode('utf-8'))

            # Verify structure
            assert 'attachments' in payload
            assert len(payload['attachments']) > 0
            attachment = payload['attachments'][0]
            assert 'color' in attachment
            assert 'blocks' in attachment

    def test_slack_includes_file_path(self, manager, event):
        """Slack message includes file path when provided."""
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_urlopen.return_value = MagicMock()
            manager._send_slack_notification(event)

            call_args = mock_urlopen.call_args
            request = call_args[0][0]
            payload = json.loads(request.data.decode('utf-8'))

            # Check that file path is included somewhere
            payload_str = json.dumps(payload)
            assert 'file.py' in payload_str or 'File' in payload_str

    def test_slack_http_error_handling(self, manager, event):
        """HTTP errors are handled gracefully."""
        import urllib.error
        with patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError(
            url='http://test', code=400, msg='Bad Request', hdrs={}, fp=None
        )):
            result = manager._send_slack_notification(event)
            assert result is False

    def test_slack_url_error_handling(self, manager, event):
        """URL errors are handled gracefully."""
        import urllib.error
        with patch('urllib.request.urlopen', side_effect=urllib.error.URLError('Connection refused')):
            result = manager._send_slack_notification(event)
            assert result is False


class TestNotificationIcons:
    """Tests for notification icons and emojis."""

    def test_desktop_icons_defined(self):
        """All event types have desktop icons."""
        event_types = ['fix_applied', 'review_required', 'fix_failed', 'rollback']
        for event_type in event_types:
            assert event_type in NotificationManager.ICONS

    def test_slack_emojis_defined(self):
        """All event types have Slack emojis."""
        event_types = ['fix_applied', 'review_required', 'fix_failed', 'rollback']
        for event_type in event_types:
            assert event_type in NotificationManager.SLACK_EMOJI

    def test_slack_colors_defined(self):
        """All event types have Slack colors."""
        event_types = ['fix_applied', 'review_required', 'fix_failed', 'rollback']
        for event_type in event_types:
            assert event_type in NotificationManager.SLACK_COLORS
            # Colors should be valid hex
            color = NotificationManager.SLACK_COLORS[event_type]
            assert color.startswith('#')
            assert len(color) == 7


class TestTestNotifications:
    """Tests for the test_notifications method."""

    def test_test_notifications_desktop_only(self):
        """Test notifications with only desktop enabled."""
        manager = NotificationManager({
            'notifications': {
                'desktop_enabled': True,
                'slack_enabled': False
            }
        })

        with patch.object(manager, '_send_desktop_notification', return_value=True) as mock_desktop:
            results = manager.test_notifications()
            assert 'desktop' in results
            assert results['desktop'] is True
            mock_desktop.assert_called_once()

    def test_test_notifications_slack_only(self):
        """Test notifications with only Slack enabled."""
        manager = NotificationManager({
            'notifications': {
                'desktop_enabled': False,
                'slack_enabled': True,
                'slack_webhook_url': 'https://hooks.slack.com/test'
            }
        })

        with patch.object(manager, '_send_slack_notification', return_value=True) as mock_slack:
            results = manager.test_notifications()
            assert 'slack' in results
            assert results['slack'] is True
            mock_slack.assert_called_once()
