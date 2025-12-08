# TASKCARD-014: Fix Success Learning & Prompt Evolution

## Status: COMPLETED

## Priority: HIGH

## Estimated Effort: 3 hours

---

## Overview

Implement a learning system that tracks fix success/failure outcomes and uses Thompson sampling (multi-armed bandit) to adaptively select the best prompt templates for each violation type and model combination.

## Problem Statement

The system didn't learn from successful/failed fixes. Prompts remained static regardless of their effectiveness for different types of violations. This led to:
- Suboptimal prompt selection for certain violation types
- No improvement over time based on real-world results
- Inability to A/B test different prompt strategies

## Solution

Implemented a learning system with two core components:

1. **FixTracker** - Persistent storage for fix outcomes
2. **PromptTemplateManager** - Adaptive prompt selection via Thompson sampling

## Implementation Details

### 1. Fix Tracker (`src/fix_tracker.py`)

Data class and tracker for recording fix outcomes:

```python
@dataclass
class FixOutcome:
    timestamp: float
    file_path: str
    violation_type: str
    severity: int
    model: str
    prompt_template: str
    confidence_score: float
    success: bool
    rollback_reason: str = ""
    fix_duration_ms: int = 0
    patch_size_lines: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

class FixTracker:
    def record_fix(self, outcome: FixOutcome) -> None
    def get_outcomes(self, filters: Dict = None, limit: int = None) -> List[FixOutcome]
    def get_success_rate(self, violation_type: str, model: str, ...) -> float
    def get_statistics(self) -> Dict[str, Any]
    def get_template_stats_for_sampling(self, ...) -> Dict[str, Dict[str, int]]
```

Features:
- JSONL-based persistent storage
- Filtering by violation type, model, template
- Success rate calculation
- Statistics aggregation
- Old record cleanup

### 2. Prompt Template Manager (`src/prompt_templates.py`)

Manages multiple prompt templates with Thompson sampling selection:

```python
class PromptTemplateManager:
    DEFAULT_TEMPLATES = {
        'direct': "...",
        'contextual': "...",
        'chain_of_thought': "...",
        'minimal': "...",
        'detailed': "..."
    }

    def select_template(self, violation_type: str, model: str, ...) -> str
    def select_and_get(self, ...) -> Tuple[str, str]
    def get_template_stats(self) -> Dict[str, Dict[str, Any]]
    def get_recommended_template(self, ...) -> Optional[str]
```

Thompson Sampling Algorithm:
1. Load success/failure counts from FixTracker
2. Update beta distribution parameters (alpha = successes + 1, beta = failures + 1)
3. Sample from each template's beta distribution
4. Select template with highest sample
5. Record selection for transparency

### 3. LLMFixer Integration (`src/llm_fixer.py`)

Updated to use the learning system:

```python
class LLMFixer:
    def __init__(self, config):
        # ... existing ...
        self.fix_tracker = FixTracker(tracker_path)
        self.prompt_manager = PromptTemplateManager(
            fix_tracker=self.fix_tracker,
            exploration_weight=config.get('learning', {}).get('exploration_weight', 1.0)
        )

    def generate_fix(self, file_path, violation, severity, ...):
        # Select template via Thompson sampling
        template_name, template = self.prompt_manager.select_and_get(
            violation_type=self._classify_violation_type(violation),
            model=model,
            use_exploration=True
        )
        # ... use template for fix generation ...

    def record_outcome(self, file_path, violation, model, confidence, success, ...):
        # Record outcome for learning
        outcome = FixOutcome(...)
        self.fix_tracker.record_fix(outcome)

    def get_learning_statistics(self) -> Dict[str, Any]:
        # Get aggregate learning stats for dashboard
```

## Configuration

New config options under `learning` section:

```yaml
learning:
  tracker_db: ~/.autofix/fix_outcomes.jsonl
  exploration_weight: 1.0  # Higher = more exploration
```

## Files Created/Modified

### Created:
- `src/fix_tracker.py` - Fix outcome tracking and persistence (335 lines)
- `src/prompt_templates.py` - Prompt template manager with Thompson sampling (350 lines)
- `tests/test_fix_tracker.py` - 22 comprehensive tests
- `tests/test_prompt_templates.py` - 27 comprehensive tests

### Modified:
- `src/llm_fixer.py` - Integrated learning components (+250 lines)

## Testing

```bash
# Run all learning tests
pytest tests/test_fix_tracker.py tests/test_prompt_templates.py -v

# Results: 49 tests passed
```

Test Coverage:
- FixOutcome creation and serialization
- FixTracker persistence and queries
- Success rate calculations
- Thompson sampling selection
- Template management
- Statistics and history tracking
- Edge cases (empty db, missing fields, etc.)

## Acceptance Criteria

- [x] Fix tracker records outcomes to persistent storage
- [x] Success rate calculation by violation type, model, template
- [x] Thompson sampling selects templates adaptively
- [x] Multiple prompt template variants (direct, contextual, chain_of_thought, minimal, detailed)
- [x] Integration with LLMFixer
- [x] Statistics API for dashboard/reporting
- [x] Unit tests (49 tests)
- [x] DOCGEN markers on all new code

## Usage Examples

### Recording Fix Outcome

```python
from src.llm_fixer import LLMFixer

fixer = LLMFixer(config)
fixed_code = fixer.generate_fix(file_path, violation, severity)

# After validation
fixer.record_outcome(
    file_path=file_path,
    violation=violation,
    model="qwen2.5-coder:7b",
    confidence=0.95,
    success=True
)
```

### Getting Learning Statistics

```python
stats = fixer.get_learning_statistics()
# Returns:
# {
#   'fix_tracker': {'total_fixes': 100, 'success_rate': 0.85, ...},
#   'template_manager': {'direct': {'alpha': 45, 'beta': 10, 'mean': 0.82}, ...},
#   'recent_selections': [...]
# }
```

### Custom Templates

```python
from src.prompt_templates import PromptTemplateManager

manager = PromptTemplateManager(
    custom_templates={'my_template': 'Custom prompt: {code}'}
)
```

## Notes

- Thompson sampling provides a principled balance between exploration (trying new templates) and exploitation (using known good templates)
- The system starts with uniform priors (alpha=1, beta=1) and learns from real outcomes
- Exploration weight can be tuned: higher values increase exploration
- Statistics are segmented by violation_type + model combination for fine-grained learning
