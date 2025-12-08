"""Tests for prompt template manager with Thompson sampling.

DOCGEN:LLM-FIRST
Purpose: Test PromptTemplateManager functionality including Thompson sampling
Usage: pytest tests/test_prompt_templates.py -v
Context: Ensures prompt selection and learning work correctly
Dependencies: pytest, tempfile, unittest.mock
Returns: Test results for prompt template scenarios
"""

import tempfile
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.fix_tracker import FixOutcome, FixTracker
from src.prompt_templates import PromptTemplateManager


class TestPromptTemplateManagerInit:
    """Tests for PromptTemplateManager initialization."""

    def test_default_initialization(self):
        """Initialize with defaults (no fix tracker)."""
        manager = PromptTemplateManager()
        assert len(manager.templates) > 0
        assert 'direct' in manager.templates
        assert 'contextual' in manager.templates

    def test_initialization_with_fix_tracker(self, tmp_path):
        """Initialize with fix tracker."""
        tracker = FixTracker(tmp_path / "outcomes.jsonl")
        manager = PromptTemplateManager(fix_tracker=tracker)
        assert manager.fix_tracker is tracker

    def test_initialization_with_custom_templates(self):
        """Initialize with custom templates."""
        custom = {
            'my_template': "Custom template: {code}"
        }
        manager = PromptTemplateManager(custom_templates=custom)
        assert 'my_template' in manager.templates
        assert 'direct' in manager.templates  # Default templates still present

    def test_initialization_with_exploration_weight(self):
        """Initialize with custom exploration weight."""
        manager = PromptTemplateManager(exploration_weight=2.0)
        assert manager.exploration_weight == 2.0


class TestPromptTemplateManagerTemplates:
    """Tests for template management."""

    @pytest.fixture
    def manager(self):
        """Create manager without fix tracker."""
        return PromptTemplateManager()

    def test_get_template(self, manager):
        """Get template by name."""
        template = manager.get_template('direct')
        assert template is not None
        assert '{violation_type}' in template

    def test_get_template_not_found(self, manager):
        """Get nonexistent template returns empty string."""
        template = manager.get_template('nonexistent')
        assert template == ""

    def test_add_template(self, manager):
        """Add new template."""
        manager.add_template('new_template', "New: {code}")
        assert 'new_template' in manager.templates
        assert manager.alpha.get('new_template') == 1.0

    def test_remove_template(self, manager):
        """Remove existing template."""
        manager.add_template('temp', "Temp: {code}")
        result = manager.remove_template('temp')
        assert result is True
        assert 'temp' not in manager.templates

    def test_remove_nonexistent_template(self, manager):
        """Remove nonexistent template returns False."""
        result = manager.remove_template('nonexistent')
        assert result is False

    def test_format_template(self, manager):
        """Format template with variables."""
        manager.add_template('simple', "Fix {violation_type} in {code}")
        result = manager.format_template('simple', violation_type='docstring', code='print()')
        assert result == "Fix docstring in print()"

    def test_format_template_missing_keys(self, manager):
        """Format template handles missing keys gracefully."""
        manager.add_template('simple', "Fix {violation_type} in {code}")
        result = manager.format_template('simple', violation_type='docstring')
        # Should not raise, uses partial formatting
        assert 'docstring' in result


class TestThompsonSampling:
    """Tests for Thompson sampling selection."""

    @pytest.fixture
    def temp_db(self, tmp_path):
        """Create temporary database."""
        return tmp_path / "outcomes.jsonl"

    @pytest.fixture
    def tracker(self, temp_db):
        """Create tracker with temporary database."""
        return FixTracker(temp_db)

    @pytest.fixture
    def manager(self, tracker):
        """Create manager with fix tracker."""
        return PromptTemplateManager(fix_tracker=tracker)

    def test_select_template_with_no_history(self, manager):
        """Select template with no history uses random selection."""
        # With uniform priors, any template could be selected
        selected = manager.select_template('docstring', 'qwen')
        assert selected in manager.templates

    def test_select_template_exploration_disabled(self, manager, tracker):
        """Select template with exploration disabled uses greedy."""
        # Add some history favoring 'direct'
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

        selected = manager.select_template('docstring', 'qwen', use_exploration=False)
        assert selected == 'direct'

    def test_select_and_get(self, manager):
        """Select and get template in one call."""
        name, template = manager.select_and_get('docstring', 'qwen')
        assert name in manager.templates
        assert template == manager.get_template(name)

    def test_thompson_sampling_favors_success(self, tracker, temp_db):
        """Thompson sampling should eventually favor successful templates."""
        # Create manager
        manager = PromptTemplateManager(fix_tracker=tracker)

        # Add lots of successes for 'direct' template
        for i in range(20):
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

        # Add lots of failures for 'contextual' template
        for i in range(20):
            outcome = FixOutcome(
                timestamp=time.time() + 100 + i,
                file_path=f"/test/fail{i}.py",
                violation_type="docstring",
                severity=3,
                model="qwen",
                prompt_template="contextual",
                confidence_score=0.50,
                success=False
            )
            tracker.record_fix(outcome)

        # Run multiple selections and count
        selections = {'direct': 0, 'contextual': 0}
        for _ in range(100):
            selected = manager.select_template('docstring', 'qwen')
            if selected in selections:
                selections[selected] += 1

        # 'direct' should be selected significantly more often
        assert selections['direct'] > selections['contextual']


class TestTemplateStatistics:
    """Tests for template statistics."""

    @pytest.fixture
    def manager(self):
        """Create manager without fix tracker."""
        return PromptTemplateManager()

    def test_get_template_stats(self, manager):
        """Get statistics for all templates."""
        stats = manager.get_template_stats()
        assert 'direct' in stats
        assert 'alpha' in stats['direct']
        assert 'beta' in stats['direct']
        assert 'mean' in stats['direct']

    def test_get_template_stats_initial_values(self, manager):
        """Initial stats should have uniform prior."""
        stats = manager.get_template_stats()
        for name, stat in stats.items():
            assert stat['alpha'] == 1.0
            assert stat['beta'] == 1.0
            assert stat['mean'] == 0.5

    def test_get_selection_history(self, manager):
        """Get selection history."""
        # Make some selections
        for _ in range(5):
            manager.select_template('docstring', 'qwen')

        history = manager.get_selection_history(10)
        assert len(history) == 5

    def test_reset_statistics(self, manager):
        """Reset Thompson sampling statistics."""
        # Modify alpha/beta
        manager.alpha['direct'] = 10.0
        manager.beta['direct'] = 5.0

        manager.reset_statistics()

        assert manager.alpha['direct'] == 1.0
        assert manager.beta['direct'] == 1.0


class TestRecommendedTemplate:
    """Tests for template recommendation."""

    @pytest.fixture
    def tracker(self, tmp_path):
        """Create tracker with temporary database."""
        return FixTracker(tmp_path / "outcomes.jsonl")

    def test_get_recommended_template_no_tracker(self):
        """Recommended template without tracker returns None."""
        manager = PromptTemplateManager()
        result = manager.get_recommended_template('docstring', 'qwen')
        assert result is None

    def test_get_recommended_template_no_history(self, tracker):
        """Recommended template with no history returns None."""
        manager = PromptTemplateManager(fix_tracker=tracker)
        result = manager.get_recommended_template('docstring', 'qwen')
        assert result is None

    def test_get_recommended_template_insufficient_history(self, tracker):
        """Recommended template requires minimum history."""
        manager = PromptTemplateManager(fix_tracker=tracker)

        # Add only 2 outcomes (less than minimum of 3)
        for i in range(2):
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

        result = manager.get_recommended_template('docstring', 'qwen')
        assert result is None

    def test_get_recommended_template_with_history(self, tracker):
        """Recommended template with sufficient history."""
        manager = PromptTemplateManager(fix_tracker=tracker)

        # Add 5 successful outcomes for 'direct'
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

        result = manager.get_recommended_template('docstring', 'qwen')
        assert result == 'direct'


class TestDefaultTemplates:
    """Tests for default template content."""

    @pytest.fixture
    def manager(self):
        """Create manager without fix tracker."""
        return PromptTemplateManager()

    def test_direct_template_structure(self, manager):
        """Direct template has required placeholders."""
        template = manager.get_template('direct')
        assert '{violation_type}' in template
        assert '{code}' in template
        assert '{violation_description}' in template

    def test_contextual_template_structure(self, manager):
        """Contextual template has context placeholders."""
        template = manager.get_template('contextual')
        assert '{imports}' in template
        assert '{classes}' in template
        assert '{functions}' in template

    def test_chain_of_thought_template_structure(self, manager):
        """Chain of thought template has reasoning structure."""
        template = manager.get_template('chain_of_thought')
        assert 'Think through' in template or 'step-by-step' in template.lower()

    def test_all_templates_have_code_placeholder(self, manager):
        """All templates should have a code placeholder."""
        for name, template in manager.templates.items():
            assert '{code}' in template or '{file_content}' in template, \
                f"Template '{name}' missing code placeholder"
