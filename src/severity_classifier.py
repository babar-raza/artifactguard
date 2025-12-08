"""Severity classification engine for violations.

Routes violations to appropriate fix handlers based on complexity.
Prevents infinite fix loops with tracking mechanism.

DOCGEN:LLM-FIRST
Purpose: Classify violations by severity and route to appropriate fix handlers
Usage: Instantiate SeverityClassifier with config, call classify() on violations
Context: Core component of auto-fix pipeline that prevents infinite loops
Dependencies: re, pathlib, typing, dataclasses, datetime
Returns: ViolationClassification objects with severity and handler routing
"""

import re
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class ViolationClassification:
    """Result of violation classification.

    DOCGEN:LLM-FIRST
    Purpose: Store classification results including severity, handler, and tracking info
    Usage: Returned by SeverityClassifier.classify() to represent a classified violation
    Context: Data container for violation metadata used throughout fix pipeline
    Dependencies: dataclasses, datetime
    Returns: Dataclass instance with severity level, handler type, and fix tracking
    """
    severity: int  # 1-6
    description: str
    handler: str  # "direct", "ollama_small", "ollama_medium", "ollama_large", "manual"
    fix_attempts: int = 0
    last_attempt: datetime = None


class SeverityClassifier:
    """Classifies violations into severity levels 1-6.

    DOCGEN:LLM-FIRST
    Purpose: Map violations to SEV-1 through SEV-6 based on complexity and routing needs
    Usage: Initialize with config dict, call classify() with file path and violation text
    Context: Central routing component that determines fix strategy and prevents loops
    Dependencies: re, pathlib, datetime, ViolationClassification
    Returns: SeverityClassifier instance with pattern matching and fix tracking
    """

    # Severity patterns (ordered by priority)
    PATTERNS = {
        # SEV-1: Formatting (no AI needed)
        1: [
            r'auto-format',
            r'black.*formatting',
            r'trailing whitespace',
            r'line too long',
            r'missing final newline',
            r'indentation',
            r'whitespace',
            r'emoji',                  # Emoji violations (Windows compat)
            r'unicode.*encode',        # Unicode encoding issues
            r'charmap.*codec'          # cp1252 encoding errors
        ],

        # SEV-2: Imports (direct fix)
        2: [
            r'unused import',
            r'import not at top',
            r'import.*not found',
            r'circular import',
            r'import.*order',
            r'isort'
        ],

        # SEV-3: Documentation (fast Ollama)
        3: [
            r'missing docstring',
            r'incomplete.*docstring',
            r'DOCGEN:LLM-FIRST',
            r'documentation.*incomplete',
            r'docstring.*too short',
            r'missing.*DOCGEN'
        ],

        # SEV-4: Tests (powerful Ollama)
        4: [
            r'missing.*test',
            r'test coverage',
            r'no.*test.*found',
            r'untested.*code',
            r'pytest',
            r'test.*fail'
        ],

        # SEV-5: Logic (medium Ollama)
        5: [
            r'logic error',
            r'bug.*detected',
            r'incorrect.*implementation',
            r'validation.*failed',
            r'type.*error',
            r'runtime.*error'
        ],

        # SEV-6: Architecture (manual review)
        6: [
            r'architectural.*violation',
            r'design.*pattern.*violation',
            r'major.*refactor',
            r'breaking.*change',
            r'security.*vulnerability'
        ]
    }

    # Handler mapping
    HANDLERS = {
        1: "direct",
        2: "direct",
        3: "ollama_small",    # qwen2.5-coder:7b
        4: "ollama_large",    # deepseek-coder-v2:16b
        5: "ollama_medium",   # qwen2.5-coder:14b
        6: "manual"
    }

    def __init__(self, config: Dict):
        """Initialize classifier.

        DOCGEN:LLM-FIRST
        Purpose: Initialize severity classifier with config and fix tracking state
        Usage: Called once at startup with merged global config dictionary
        Context: Sets up pattern matching and fix tracking mechanism parameters
        Dependencies: Dict from typing
        Returns: None (initializes instance state)

        Args:
            config: Global config with fix tracking settings
        """
        self.config = config
        self.fix_tracker: Dict[str, ViolationClassification] = {}
        self.max_fix_attempts = config.get('max_fix_attempts', 3)
        self.fix_cooldown_minutes = config.get('fix_cooldown_minutes', 30)

    def classify(self, file_path: Path, violations: str) -> ViolationClassification:
        """Classify violation severity.

        DOCGEN:LLM-FIRST
        Purpose: Match violation text against patterns to determine SEV-1 through SEV-6
        Usage: Call with file path and violation description from validator output
        Context: Primary classification method that routes violations to handlers
        Dependencies: Path, re for pattern matching, ViolationClassification
        Returns: ViolationClassification with severity level and handler assignment

        Args:
            file_path: File with violations
            violations: Violation description from validator

        Returns:
            ViolationClassification with severity 1-6
        """
        violations_lower = violations.lower()

        # Check each severity level (ordered by priority)
        for severity, patterns in self.PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, violations_lower):
                    return ViolationClassification(
                        severity=severity,
                        description=violations,
                        handler=self.HANDLERS[severity]
                    )

        # Default: SEV-3 (documentation) for unknown violations
        return ViolationClassification(
            severity=3,
            description=violations,
            handler="ollama_small"
        )

    def should_attempt_fix(self, file_path: Path, classification: ViolationClassification) -> Tuple[bool, str]:
        """Check if fix should be attempted (prevents infinite loops).

        Implements fix tracking mechanism to prevent:
        - Infinite fix loops
        - Rapid-fire fix attempts
        - Repeated failures

        DOCGEN:LLM-FIRST
        Purpose: Prevent infinite loops by tracking fix attempts and enforcing cooldowns
        Usage: Call before attempting any fix to check if it should proceed
        Context: Critical safety mechanism that prevents resource exhaustion
        Dependencies: Path, ViolationClassification, datetime for timing checks
        Returns: Tuple of (should_fix: bool, reason: str) explaining decision

        Args:
            file_path: File being fixed
            classification: Violation classification

        Returns:
            (should_fix: bool, reason: str)
        """
        tracking_key = f"{file_path}:{classification.description[:50]}"

        # Check fix history
        if tracking_key in self.fix_tracker:
            previous = self.fix_tracker[tracking_key]

            # Check max attempts first
            if previous.fix_attempts >= self.max_fix_attempts:
                return False, f"Max attempts reached ({self.max_fix_attempts})"

            # Check cooldown period only if cooldown is configured (> 0)
            if self.fix_cooldown_minutes > 0 and previous.last_attempt:
                elapsed = datetime.now() - previous.last_attempt
                cooldown = timedelta(minutes=self.fix_cooldown_minutes)
                if elapsed < cooldown:
                    remaining = (cooldown - elapsed).seconds // 60
                    return False, f"Cooldown active ({remaining}m remaining)"

        # Update tracker (increment attempts before returning)
        if tracking_key in self.fix_tracker:
            self.fix_tracker[tracking_key].fix_attempts += 1
            self.fix_tracker[tracking_key].last_attempt = datetime.now()
        else:
            classification.fix_attempts = 1
            classification.last_attempt = datetime.now()
            self.fix_tracker[tracking_key] = classification

        return True, "OK"

    def reset_tracker(self, file_path: Path):
        """Reset fix tracking for a file (after successful fix).

        DOCGEN:LLM-FIRST
        Purpose: Clear fix attempt history after successful fix to allow future fixes
        Usage: Call after fix validation confirms success to reset tracking state
        Context: Cleanup method that prevents false positives in loop detection
        Dependencies: Path for file identification
        Returns: None (modifies internal fix_tracker state)

        Args:
            file_path: File that was successfully fixed
        """
        keys_to_remove = [k for k in self.fix_tracker.keys() if k.startswith(str(file_path))]
        for key in keys_to_remove:
            del self.fix_tracker[key]

    def get_model_for_severity(self, severity: int) -> str:
        """Get Ollama model for severity level.

        DOCGEN:LLM-FIRST
        Purpose: Map severity level to appropriate Ollama model size and capability
        Usage: Call with severity 1-6 to get model name for Ollama API calls
        Context: Routing logic that selects model based on fix complexity
        Dependencies: config dict with models section
        Returns: String model name for Ollama (e.g. 'qwen2.5-coder:7b')

        Args:
            severity: Severity level 1-6

        Returns:
            str: Model name for Ollama
        """
        model_map = self.config.get('models', {})

        if severity == 3:
            return model_map.get('docstrings', {}).get('model', 'qwen2.5-coder:7b')
        elif severity == 4:
            return model_map.get('tests', {}).get('model', 'deepseek-coder-v2:16b')
        elif severity == 5:
            return model_map.get('logic', {}).get('model', 'qwen2.5-coder:14b')
        else:
            return 'qwen2.5-coder:7b'  # Default for any other case

    def get_tracking_stats(self) -> Dict[str, int]:
        """Get statistics about current fix tracking state.

        DOCGEN:LLM-FIRST
        Purpose: Provide visibility into fix tracking state for monitoring and debugging
        Usage: Call to get metrics on tracked violations and attempt counts
        Context: Diagnostic tool for understanding system behavior and loop prevention
        Dependencies: Dict from typing
        Returns: Dictionary with tracking statistics (total, by severity, etc)

        Returns:
            Dict with tracking statistics
        """
        stats = {
            'total_tracked': len(self.fix_tracker),
            'by_severity': {},
            'max_attempts_reached': 0
        }

        for classification in self.fix_tracker.values():
            sev = classification.severity
            stats['by_severity'][sev] = stats['by_severity'].get(sev, 0) + 1
            if classification.fix_attempts >= self.max_fix_attempts:
                stats['max_attempts_reached'] += 1

        return stats
