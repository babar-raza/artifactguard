"""Validator for scanning projects for code violations.

DOCGEN:LLM-FIRST
Purpose: Scan projects for code style violations and issues
Usage: validator = Validator(config); violations = validator.scan_project(path)
Context: Core validation component used by CLI and pre-commit hooks
Dependencies: pathlib, subprocess, logging
Returns: List of violation dictionaries
"""

import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class Validator:
    """Project validator for code quality checks.

    DOCGEN:LLM-FIRST
    Purpose: Scan projects for violations using multiple linters
    Usage: Validator(config).scan_project(path)
    Context: Used by CLI validate command and pre-commit hooks
    Dependencies: subprocess for running external linters
    Returns: List of violation dicts with file, violation, severity
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize validator with configuration.

        Args:
            config: Optional configuration dict
        """
        self.config = config or {}
        self.enabled_checks = self.config.get('validation', {}).get('enabled_checks', [
            'flake8',
            'mypy',
            'black',
        ])

    def scan_project(self, project_path: Path) -> List[Dict[str, Any]]:
        """Scan project for violations.

        DOCGEN:LLM-FIRST
        Purpose: Run all enabled checks on project
        Usage: violations = validator.scan_project(Path('.'))
        Context: Main entry point for validation
        Dependencies: subprocess for external tools
        Returns: List of violation dicts

        Args:
            project_path: Path to project directory

        Returns:
            List of violation dictionaries
        """
        violations = []

        for check in self.enabled_checks:
            try:
                check_violations = self._run_check(check, project_path)
                violations.extend(check_violations)
            except Exception as e:
                logger.warning(f"[!] Check {check} failed: {e}")

        return violations

    def _run_check(self, check: str, project_path: Path) -> List[Dict[str, Any]]:
        """Run a specific check.

        Args:
            check: Check name (flake8, mypy, black)
            project_path: Path to project

        Returns:
            List of violation dicts
        """
        if check == 'flake8':
            return self._run_flake8(project_path)
        elif check == 'mypy':
            return self._run_mypy(project_path)
        elif check == 'black':
            return self._run_black(project_path)
        else:
            logger.warning(f"[!] Unknown check: {check}")
            return []

    def _run_flake8(self, project_path: Path) -> List[Dict[str, Any]]:
        """Run flake8 linter.

        Args:
            project_path: Path to project

        Returns:
            List of violations
        """
        try:
            result = subprocess.run(
                ['python', '-m', 'flake8', '--format=%(path)s:%(row)d:%(col)d: %(code)s %(text)s', str(project_path)],
                capture_output=True,
                text=True,
                timeout=60
            )

            violations = []
            for line in result.stdout.strip().split('\n'):
                if line:
                    parts = line.split(':', 3)
                    if len(parts) >= 4:
                        violations.append({
                            'file': parts[0],
                            'line': int(parts[1]) if parts[1].isdigit() else 0,
                            'column': int(parts[2]) if parts[2].isdigit() else 0,
                            'violation': parts[3].strip(),
                            'severity': self._get_severity(parts[3]),
                            'source': 'flake8'
                        })

            return violations

        except FileNotFoundError:
            logger.debug("[*] flake8 not found - skipping")
            return []
        except subprocess.TimeoutExpired:
            logger.warning("[!] flake8 timed out")
            return []

    def _run_mypy(self, project_path: Path) -> List[Dict[str, Any]]:
        """Run mypy type checker.

        Args:
            project_path: Path to project

        Returns:
            List of violations
        """
        try:
            result = subprocess.run(
                ['python', '-m', 'mypy', '--ignore-missing-imports', str(project_path)],
                capture_output=True,
                text=True,
                timeout=120
            )

            violations = []
            for line in result.stdout.strip().split('\n'):
                if line and ':' in line:
                    parts = line.split(':', 3)
                    if len(parts) >= 4:
                        violations.append({
                            'file': parts[0],
                            'line': int(parts[1]) if parts[1].isdigit() else 0,
                            'column': 0,
                            'violation': parts[3].strip() if len(parts) > 3 else parts[2].strip(),
                            'severity': 2,  # Type errors are high severity
                            'source': 'mypy'
                        })

            return violations

        except FileNotFoundError:
            logger.debug("[*] mypy not found - skipping")
            return []
        except subprocess.TimeoutExpired:
            logger.warning("[!] mypy timed out")
            return []

    def _run_black(self, project_path: Path) -> List[Dict[str, Any]]:
        """Run black formatter check.

        Args:
            project_path: Path to project

        Returns:
            List of violations (files that need formatting)
        """
        try:
            result = subprocess.run(
                ['python', '-m', 'black', '--check', '--diff', str(project_path)],
                capture_output=True,
                text=True,
                timeout=60
            )

            violations = []
            if result.returncode != 0:
                # Parse files that need formatting
                for line in result.stderr.strip().split('\n'):
                    if line.startswith('would reformat'):
                        file_path = line.replace('would reformat ', '').strip()
                        violations.append({
                            'file': file_path,
                            'line': 0,
                            'column': 0,
                            'violation': 'File needs formatting',
                            'severity': 3,  # Formatting is low severity
                            'source': 'black'
                        })

            return violations

        except FileNotFoundError:
            logger.debug("[*] black not found - skipping")
            return []
        except subprocess.TimeoutExpired:
            logger.warning("[!] black timed out")
            return []

    def _get_severity(self, violation: str) -> int:
        """Get severity level from violation text.

        Args:
            violation: Violation description

        Returns:
            Severity level (1=critical, 2=high, 3=medium)
        """
        violation_lower = violation.lower()

        # Critical issues (SEV-1)
        if any(x in violation_lower for x in ['security', 'vulnerability', 'injection']):
            return 1

        # High priority (SEV-2)
        if any(x in violation_lower for x in ['error', 'undefined', 'type:']):
            return 2

        # Medium priority (SEV-3)
        return 3

    def scan_file(self, file_path: Path) -> List[Dict[str, Any]]:
        """Scan a single file for violations.

        Args:
            file_path: Path to file

        Returns:
            List of violations for the file
        """
        violations = self.scan_project(file_path.parent)
        return [v for v in violations if v.get('file') == str(file_path)]
