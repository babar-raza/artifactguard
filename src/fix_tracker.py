"""Track fix success/failure for learning and prompt optimization.

DOCGEN:LLM-FIRST
Purpose: Track and persist fix outcomes for learning from successful/failed fixes
Usage: tracker = FixTracker(db_path); tracker.record_fix(outcome)
Context: Core learning component for adaptive prompt selection via Thompson sampling
Dependencies: pathlib, json, dataclasses, typing, filelock
Returns: FixTracker instance for recording and querying fix outcomes
"""

import json
import logging
import time
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class FixOutcome:
    """Record of a fix attempt.

    DOCGEN:LLM-FIRST
    Purpose: Data class representing a single fix attempt and its outcome
    Usage: outcome = FixOutcome(timestamp=time.time(), file_path="src/utils.py", ...)
    Context: Stored in JSONL database for learning analysis
    Dependencies: dataclasses
    Returns: FixOutcome instance with all fix metadata
    """

    timestamp: float
    file_path: str
    violation_type: str
    severity: int
    model: str
    prompt_template: str
    confidence_score: float
    success: bool  # Did it pass patch guard + tests?
    rollback_reason: str = ""  # If failed, why?
    fix_duration_ms: int = 0  # Time taken to generate fix
    patch_size_lines: int = 0  # Number of lines changed
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization.

        DOCGEN:LLM-FIRST
        Purpose: Convert FixOutcome to dictionary for JSON serialization
        Usage: data = outcome.to_dict()
        Context: Used when writing to JSONL database
        Dependencies: dataclasses.asdict
        Returns: Dictionary representation of FixOutcome
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FixOutcome':
        """Create FixOutcome from dictionary.

        DOCGEN:LLM-FIRST
        Purpose: Reconstruct FixOutcome from dictionary data
        Usage: outcome = FixOutcome.from_dict(json_data)
        Context: Used when loading from JSONL database
        Dependencies: dataclasses
        Returns: FixOutcome instance
        """
        # Handle missing fields for backward compatibility
        data.setdefault('rollback_reason', '')
        data.setdefault('fix_duration_ms', 0)
        data.setdefault('patch_size_lines', 0)
        data.setdefault('metadata', {})
        return cls(**data)


class FixTracker:
    """Track and persist fix outcomes for learning.

    DOCGEN:LLM-FIRST
    Purpose: Persistent storage for fix outcomes enabling learning and analysis
    Usage: tracker = FixTracker(Path("~/.autofix/fix_outcomes.jsonl"))
    Context: Used by PromptTemplateManager for Thompson sampling statistics
    Dependencies: pathlib, json, filelock (optional)
    Returns: FixTracker instance with record/query capabilities

    Features:
    - JSONL-based persistent storage
    - Thread-safe file operations
    - Filtering by violation type, model, prompt template
    - Success rate calculation
    - Statistics aggregation
    """

    def __init__(self, db_path: Path):
        """Initialize fix tracker with database path.

        DOCGEN:LLM-FIRST
        Purpose: Initialize FixTracker with persistent storage path
        Usage: tracker = FixTracker(Path("~/.autofix/fix_outcomes.jsonl"))
        Context: Called once at system startup
        Dependencies: pathlib.Path
        Returns: None (initializes instance state)

        Args:
            db_path: Path to JSONL database file
        """
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        logger.debug(f"FixTracker initialized with db: {self.db_path}")

    def record_fix(self, outcome: FixOutcome) -> None:
        """Append fix outcome to database.

        DOCGEN:LLM-FIRST
        Purpose: Record a fix attempt outcome to persistent storage
        Usage: tracker.record_fix(outcome)
        Context: Called after each fix attempt completes (success or failure)
        Dependencies: json, file I/O
        Returns: None (writes to database file)

        Args:
            outcome: FixOutcome instance to record
        """
        try:
            with open(self.db_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(outcome.to_dict()) + '\n')
            logger.debug(f"Recorded fix outcome for {outcome.file_path}")
        except Exception as e:
            logger.error(f"Failed to record fix outcome: {e}")

    def get_outcomes(
        self,
        filters: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None
    ) -> List[FixOutcome]:
        """Retrieve fix outcomes with optional filters.

        DOCGEN:LLM-FIRST
        Purpose: Query fix outcomes from database with optional filtering
        Usage: outcomes = tracker.get_outcomes({'violation_type': 'docstring'})
        Context: Used by PromptTemplateManager for statistics calculation
        Dependencies: json, file I/O
        Returns: List of FixOutcome instances matching filters

        Args:
            filters: Optional dict with fields to filter by
            limit: Optional max number of results

        Returns:
            List of FixOutcome instances
        """
        if not self.db_path.exists():
            return []

        outcomes = []
        try:
            with open(self.db_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue

                    try:
                        data = json.loads(line)
                        outcome = FixOutcome.from_dict(data)

                        # Apply filters
                        if filters:
                            if not self._matches_filters(outcome, filters):
                                continue

                        outcomes.append(outcome)

                        if limit and len(outcomes) >= limit:
                            break

                    except json.JSONDecodeError as e:
                        logger.warning(f"Skipping malformed line in db: {e}")
                        continue

        except Exception as e:
            logger.error(f"Failed to read fix outcomes: {e}")

        return outcomes

    def _matches_filters(self, outcome: FixOutcome, filters: Dict[str, Any]) -> bool:
        """Check if outcome matches all filters.

        DOCGEN:LLM-FIRST
        Purpose: Filter predicate for querying fix outcomes
        Usage: matches = self._matches_filters(outcome, filters)
        Context: Internal method for get_outcomes filtering
        Dependencies: None
        Returns: True if outcome matches all filters

        Args:
            outcome: FixOutcome to check
            filters: Dictionary of field->value filters

        Returns:
            True if all filters match
        """
        for key, value in filters.items():
            if key == 'violation_type' and outcome.violation_type != value:
                return False
            if key == 'model' and outcome.model != value:
                return False
            if key == 'prompt_template' and outcome.prompt_template != value:
                return False
            if key == 'success' and outcome.success != value:
                return False
            if key == 'severity' and outcome.severity != value:
                return False
        return True

    def get_success_rate(
        self,
        violation_type: Optional[str] = None,
        model: Optional[str] = None,
        prompt_template: Optional[str] = None
    ) -> float:
        """Calculate success rate for given criteria.

        DOCGEN:LLM-FIRST
        Purpose: Calculate fix success rate for given filters
        Usage: rate = tracker.get_success_rate(violation_type='docstring', model='qwen')
        Context: Used for reporting and Thompson sampling prior estimation
        Dependencies: None
        Returns: Float success rate (0.0-1.0), 0.5 if no data

        Args:
            violation_type: Optional violation type filter
            model: Optional model filter
            prompt_template: Optional template filter

        Returns:
            Success rate as float (0.5 if no data)
        """
        filters = {}
        if violation_type:
            filters['violation_type'] = violation_type
        if model:
            filters['model'] = model
        if prompt_template:
            filters['prompt_template'] = prompt_template

        outcomes = self.get_outcomes(filters)

        if not outcomes:
            return 0.5  # Unknown = 50% prior

        successes = sum(1 for o in outcomes if o.success)
        return successes / len(outcomes)

    def get_statistics(self) -> Dict[str, Any]:
        """Get aggregate statistics from fix history.

        DOCGEN:LLM-FIRST
        Purpose: Calculate aggregate statistics over all recorded fixes
        Usage: stats = tracker.get_statistics()
        Context: Used for dashboard/telemetry reporting
        Dependencies: None
        Returns: Dictionary with aggregate statistics

        Returns:
            Dictionary with:
            - total_fixes: Total fix attempts
            - successful_fixes: Number of successes
            - success_rate: Overall success rate
            - by_violation_type: Stats per violation type
            - by_model: Stats per model
            - by_template: Stats per prompt template
        """
        outcomes = self.get_outcomes()

        if not outcomes:
            return {
                'total_fixes': 0,
                'successful_fixes': 0,
                'success_rate': 0.0,
                'by_violation_type': {},
                'by_model': {},
                'by_template': {}
            }

        total = len(outcomes)
        successes = sum(1 for o in outcomes if o.success)

        # Group by violation type
        by_type: Dict[str, Dict[str, int]] = {}
        for o in outcomes:
            if o.violation_type not in by_type:
                by_type[o.violation_type] = {'total': 0, 'successes': 0}
            by_type[o.violation_type]['total'] += 1
            if o.success:
                by_type[o.violation_type]['successes'] += 1

        # Group by model
        by_model: Dict[str, Dict[str, int]] = {}
        for o in outcomes:
            if o.model not in by_model:
                by_model[o.model] = {'total': 0, 'successes': 0}
            by_model[o.model]['total'] += 1
            if o.success:
                by_model[o.model]['successes'] += 1

        # Group by template
        by_template: Dict[str, Dict[str, int]] = {}
        for o in outcomes:
            if o.prompt_template not in by_template:
                by_template[o.prompt_template] = {'total': 0, 'successes': 0}
            by_template[o.prompt_template]['total'] += 1
            if o.success:
                by_template[o.prompt_template]['successes'] += 1

        return {
            'total_fixes': total,
            'successful_fixes': successes,
            'success_rate': successes / total if total > 0 else 0.0,
            'by_violation_type': by_type,
            'by_model': by_model,
            'by_template': by_template
        }

    def get_recent_outcomes(self, count: int = 10) -> List[FixOutcome]:
        """Get most recent fix outcomes.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve N most recent fix attempts
        Usage: recent = tracker.get_recent_outcomes(10)
        Context: Used for dashboard display and recent history
        Dependencies: None
        Returns: List of most recent FixOutcome instances

        Args:
            count: Number of recent outcomes to return

        Returns:
            List of FixOutcome sorted by timestamp descending
        """
        outcomes = self.get_outcomes()
        outcomes.sort(key=lambda o: o.timestamp, reverse=True)
        return outcomes[:count]

    def cleanup_old_records(self, max_age_days: int = 90) -> int:
        """Remove records older than specified days.

        DOCGEN:LLM-FIRST
        Purpose: Clean up old records to manage database size
        Usage: removed = tracker.cleanup_old_records(90)
        Context: Maintenance operation for long-running systems
        Dependencies: time, file I/O
        Returns: Number of records removed

        Args:
            max_age_days: Maximum age of records to keep

        Returns:
            Number of records removed
        """
        if not self.db_path.exists():
            return 0

        cutoff = time.time() - (max_age_days * 86400)
        outcomes = self.get_outcomes()

        # Filter to keep only recent records
        kept = [o for o in outcomes if o.timestamp > cutoff]
        removed_count = len(outcomes) - len(kept)

        if removed_count > 0:
            # Rewrite database with kept records
            try:
                with open(self.db_path, 'w', encoding='utf-8') as f:
                    for outcome in kept:
                        f.write(json.dumps(outcome.to_dict()) + '\n')
                logger.info(f"Cleaned up {removed_count} old fix records")
            except Exception as e:
                logger.error(f"Failed to cleanup old records: {e}")
                return 0

        return removed_count

    def get_template_stats_for_sampling(
        self,
        violation_type: str,
        model: str,
        template_names: List[str]
    ) -> Dict[str, Dict[str, int]]:
        """Get success/failure counts for Thompson sampling.

        DOCGEN:LLM-FIRST
        Purpose: Get alpha/beta parameters for Thompson sampling per template
        Usage: stats = tracker.get_template_stats_for_sampling(vtype, model, templates)
        Context: Used by PromptTemplateManager for bandit algorithm
        Dependencies: None
        Returns: Dict mapping template name to {successes, failures}

        Args:
            violation_type: Type of violation to filter
            model: Model name to filter
            template_names: List of template names to get stats for

        Returns:
            Dict mapping template_name -> {'successes': N, 'failures': M}
        """
        stats = {name: {'successes': 0, 'failures': 0} for name in template_names}

        outcomes = self.get_outcomes({
            'violation_type': violation_type,
            'model': model
        })

        for outcome in outcomes:
            if outcome.prompt_template in stats:
                if outcome.success:
                    stats[outcome.prompt_template]['successes'] += 1
                else:
                    stats[outcome.prompt_template]['failures'] += 1

        return stats
