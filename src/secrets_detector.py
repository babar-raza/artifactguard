"""Detect secrets in code before applying fixes.

DOCGEN:LLM-FIRST
Purpose: Scan code for potential hardcoded secrets and sensitive data
Usage: detector = SecretsDetector(); is_safe, reasons = detector.is_safe(code)
Context: Security component integrated with PatchGuard to prevent accidental secret commits
Dependencies: re, typing
Returns: SecretsDetector instance with scan and validation capabilities
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class SecretFinding:
    """A detected secret in code.

    DOCGEN:LLM-FIRST
    Purpose: Data class representing a detected secret
    Usage: finding = SecretFinding(secret_type='api_key', match='AKIAIOSFODNN7EXAMPLE', ...)
    Context: Returned by SecretsDetector.scan() for each finding
    Dependencies: dataclasses
    Returns: SecretFinding instance with detection details
    """

    secret_type: str
    match: str
    line_number: int
    column: int
    severity: str  # 'critical', 'high', 'medium', 'low'
    description: str


class SecretsDetector:
    """Scan code for potential secrets and sensitive data.

    DOCGEN:LLM-FIRST
    Purpose: Detect hardcoded secrets before they can be committed
    Usage: detector = SecretsDetector(config); findings = detector.scan(code)
    Context: Integrated with PatchGuard for AI-generated code validation
    Dependencies: re for pattern matching
    Returns: SecretsDetector instance with scan capabilities

    Features:
    - Multiple secret type patterns (API keys, passwords, tokens, etc.)
    - Configurable sensitivity
    - Line number and position tracking
    - Severity classification
    - Allowlist support for false positives
    """

    # Default patterns for common secrets
    DEFAULT_PATTERNS = {
        'api_key': {
            'pattern': r'(?i)(api[_-]?key|apikey)\s*[:=]\s*["\']([a-zA-Z0-9_-]{20,})["\']',
            'severity': 'high',
            'description': 'Hardcoded API key detected'
        },
        'password': {
            'pattern': r'(?i)(password|passwd|pwd|secret)\s*[:=]\s*["\'](.{8,})["\']',
            'severity': 'critical',
            'description': 'Hardcoded password or secret detected'
        },
        'private_key': {
            'pattern': r'-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----',
            'severity': 'critical',
            'description': 'Private key detected'
        },
        'aws_access_key': {
            'pattern': r'AKIA[0-9A-Z]{16}',
            'severity': 'critical',
            'description': 'AWS access key ID detected'
        },
        'aws_secret_key': {
            'pattern': r'(?i)(aws[_-]?secret[_-]?access[_-]?key)\s*[:=]\s*["\']([a-zA-Z0-9/+=]{40})["\']',
            'severity': 'critical',
            'description': 'AWS secret access key detected'
        },
        'jwt': {
            'pattern': r'eyJ[a-zA-Z0-9_-]{10,}\.eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}',
            'severity': 'high',
            'description': 'JWT token detected'
        },
        'github_token': {
            'pattern': r'gh[ps]_[a-zA-Z0-9]{36,}',
            'severity': 'critical',
            'description': 'GitHub personal access token detected'
        },
        'github_app_token': {
            'pattern': r'ghu_[a-zA-Z0-9]{36,}',
            'severity': 'critical',
            'description': 'GitHub app token detected'
        },
        'slack_token': {
            'pattern': r'xox[baprs]-[0-9]{10,13}-[a-zA-Z0-9-]+',
            'severity': 'high',
            'description': 'Slack token detected'
        },
        'slack_webhook': {
            'pattern': r'https://hooks\.slack\.com/services/T[a-zA-Z0-9_]+/B[a-zA-Z0-9_]+/[a-zA-Z0-9_]+',
            'severity': 'high',
            'description': 'Slack webhook URL detected'
        },
        'azure_connection_string': {
            'pattern': r'DefaultEndpointsProtocol=https;AccountName=[^;]+;AccountKey=[^;]+',
            'severity': 'critical',
            'description': 'Azure storage connection string detected'
        },
        'google_api_key': {
            'pattern': r'AIza[0-9A-Za-z_-]{35}',
            'severity': 'high',
            'description': 'Google API key detected'
        },
        'stripe_key': {
            'pattern': r'sk_live_[a-zA-Z0-9]{24,}',
            'severity': 'critical',
            'description': 'Stripe live secret key detected'
        },
        'stripe_test_key': {
            'pattern': r'sk_test_[a-zA-Z0-9]{24,}',
            'severity': 'medium',
            'description': 'Stripe test secret key detected'
        },
        'twilio_key': {
            'pattern': r'SK[a-fA-F0-9]{32}',
            'severity': 'high',
            'description': 'Twilio API key detected'
        },
        'sendgrid_key': {
            'pattern': r'SG\.[a-zA-Z0-9_-]{22}\.[a-zA-Z0-9_-]{43}',
            'severity': 'high',
            'description': 'SendGrid API key detected'
        },
        'ssh_private_key': {
            'pattern': r'-----BEGIN OPENSSH PRIVATE KEY-----',
            'severity': 'critical',
            'description': 'SSH private key detected'
        },
        'database_url': {
            'pattern': r'(?i)(postgres|mysql|mongodb|redis)://[^:]+:[^@]+@[^/]+',
            'severity': 'critical',
            'description': 'Database connection URL with credentials detected'
        },
        'basic_auth': {
            'pattern': r'(?i)authorization:\s*basic\s+[a-zA-Z0-9+/=]{20,}',
            'severity': 'high',
            'description': 'Basic authentication header detected'
        },
        'bearer_token': {
            'pattern': r'(?i)authorization:\s*bearer\s+[a-zA-Z0-9._-]{20,}',
            'severity': 'high',
            'description': 'Bearer token in header detected'
        },
        'npm_token': {
            'pattern': r'npm_[a-zA-Z0-9]{36}',
            'severity': 'high',
            'description': 'NPM access token detected'
        },
        'pypi_token': {
            'pattern': r'pypi-AgEIcHlwaS5vcmc[a-zA-Z0-9_-]+',
            'severity': 'high',
            'description': 'PyPI API token detected'
        },
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize secrets detector with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Initialize SecretsDetector with patterns and config
        Usage: detector = SecretsDetector(config)
        Context: Called once at system startup
        Dependencies: re for pattern compilation
        Returns: None (initializes instance state)

        Args:
            config: Optional configuration dict with custom patterns and allowlist
        """
        self.config = config or {}
        security_config = self.config.get('security', {})

        # Compile default patterns
        self.patterns: Dict[str, Dict[str, Any]] = {}
        for name, pattern_info in self.DEFAULT_PATTERNS.items():
            self.patterns[name] = {
                'regex': re.compile(pattern_info['pattern']),
                'severity': pattern_info['severity'],
                'description': pattern_info['description']
            }

        # Add custom patterns from config
        custom_patterns = security_config.get('custom_secret_patterns', {})
        for name, pattern_info in custom_patterns.items():
            self.patterns[name] = {
                'regex': re.compile(pattern_info['pattern']),
                'severity': pattern_info.get('severity', 'medium'),
                'description': pattern_info.get('description', f'Custom pattern: {name}')
            }

        # Load allowlist for false positives
        self.allowlist = set(security_config.get('secrets_allowlist', []))

        # Enabled flag
        self.enabled = security_config.get('secrets_detection', True)

        logger.debug(f"SecretsDetector initialized with {len(self.patterns)} patterns")

    def scan(self, code: str) -> List[SecretFinding]:
        """Scan code for secrets.

        DOCGEN:LLM-FIRST
        Purpose: Scan code string for potential secrets
        Usage: findings = detector.scan(code_content)
        Context: Main scanning method called by is_safe() and validate()
        Dependencies: re pattern matching
        Returns: List of SecretFinding instances

        Args:
            code: Code content to scan

        Returns:
            List of SecretFinding instances for each detected secret
        """
        if not self.enabled:
            return []

        findings = []
        lines = code.split('\n')

        for secret_type, pattern_info in self.patterns.items():
            regex = pattern_info['regex']
            severity = pattern_info['severity']
            description = pattern_info['description']

            # Scan each line
            for line_num, line in enumerate(lines, 1):
                for match in regex.finditer(line):
                    match_text = match.group(0)

                    # Check allowlist
                    if self._is_allowlisted(match_text):
                        continue

                    # Create finding
                    finding = SecretFinding(
                        secret_type=secret_type,
                        match=self._mask_secret(match_text),
                        line_number=line_num,
                        column=match.start(),
                        severity=severity,
                        description=description
                    )
                    findings.append(finding)
                    logger.debug(f"Found {secret_type} at line {line_num}")

        return findings

    def scan_file(self, file_path: Path) -> List[SecretFinding]:
        """Scan a file for secrets.

        DOCGEN:LLM-FIRST
        Purpose: Scan a file for potential secrets
        Usage: findings = detector.scan_file(Path('config.py'))
        Context: Convenience method for file-based scanning
        Dependencies: pathlib
        Returns: List of SecretFinding instances

        Args:
            file_path: Path to file to scan

        Returns:
            List of SecretFinding instances
        """
        try:
            code = file_path.read_text(encoding='utf-8')
            return self.scan(code)
        except Exception as e:
            logger.warning(f"Failed to scan file {file_path}: {e}")
            return []

    def is_safe(self, code: str) -> Tuple[bool, List[str]]:
        """Check if code is safe (no secrets).

        DOCGEN:LLM-FIRST
        Purpose: Quick check if code contains any secrets
        Usage: is_safe, reasons = detector.is_safe(code)
        Context: Used by PatchGuard for pass/fail validation
        Dependencies: scan()
        Returns: Tuple of (is_safe: bool, reasons: List[str])

        Args:
            code: Code content to check

        Returns:
            Tuple of (is_safe, list of reasons if unsafe)
        """
        if not self.enabled:
            return True, []

        findings = self.scan(code)

        if findings:
            reasons = []
            for finding in findings:
                reason = f"[{finding.severity.upper()}] {finding.description}: " \
                         f"{finding.match} (line {finding.line_number})"
                reasons.append(reason)
            return False, reasons

        return True, []

    def validate_diff(self, original: str, fixed: str) -> Tuple[bool, List[str]]:
        """Validate that a fix doesn't introduce new secrets.

        DOCGEN:LLM-FIRST
        Purpose: Check that AI fix doesn't introduce secrets not in original
        Usage: is_valid, reasons = detector.validate_diff(original, fixed)
        Context: More lenient check that allows existing secrets
        Dependencies: scan()
        Returns: Tuple of (is_valid: bool, reasons: List[str])

        Args:
            original: Original code content
            fixed: Fixed code content

        Returns:
            Tuple of (is_valid, list of reasons if invalid)
        """
        if not self.enabled:
            return True, []

        # Get secrets in original
        original_findings = self.scan(original)
        original_secrets = {f.match for f in original_findings}

        # Get secrets in fixed
        fixed_findings = self.scan(fixed)

        # Check for NEW secrets (not in original)
        new_secrets = []
        for finding in fixed_findings:
            if finding.match not in original_secrets:
                new_secrets.append(finding)

        if new_secrets:
            reasons = []
            for finding in new_secrets:
                reason = f"[NEW SECRET] {finding.description}: " \
                         f"{finding.match} (line {finding.line_number})"
                reasons.append(reason)
            return False, reasons

        return True, []

    def _is_allowlisted(self, match: str) -> bool:
        """Check if match is in allowlist.

        DOCGEN:LLM-FIRST
        Purpose: Check if detected secret is allowlisted (false positive)
        Usage: is_allowed = self._is_allowlisted(match_text)
        Context: Filter out known false positives
        Dependencies: None
        Returns: True if allowlisted

        Args:
            match: Matched text to check

        Returns:
            True if in allowlist
        """
        return match in self.allowlist

    def _mask_secret(self, secret: str, visible_chars: int = 8) -> str:
        """Mask secret for safe logging.

        DOCGEN:LLM-FIRST
        Purpose: Partially mask secret for safe logging/display
        Usage: masked = self._mask_secret('sk_live_abc123xyz')
        Context: Security measure to avoid logging full secrets
        Dependencies: None
        Returns: Masked string

        Args:
            secret: Secret to mask
            visible_chars: Number of chars to keep visible at start

        Returns:
            Masked string (e.g., 'sk_live_***')
        """
        if len(secret) <= visible_chars:
            return '*' * len(secret)
        return secret[:visible_chars] + '***'

    def get_statistics(self) -> Dict[str, Any]:
        """Get detector statistics.

        DOCGEN:LLM-FIRST
        Purpose: Get statistics about detector configuration
        Usage: stats = detector.get_statistics()
        Context: Diagnostic method for reporting
        Dependencies: None
        Returns: Dictionary with detector stats

        Returns:
            Dictionary with pattern counts and config
        """
        return {
            'enabled': self.enabled,
            'pattern_count': len(self.patterns),
            'patterns': list(self.patterns.keys()),
            'allowlist_size': len(self.allowlist)
        }

    def add_to_allowlist(self, secret: str) -> None:
        """Add a secret to the allowlist.

        DOCGEN:LLM-FIRST
        Purpose: Add a false positive to the allowlist
        Usage: detector.add_to_allowlist('example-api-key-12345')
        Context: Runtime allowlist management
        Dependencies: None
        Returns: None

        Args:
            secret: Secret string to allowlist
        """
        self.allowlist.add(secret)
        logger.info(f"Added secret to allowlist: {self._mask_secret(secret)}")

    def get_severity_counts(self, findings: List[SecretFinding]) -> Dict[str, int]:
        """Count findings by severity.

        DOCGEN:LLM-FIRST
        Purpose: Aggregate findings by severity level
        Usage: counts = detector.get_severity_counts(findings)
        Context: Reporting and dashboard display
        Dependencies: None
        Returns: Dictionary mapping severity to count

        Args:
            findings: List of SecretFinding instances

        Returns:
            Dict mapping severity level to count
        """
        counts = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
        for finding in findings:
            if finding.severity in counts:
                counts[finding.severity] += 1
        return counts
