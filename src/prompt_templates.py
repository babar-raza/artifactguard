"""Prompt template management with Thompson sampling selection.

DOCGEN:LLM-FIRST
Purpose: Manage multiple prompt templates and select optimal template via multi-armed bandit
Usage: manager = PromptTemplateManager(fix_tracker); template = manager.select_template(vtype, model)
Context: Learning component that adapts prompt selection based on fix success history
Dependencies: random, fix_tracker, typing
Returns: PromptTemplateManager instance for adaptive prompt selection
"""

import logging
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.fix_tracker import FixTracker

logger = logging.getLogger(__name__)


class PromptTemplateManager:
    """Manages multiple prompt templates and selects best via multi-armed bandit.

    DOCGEN:LLM-FIRST
    Purpose: Adaptive prompt selection using Thompson sampling for learning
    Usage: manager = PromptTemplateManager(fix_tracker); name, prompt = manager.select_and_get(...)
    Context: Central component for prompt optimization based on fix outcomes
    Dependencies: random.betavariate, FixTracker
    Returns: PromptTemplateManager instance with adaptive selection capabilities

    Features:
    - Multiple prompt template variants
    - Thompson sampling for exploration/exploitation balance
    - Per-violation-type learning
    - Statistics tracking for transparency
    """

    # Default templates for different fix strategies
    DEFAULT_TEMPLATES = {
        'direct': """Fix the following {violation_type} violation in this Python file.

File: {file_path}
Violation: {violation_description}

Code:
```python
{code}
```

Return ONLY the fixed code, no explanations.""",

        'contextual': """You are a code quality expert. Fix this {violation_type} violation.

Context:
- File: {file_path}
- Related imports: {imports}
- Classes: {classes}
- Functions: {functions}

Violation: {violation_description}

Code:
```python
{code}
```

Return the complete fixed code without any explanations or markdown.""",

        'chain_of_thought': """Fix this {violation_type} violation using step-by-step reasoning.

File: {file_path}
Violation: {violation_description}

Code:
```python
{code}
```

Think through:
1. What is the violation?
2. What needs to change?
3. Will this affect other code?

Then provide ONLY the fixed code, no explanations.""",

        'minimal': """Fix: {violation_description}

```python
{code}
```

Output fixed code only:""",

        'detailed': """You are fixing a Python code quality issue.

File: {file_path}
Violation Type: {violation_type}
Violation Details: {violation_description}
Severity: {severity}

Current Code:
```python
{code}
```

Context Information:
{context}

Requirements:
1. Fix ONLY the specified violation
2. Preserve all existing functionality
3. Maintain code style consistency
4. Do not add new features or refactor unrelated code

Return the complete fixed code without markdown blocks or explanations."""
    }

    def __init__(
        self,
        fix_tracker: Optional[FixTracker] = None,
        custom_templates: Optional[Dict[str, str]] = None,
        exploration_weight: float = 1.0
    ):
        """Initialize prompt template manager.

        DOCGEN:LLM-FIRST
        Purpose: Initialize manager with fix tracker and templates
        Usage: manager = PromptTemplateManager(tracker, custom_templates={'my_template': '...'})
        Context: Called at system startup to prepare prompt selection
        Dependencies: FixTracker, pathlib.Path
        Returns: None (initializes instance state)

        Args:
            fix_tracker: FixTracker instance for outcome history
            custom_templates: Optional additional templates to merge
            exploration_weight: Weight for exploration vs exploitation (default 1.0)
        """
        self.fix_tracker = fix_tracker
        self.exploration_weight = exploration_weight

        # Merge default templates with custom templates
        self.templates = dict(self.DEFAULT_TEMPLATES)
        if custom_templates:
            self.templates.update(custom_templates)

        # Load templates from files if they exist
        self._load_template_files()

        # Thompson sampling state (beta distribution parameters)
        # Starting with uniform prior (alpha=1, beta=1)
        self.alpha: Dict[str, float] = {name: 1.0 for name in self.templates.keys()}
        self.beta: Dict[str, float] = {name: 1.0 for name in self.templates.keys()}

        # Selection history for debugging
        self._selection_history: List[Dict[str, Any]] = []

        logger.info(f"PromptTemplateManager initialized with {len(self.templates)} templates")

    def _load_template_files(self) -> None:
        """Load additional templates from prompts directory.

        DOCGEN:LLM-FIRST
        Purpose: Load prompt templates from src/prompts/ directory
        Usage: Called during initialization
        Context: Allows file-based template customization
        Dependencies: pathlib.Path
        Returns: None (updates self.templates)
        """
        prompts_dir = Path(__file__).parent / 'prompts'
        if not prompts_dir.exists():
            return

        template_files = {
            'formatting_file': 'formatting_fix.txt',
            'test_gen_file': 'test_generation.txt',
            'logic_file': 'logic_fix.txt'
        }

        for template_name, filename in template_files.items():
            template_path = prompts_dir / filename
            try:
                if template_path.exists():
                    content = template_path.read_text(encoding='utf-8')
                    self.templates[template_name] = content
                    logger.debug(f"Loaded template from file: {template_name}")
            except Exception as e:
                logger.warning(f"Failed to load template {filename}: {e}")

    def select_template(
        self,
        violation_type: str,
        model: str,
        use_exploration: bool = True
    ) -> str:
        """Select best template via Thompson sampling.

        DOCGEN:LLM-FIRST
        Purpose: Select optimal prompt template using multi-armed bandit algorithm
        Usage: template_name = manager.select_template('docstring', 'qwen2.5-coder:7b')
        Context: Called before each fix generation to select prompt strategy
        Dependencies: random.betavariate, FixTracker
        Returns: String name of selected template

        Thompson Sampling Algorithm:
        1. Load success/failure stats from fix tracker
        2. Update beta distribution parameters (alpha=successes+1, beta=failures+1)
        3. Sample from each template's beta distribution
        4. Select template with highest sample (exploration/exploitation)

        Args:
            violation_type: Type of violation being fixed
            model: Model name being used
            use_exploration: Whether to use Thompson sampling (False=greedy)

        Returns:
            Name of selected template
        """
        template_names = list(self.templates.keys())

        if not use_exploration:
            # Greedy selection: use historical best
            return self._select_greedy(violation_type, model, template_names)

        # Update alpha/beta from historical data
        if self.fix_tracker:
            stats = self.fix_tracker.get_template_stats_for_sampling(
                violation_type=violation_type,
                model=model,
                template_names=template_names
            )

            for name in template_names:
                self.alpha[name] = 1.0 + stats[name]['successes'] * self.exploration_weight
                self.beta[name] = 1.0 + stats[name]['failures'] * self.exploration_weight

        # Sample from beta distributions (Thompson sampling)
        samples = {}
        for name in template_names:
            try:
                samples[name] = random.betavariate(self.alpha[name], self.beta[name])
            except ValueError:
                # Handle edge case with invalid parameters
                samples[name] = 0.5

        # Select highest sample
        best_template = max(samples, key=lambda k: samples[k])

        # Record selection for debugging
        self._selection_history.append({
            'violation_type': violation_type,
            'model': model,
            'selected': best_template,
            'samples': samples.copy(),
            'alpha': self.alpha.copy(),
            'beta': self.beta.copy()
        })

        logger.debug(
            f"Thompson sampling selected '{best_template}' for {violation_type}/{model} "
            f"(sample={samples[best_template]:.3f})"
        )

        return best_template

    def _select_greedy(
        self,
        violation_type: str,
        model: str,
        template_names: List[str]
    ) -> str:
        """Select template with highest historical success rate.

        DOCGEN:LLM-FIRST
        Purpose: Greedy template selection based on historical success rate
        Usage: template = self._select_greedy(vtype, model, names)
        Context: Alternative to Thompson sampling when exploration not needed
        Dependencies: FixTracker
        Returns: Template name with highest success rate

        Args:
            violation_type: Type of violation
            model: Model name
            template_names: List of template names to choose from

        Returns:
            Template name with highest success rate
        """
        if not self.fix_tracker:
            return template_names[0]

        best_rate = -1.0
        best_template = template_names[0]

        for name in template_names:
            rate = self.fix_tracker.get_success_rate(
                violation_type=violation_type,
                model=model,
                prompt_template=name
            )
            if rate > best_rate:
                best_rate = rate
                best_template = name

        return best_template

    def get_template(self, template_name: str) -> str:
        """Get template content by name.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve template content string by name
        Usage: template = manager.get_template('direct')
        Context: Called after selection to get actual template text
        Dependencies: None
        Returns: Template string or empty string if not found

        Args:
            template_name: Name of template to retrieve

        Returns:
            Template string
        """
        return self.templates.get(template_name, '')

    def select_and_get(
        self,
        violation_type: str,
        model: str,
        use_exploration: bool = True
    ) -> Tuple[str, str]:
        """Select best template and return both name and content.

        DOCGEN:LLM-FIRST
        Purpose: Convenience method to select and retrieve template in one call
        Usage: name, template = manager.select_and_get('docstring', 'qwen')
        Context: Main entry point for prompt selection in fix pipeline
        Dependencies: select_template, get_template
        Returns: Tuple of (template_name, template_content)

        Args:
            violation_type: Type of violation being fixed
            model: Model name
            use_exploration: Whether to use Thompson sampling

        Returns:
            Tuple of (template_name, template_content)
        """
        name = self.select_template(violation_type, model, use_exploration)
        return name, self.get_template(name)

    def format_template(
        self,
        template_name: str,
        **kwargs: Any
    ) -> str:
        """Format template with provided values.

        DOCGEN:LLM-FIRST
        Purpose: Format template string with variable substitution
        Usage: prompt = manager.format_template('direct', code='...', violation='...')
        Context: Final step to produce ready-to-use prompt
        Dependencies: str.format
        Returns: Formatted prompt string

        Args:
            template_name: Name of template to format
            **kwargs: Variables to substitute in template

        Returns:
            Formatted template string
        """
        template = self.get_template(template_name)
        if not template:
            logger.warning(f"Template '{template_name}' not found")
            return ""

        try:
            # Use safe formatting that ignores missing keys
            return template.format(**kwargs)
        except KeyError as e:
            logger.warning(f"Missing template variable: {e}")
            # Fall back to partial formatting
            for key, value in kwargs.items():
                template = template.replace('{' + key + '}', str(value))
            return template

    def add_template(self, name: str, template: str) -> None:
        """Add a new template.

        DOCGEN:LLM-FIRST
        Purpose: Register a new prompt template at runtime
        Usage: manager.add_template('custom', 'Fix this: {code}')
        Context: Allows dynamic template addition for A/B testing
        Dependencies: None
        Returns: None (updates templates dict)

        Args:
            name: Template name
            template: Template content string
        """
        self.templates[name] = template
        self.alpha[name] = 1.0
        self.beta[name] = 1.0
        logger.info(f"Added template: {name}")

    def remove_template(self, name: str) -> bool:
        """Remove a template.

        DOCGEN:LLM-FIRST
        Purpose: Remove a prompt template from rotation
        Usage: manager.remove_template('deprecated_template')
        Context: Template management for removing poor performers
        Dependencies: None
        Returns: True if removed, False if not found

        Args:
            name: Template name to remove

        Returns:
            True if template was removed
        """
        if name in self.templates:
            del self.templates[name]
            self.alpha.pop(name, None)
            self.beta.pop(name, None)
            logger.info(f"Removed template: {name}")
            return True
        return False

    def get_template_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all templates.

        DOCGEN:LLM-FIRST
        Purpose: Get Thompson sampling statistics for all templates
        Usage: stats = manager.get_template_stats()
        Context: Diagnostic method for dashboard/logging
        Dependencies: None
        Returns: Dictionary of template statistics

        Returns:
            Dictionary mapping template_name -> {alpha, beta, mean, samples}
        """
        stats = {}
        for name in self.templates.keys():
            alpha = self.alpha.get(name, 1.0)
            beta = self.beta.get(name, 1.0)
            mean = alpha / (alpha + beta)
            variance = (alpha * beta) / ((alpha + beta) ** 2 * (alpha + beta + 1))

            stats[name] = {
                'alpha': alpha,
                'beta': beta,
                'mean': mean,
                'variance': variance,
                'successes': int(alpha - 1),
                'failures': int(beta - 1),
                'total_uses': int(alpha + beta - 2)
            }

        return stats

    def get_selection_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent template selection history.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve history of template selections for debugging
        Usage: history = manager.get_selection_history(50)
        Context: Diagnostic method for analysis
        Dependencies: None
        Returns: List of selection event dictionaries

        Args:
            limit: Maximum number of events to return

        Returns:
            List of selection history events
        """
        return self._selection_history[-limit:]

    def reset_statistics(self) -> None:
        """Reset Thompson sampling statistics.

        DOCGEN:LLM-FIRST
        Purpose: Reset all alpha/beta parameters to uniform prior
        Usage: manager.reset_statistics()
        Context: Used when wanting to start fresh or after major changes
        Dependencies: None
        Returns: None (resets internal state)
        """
        for name in self.templates.keys():
            self.alpha[name] = 1.0
            self.beta[name] = 1.0
        self._selection_history.clear()
        logger.info("Reset Thompson sampling statistics")

    def get_recommended_template(
        self,
        violation_type: str,
        model: str
    ) -> Optional[str]:
        """Get the recommended template based on historical performance.

        DOCGEN:LLM-FIRST
        Purpose: Get the template with best historical performance (no exploration)
        Usage: best = manager.get_recommended_template('docstring', 'qwen')
        Context: Used for reporting/dashboard to show current best
        Dependencies: FixTracker
        Returns: Template name with best success rate or None

        Args:
            violation_type: Type of violation
            model: Model name

        Returns:
            Template name with best success rate
        """
        if not self.fix_tracker:
            return None

        best_rate = -1.0
        best_template = None

        for name in self.templates.keys():
            rate = self.fix_tracker.get_success_rate(
                violation_type=violation_type,
                model=model,
                prompt_template=name
            )
            # Only consider templates with some history
            outcomes = self.fix_tracker.get_outcomes({
                'violation_type': violation_type,
                'model': model,
                'prompt_template': name
            })
            if len(outcomes) >= 3 and rate > best_rate:
                best_rate = rate
                best_template = name

        return best_template
