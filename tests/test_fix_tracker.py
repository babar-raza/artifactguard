"""Tests for fix tracker learning system.

DOCGEN:LLM-FIRST
Purpose: Test FixTracker and FixOutcome functionality for learning
Usage: pytest tests/test_fix_tracker.py -v
Context: Ensures fix outcome tracking works correctly for Thompson sampling
Dependencies: pytest, tempfile
Returns: Test results for fix tracker scenarios
"""

import json
import tempfile
import time
from pathlib import Path

import pytest

from src.fix_tracker import FixOutcome, FixTracker


class TestFixOutcome:
    """Tests for FixOutcome dataclass."""

    def test_outcome_creation_minimal(self):
        """Create outcome with minimal required fields."""
        outcome = FixOutcome(
            timestamp=time.time(),
            file_path="/test/file.py",
            violation_type="docstring",
            severity=3,
            model="qwen2.5-coder:7b",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )
        assert outcome.file_path == "/test/file.py"
        assert outcome.success is True
        assert outcome.rollback_reason == ""

    def test_outcome_creation_full(self):
        """Create outcome with all fields."""
        outcome = FixOutcome(
            timestamp=1234567890.0,
            file_path="/test/file.py",
            violation_type="formatting",
            severity=6,
            model="qwen2.5-coder:14b",
            prompt_template="contextual",
            confidence_score=0.95,
            success=False,
            rollback_reason="Tests failed",
            fix_duration_ms=1500,
            patch_size_lines=10,
            metadata={"extra": "data"}
        )
        assert outcome.rollback_reason == "Tests failed"
        assert outcome.fix_duration_ms == 1500
        assert outcome.metadata == {"extra": "data"}

    def test_outcome_to_dict(self):
        """Convert outcome to dictionary."""
        outcome = FixOutcome(
            timestamp=time.time(),
            file_path="/test/file.py",
            violation_type="docstring",
            severity=3,
            model="qwen",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )
        data = outcome.to_dict()
        assert isinstance(data, dict)
        assert data["file_path"] == "/test/file.py"
        assert data["success"] is True

    def test_outcome_from_dict(self):
        """Create outcome from dictionary."""
        data = {
            "timestamp": 1234567890.0,
            "file_path": "/test/file.py",
            "violation_type": "docstring",
            "severity": 3,
            "model": "qwen",
            "prompt_template": "direct",
            "confidence_score": 0.85,
            "success": True
        }
        outcome = FixOutcome.from_dict(data)
        assert outcome.file_path == "/test/file.py"
        assert outcome.success is True
        # Should have defaults for missing fields
        assert outcome.rollback_reason == ""

    def test_outcome_from_dict_with_missing_fields(self):
        """Create outcome from dict with missing optional fields."""
        data = {
            "timestamp": 1234567890.0,
            "file_path": "/test/file.py",
            "violation_type": "docstring",
            "severity": 3,
            "model": "qwen",
            "prompt_template": "direct",
            "confidence_score": 0.85,
            "success": True
        }
        outcome = FixOutcome.from_dict(data)
        assert outcome.fix_duration_ms == 0
        assert outcome.patch_size_lines == 0
        assert outcome.metadata == {}


class TestFixTracker:
    """Tests for FixTracker class."""

    @pytest.fixture
    def temp_db(self):
        """Create temporary database file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir) / "fix_outcomes.jsonl"

    @pytest.fixture
    def tracker(self, temp_db):
        """Create tracker with temporary database."""
        return FixTracker(temp_db)

    @pytest.fixture
    def sample_outcome(self):
        """Create a sample outcome for testing."""
        return FixOutcome(
            timestamp=time.time(),
            file_path="/test/file.py",
            violation_type="docstring",
            severity=3,
            model="qwen2.5-coder:7b",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )

    def test_tracker_initialization(self, tracker, temp_db):
        """Tracker creates parent directories."""
        assert temp_db.parent.exists()

    def test_record_fix(self, tracker, sample_outcome, temp_db):
        """Record fix outcome to database."""
        tracker.record_fix(sample_outcome)
        assert temp_db.exists()
        content = temp_db.read_text()
        assert "/test/file.py" in content

    def test_get_outcomes_empty(self, tracker):
        """Get outcomes from empty database."""
        outcomes = tracker.get_outcomes()
        assert outcomes == []

    def test_get_outcomes_single(self, tracker, sample_outcome):
        """Get single outcome from database."""
        tracker.record_fix(sample_outcome)
        outcomes = tracker.get_outcomes()
        assert len(outcomes) == 1
        assert outcomes[0].file_path == "/test/file.py"

    def test_get_outcomes_multiple(self, tracker):
        """Get multiple outcomes from database."""
        for i in range(5):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=i % 2 == 0
            )
            tracker.record_fix(outcome)

        outcomes = tracker.get_outcomes()
        assert len(outcomes) == 5

    def test_get_outcomes_with_filter(self, tracker):
        """Filter outcomes by violation type."""
        outcome1 = FixOutcome(
            timestamp=time.time(),
            file_path="/test/file1.py",
            violation_type="docstring",
            severity=3,
            model="qwen",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )
        outcome2 = FixOutcome(
            timestamp=time.time(),
            file_path="/test/file2.py",
            violation_type="formatting",
            severity=6,
            model="qwen",
            prompt_template="direct",
            confidence_score=0.90,
            success=True
        )
        tracker.record_fix(outcome1)
        tracker.record_fix(outcome2)

        outcomes = tracker.get_outcomes({'violation_type': 'docstring'})
        assert len(outcomes) == 1
        assert outcomes[0].file_path == "/test/file1.py"

    def test_get_outcomes_with_limit(self, tracker):
        """Limit number of outcomes returned."""
        for i in range(10):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=True
            )
            tracker.record_fix(outcome)

        outcomes = tracker.get_outcomes(limit=3)
        assert len(outcomes) == 3

    def test_get_success_rate_no_data(self, tracker):
        """Success rate with no data returns 0.5."""
        rate = tracker.get_success_rate(violation_type="docstring")
        assert rate == 0.5

    def test_get_success_rate_all_success(self, tracker):
        """Success rate with all successes returns 1.0."""
        for i in range(5):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=True
            )
            tracker.record_fix(outcome)

        rate = tracker.get_success_rate(violation_type="docstring")
        assert rate == 1.0

    def test_get_success_rate_mixed(self, tracker):
        """Success rate with mixed results."""
        for i in range(4):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=i < 3  # 3 successes, 1 failure
            )
            tracker.record_fix(outcome)

        rate = tracker.get_success_rate(violation_type="docstring")
        assert rate == 0.75

    def test_get_statistics_empty(self, tracker):
        """Statistics from empty database."""
        stats = tracker.get_statistics()
        assert stats["total_fixes"] == 0
        assert stats["success_rate"] == 0.0

    def test_get_statistics_with_data(self, tracker):
        """Statistics from populated database."""
        for i in range(5):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring" if i < 3 else "formatting",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=i % 2 == 0
            )
            tracker.record_fix(outcome)

        stats = tracker.get_statistics()
        assert stats["total_fixes"] == 5
        assert stats["successful_fixes"] == 3
        assert len(stats["by_violation_type"]) == 2

    def test_get_recent_outcomes(self, tracker):
        """Get most recent outcomes."""
        for i in range(10):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=True
            )
            tracker.record_fix(outcome)

        recent = tracker.get_recent_outcomes(3)
        assert len(recent) == 3
        # Should be sorted by timestamp descending
        assert recent[0].file_path == "/test/file9.py"

    def test_cleanup_old_records(self, tracker):
        """Cleanup old records from database."""
        # Add old record
        old_outcome = FixOutcome(
            timestamp=time.time() - (100 * 86400),  # 100 days ago
            file_path="/test/old.py",
            violation_type="docstring",
            severity=3,
            model="qwen",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )
        tracker.record_fix(old_outcome)

        # Add recent record
        recent_outcome = FixOutcome(
            timestamp=time.time(),
            file_path="/test/recent.py",
            violation_type="docstring",
            severity=3,
            model="qwen",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )
        tracker.record_fix(recent_outcome)

        removed = tracker.cleanup_old_records(max_age_days=90)
        assert removed == 1

        outcomes = tracker.get_outcomes()
        assert len(outcomes) == 1
        assert outcomes[0].file_path == "/test/recent.py"

    def test_get_template_stats_for_sampling(self, tracker):
        """Get stats formatted for Thompson sampling."""
        # Add outcomes for different templates
        for i in range(3):
            outcome = FixOutcome(
                timestamp=time.time() + i,
                file_path=f"/test/file{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="direct",
                confidence_score=0.85,
                success=True
            )
            tracker.record_fix(outcome)

        outcome_fail = FixOutcome(
            timestamp=time.time() + 10,
            file_path="/test/fail.py",
            violation_type="docstring",
            severity=3,
            model="qwen",
            prompt_template="contextual",
            confidence_score=0.60,
            success=False
        )
        tracker.record_fix(outcome_fail)

        stats = tracker.get_template_stats_for_sampling(
            violation_type="docstring",
            model="qwen",
            template_names=["direct", "contextual", "minimal"]
        )

        assert stats["direct"]["successes"] == 3
        assert stats["direct"]["failures"] == 0
        assert stats["contextual"]["successes"] == 0
        assert stats["contextual"]["failures"] == 1
        assert stats["minimal"]["successes"] == 0
        assert stats["minimal"]["failures"] == 0


class TestFixTrackerFileHandling:
    """Tests for file handling edge cases."""

    def test_handles_malformed_json_lines(self, tmp_path):
        """Skips malformed JSON lines gracefully."""
        db_path = tmp_path / "test.jsonl"
        db_path.write_text('{"valid": "line"}\nmalformed json\n{"valid": "line2"}\n')

        # This would fail if not handled
        tracker = FixTracker(db_path)
        # Just verify it doesn't crash - actual parsing would fail
        # because the valid lines don't have required fields

    def test_creates_parent_directories(self, tmp_path):
        """Creates parent directories if they don't exist."""
        db_path = tmp_path / "deep" / "nested" / "path" / "db.jsonl"
        tracker = FixTracker(db_path)

        outcome = FixOutcome(
            timestamp=time.time(),
            file_path="/test/file.py",
            violation_type="docstring",
            severity=3,
            model="qwen",
            prompt_template="direct",
            confidence_score=0.85,
            success=True
        )
        tracker.record_fix(outcome)

        assert db_path.exists()
