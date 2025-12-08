"""Desktop and Slack notification system for ArtifactGuard.

Provides real-time notifications when auto-fix runs, especially for
fixes requiring human review.

DOCGEN:LLM-FIRST
Purpose: Send desktop and Slack notifications for fix events
Usage: NotificationManager(config).notify(event_type, title, message, details)
Context: Integrates with FixPipeline to alert developers of changes
Dependencies: subprocess, requests, platform, typing
Returns: NotificationManager instance with platform-aware notification methods
"""

import json
import logging
import platform
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class NotificationEvent:
    """Represents a notification event.

    DOCGEN:LLM-FIRST
    Purpose: Data container for notification details
    Usage: Created by FixPipeline and passed to NotificationManager
    Context: Standardizes notification data across all notification types
    Dependencies: dataclasses
    Returns: NotificationEvent instance with event metadata
    """
    event_type: str  # fix_applied, review_required, fix_failed, rollback
    title: str
    message: str
    file_path: Optional[Path] = None
    severity: Optional[int] = None
    confidence: Optional[float] = None
    handler: Optional[str] = None
    error: Optional[str] = None


class NotificationManager:
    """Manages desktop and Slack notifications.

    DOCGEN:LLM-FIRST
    Purpose: Send notifications via desktop and/or Slack based on config
    Usage: manager = NotificationManager(config); manager.notify(event)
    Context: Central notification hub for all fix pipeline events
    Dependencies: subprocess (desktop), requests (Slack), threading
    Returns: NotificationManager instance with async notification capability
    """

    # Event type to icon mapping for desktop notifications
    ICONS = {
        'fix_applied': '[+]',
        'review_required': '[!]',
        'fix_failed': '[-]',
        'rollback': '[<]',
    }

    # Event type to Slack emoji mapping
    SLACK_EMOJI = {
        'fix_applied': ':white_check_mark:',
        'review_required': ':warning:',
        'fix_failed': ':x:',
        'rollback': ':rewind:',
    }

    # Event type to Slack color mapping
    SLACK_COLORS = {
        'fix_applied': '#36a64f',  # Green
        'review_required': '#ff9800',  # Orange
        'fix_failed': '#ff0000',  # Red
        'rollback': '#2196f3',  # Blue
    }

    def __init__(self, config: Dict[str, Any]):
        """Initialize notification manager.

        DOCGEN:LLM-FIRST
        Purpose: Configure notification channels based on config
        Usage: Called once at startup with merged config
        Context: Reads notification settings from config dict
        Dependencies: Dict from typing
        Returns: None (initializes instance state)

        Args:
            config: Global config with notifications section
        """
        self.config = config
        notif_config = config.get('notifications', {})

        self.desktop_enabled = notif_config.get('desktop_enabled', True)
        self.slack_enabled = notif_config.get('slack_enabled', False)
        self.slack_webhook_url = notif_config.get('slack_webhook_url', '')
        self.notify_on = notif_config.get('notify_on', [
            'fix_applied', 'review_required', 'fix_failed', 'rollback'
        ])

        self.platform = platform.system().lower()
        logger.info(f"[*] NotificationManager initialized (desktop={self.desktop_enabled}, slack={self.slack_enabled})")

    def notify(self, event: NotificationEvent) -> None:
        """Send notification for an event.

        DOCGEN:LLM-FIRST
        Purpose: Route notification to appropriate channels
        Usage: manager.notify(NotificationEvent(...))
        Context: Main entry point for sending notifications
        Dependencies: NotificationEvent, threading
        Returns: None (fires notifications asynchronously)

        Args:
            event: Notification event with details
        """
        # Check if we should notify for this event type
        if event.event_type not in self.notify_on:
            logger.debug(f"Skipping notification for {event.event_type} (not in notify_on)")
            return

        # Send notifications asynchronously to avoid blocking
        if self.desktop_enabled:
            thread = threading.Thread(
                target=self._send_desktop_notification,
                args=(event,),
                daemon=True
            )
            thread.start()

        if self.slack_enabled and self.slack_webhook_url:
            thread = threading.Thread(
                target=self._send_slack_notification,
                args=(event,),
                daemon=True
            )
            thread.start()

    def notify_fix_applied(
        self,
        file_path: Path,
        handler: str,
        confidence: Optional[float] = None
    ) -> None:
        """Convenience method for fix_applied notifications.

        Args:
            file_path: Path to the fixed file
            handler: Handler that applied the fix
            confidence: Optional confidence score
        """
        icon = self.ICONS['fix_applied']
        title = f"{icon} Auto-Fix Applied"
        message = f"Fixed {file_path.name} using {handler}"
        if confidence:
            message += f" (confidence: {confidence:.0%})"

        self.notify(NotificationEvent(
            event_type='fix_applied',
            title=title,
            message=message,
            file_path=file_path,
            handler=handler,
            confidence=confidence
        ))

    def notify_review_required(
        self,
        file_path: Path,
        reason: str,
        confidence: float
    ) -> None:
        """Convenience method for review_required notifications.

        Args:
            file_path: Path to the file needing review
            reason: Reason review is needed
            confidence: Confidence score that triggered review
        """
        icon = self.ICONS['review_required']
        title = f"{icon} Review Required"
        message = f"{file_path.name}: {reason} (confidence: {confidence:.0%})"

        self.notify(NotificationEvent(
            event_type='review_required',
            title=title,
            message=message,
            file_path=file_path,
            confidence=confidence
        ))

    def notify_fix_failed(
        self,
        file_path: Path,
        error: str
    ) -> None:
        """Convenience method for fix_failed notifications.

        Args:
            file_path: Path to the file that failed to fix
            error: Error message
        """
        icon = self.ICONS['fix_failed']
        title = f"{icon} Auto-Fix Failed"
        message = f"Failed to fix {file_path.name}: {error}"

        self.notify(NotificationEvent(
            event_type='fix_failed',
            title=title,
            message=message,
            file_path=file_path,
            error=error
        ))

    def notify_rollback(
        self,
        file_path: Path,
        reason: str
    ) -> None:
        """Convenience method for rollback notifications.

        Args:
            file_path: Path to the rolled-back file
            reason: Reason for rollback
        """
        icon = self.ICONS['rollback']
        title = f"{icon} Fix Rolled Back"
        message = f"Rolled back {file_path.name}: {reason}"

        self.notify(NotificationEvent(
            event_type='rollback',
            title=title,
            message=message,
            file_path=file_path,
            error=reason
        ))

    def _send_desktop_notification(self, event: NotificationEvent) -> bool:
        """Send desktop notification based on platform.

        DOCGEN:LLM-FIRST
        Purpose: Platform-specific desktop notification dispatch
        Usage: Called internally by notify() in a thread
        Context: Handles Windows/macOS/Linux differences
        Dependencies: subprocess, platform
        Returns: True if notification sent successfully

        Args:
            event: Notification event

        Returns:
            True if sent successfully, False otherwise
        """
        try:
            if self.platform == 'windows':
                return self._send_windows_notification(event)
            elif self.platform == 'darwin':
                return self._send_macos_notification(event)
            elif self.platform == 'linux':
                return self._send_linux_notification(event)
            else:
                logger.warning(f"Desktop notifications not supported on {self.platform}")
                return False
        except Exception as e:
            logger.error(f"Failed to send desktop notification: {e}")
            return False

    def _send_windows_notification(self, event: NotificationEvent) -> bool:
        """Send Windows toast notification.

        Uses PowerShell's BurntToast module if available,
        otherwise falls back to basic balloon tip.
        """
        try:
            # Try using PowerShell with BurntToast (if installed)
            ps_script = f'''
            $ErrorActionPreference = "SilentlyContinue"
            if (Get-Command New-BurntToastNotification -ErrorAction SilentlyContinue) {{
                New-BurntToastNotification -Text "{event.title}", "{event.message}"
            }} else {{
                # Fallback to basic Windows notification
                Add-Type -AssemblyName System.Windows.Forms
                $balloon = New-Object System.Windows.Forms.NotifyIcon
                $balloon.Icon = [System.Drawing.SystemIcons]::Information
                $balloon.BalloonTipTitle = "{event.title}"
                $balloon.BalloonTipText = "{event.message}"
                $balloon.Visible = $true
                $balloon.ShowBalloonTip(5000)
                Start-Sleep -Seconds 1
                $balloon.Dispose()
            }}
            '''
            subprocess.run(
                ['powershell', '-Command', ps_script],
                capture_output=True,
                timeout=10
            )
            logger.debug(f"Windows notification sent: {event.title}")
            return True
        except subprocess.TimeoutExpired:
            logger.warning("Windows notification timed out")
            return False
        except Exception as e:
            logger.error(f"Windows notification failed: {e}")
            return False

    def _send_macos_notification(self, event: NotificationEvent) -> bool:
        """Send macOS notification using osascript."""
        try:
            # Escape quotes for AppleScript
            title = event.title.replace('"', '\\"')
            message = event.message.replace('"', '\\"')

            script = f'display notification "{message}" with title "{title}"'
            subprocess.run(
                ['osascript', '-e', script],
                capture_output=True,
                timeout=10
            )
            logger.debug(f"macOS notification sent: {event.title}")
            return True
        except subprocess.TimeoutExpired:
            logger.warning("macOS notification timed out")
            return False
        except Exception as e:
            logger.error(f"macOS notification failed: {e}")
            return False

    def _send_linux_notification(self, event: NotificationEvent) -> bool:
        """Send Linux notification using notify-send."""
        try:
            # Map event types to urgency levels
            urgency_map = {
                'fix_applied': 'normal',
                'review_required': 'critical',
                'fix_failed': 'critical',
                'rollback': 'normal',
            }
            urgency = urgency_map.get(event.event_type, 'normal')

            subprocess.run(
                ['notify-send', '-u', urgency, event.title, event.message],
                capture_output=True,
                timeout=10
            )
            logger.debug(f"Linux notification sent: {event.title}")
            return True
        except FileNotFoundError:
            logger.warning("notify-send not found. Install libnotify-bin.")
            return False
        except subprocess.TimeoutExpired:
            logger.warning("Linux notification timed out")
            return False
        except Exception as e:
            logger.error(f"Linux notification failed: {e}")
            return False

    def _send_slack_notification(self, event: NotificationEvent) -> bool:
        """Send Slack notification via webhook.

        DOCGEN:LLM-FIRST
        Purpose: Send rich Slack message with fix details
        Usage: Called internally by notify() in a thread
        Context: Uses Slack Block Kit for formatting
        Dependencies: requests (or urllib for no deps)
        Returns: True if notification sent successfully

        Args:
            event: Notification event

        Returns:
            True if sent successfully, False otherwise
        """
        try:
            import urllib.request
            import urllib.error

            emoji = self.SLACK_EMOJI.get(event.event_type, ':robot_face:')
            color = self.SLACK_COLORS.get(event.event_type, '#808080')

            # Build Slack message payload
            payload = {
                'attachments': [{
                    'color': color,
                    'blocks': [
                        {
                            'type': 'header',
                            'text': {
                                'type': 'plain_text',
                                'text': f"{emoji} {event.title}",
                                'emoji': True
                            }
                        },
                        {
                            'type': 'section',
                            'text': {
                                'type': 'mrkdwn',
                                'text': event.message
                            }
                        }
                    ]
                }]
            }

            # Add file path if available
            if event.file_path:
                payload['attachments'][0]['blocks'].append({
                    'type': 'context',
                    'elements': [{
                        'type': 'mrkdwn',
                        'text': f"*File:* `{event.file_path}`"
                    }]
                })

            # Add details fields
            fields = []
            if event.handler:
                fields.append(f"*Handler:* {event.handler}")
            if event.confidence is not None:
                fields.append(f"*Confidence:* {event.confidence:.0%}")
            if event.severity:
                fields.append(f"*Severity:* SEV-{event.severity}")
            if event.error:
                fields.append(f"*Error:* {event.error[:100]}")

            if fields:
                payload['attachments'][0]['blocks'].append({
                    'type': 'context',
                    'elements': [{
                        'type': 'mrkdwn',
                        'text': ' | '.join(fields)
                    }]
                })

            # Send to webhook
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(
                self.slack_webhook_url,
                data=data,
                headers={'Content-Type': 'application/json'}
            )
            urllib.request.urlopen(req, timeout=10)

            logger.debug(f"Slack notification sent: {event.title}")
            return True

        except urllib.error.HTTPError as e:
            logger.error(f"Slack webhook HTTP error: {e.code}")
            return False
        except urllib.error.URLError as e:
            logger.error(f"Slack webhook URL error: {e.reason}")
            return False
        except Exception as e:
            logger.error(f"Slack notification failed: {e}")
            return False

    def test_notifications(self) -> Dict[str, bool]:
        """Test all configured notification channels.

        Returns:
            Dict with channel names and success status
        """
        results = {}

        test_event = NotificationEvent(
            event_type='fix_applied',
            title='[*] ArtifactGuard Test',
            message='This is a test notification from ArtifactGuard.'
        )

        if self.desktop_enabled:
            results['desktop'] = self._send_desktop_notification(test_event)

        if self.slack_enabled and self.slack_webhook_url:
            results['slack'] = self._send_slack_notification(test_event)

        return results


# CLI for testing
if __name__ == '__main__':
    import sys

    # Simple test
    config = {
        'notifications': {
            'desktop_enabled': True,
            'slack_enabled': False,
        }
    }

    manager = NotificationManager(config)
    print("[*] Testing desktop notification...")
    results = manager.test_notifications()
    print(f"Results: {results}")

    if '--slack' in sys.argv:
        # Test Slack (requires webhook URL as argument)
        idx = sys.argv.index('--slack')
        if idx + 1 < len(sys.argv):
            webhook_url = sys.argv[idx + 1]
            config['notifications']['slack_enabled'] = True
            config['notifications']['slack_webhook_url'] = webhook_url
            manager = NotificationManager(config)
            print("[*] Testing Slack notification...")
            results = manager.test_notifications()
            print(f"Results: {results}")
