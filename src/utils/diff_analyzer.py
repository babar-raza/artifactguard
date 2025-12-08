"""
Diff analysis utilities for the Auto-Fix System.

Provides utilities for analyzing code diffs, patch sizes, and changes
for safety validation and impact assessment.
"""

import difflib
import logging
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any

logger = logging.getLogger(__name__)


class DiffAnalyzer:
    """
    Analyzer for code diffs and patches.

    Provides utilities to analyze patch size, impact, and safety metrics
    for validating automated code fixes.

    DOCGEN:
    Purpose: Analyze code diffs to calculate impact metrics and validate patch safety
    Usage: Instantiate to analyze diffs between original and modified code
    Context: Core safety component that validates patches before application
    Dependencies: difflib, pathlib, logging
    Returns: DiffAnalyzer instance for analyzing diffs
    """

    def __init__(self, original_content: str, modified_content: str):
        """
        Initialize diff analyzer with original and modified content.

        DOCGEN:
        Purpose: Initialize analyzer with before/after content for comparison
        Usage: Create instance with original and modified file contents as strings
        Context: Prepares content for diff analysis operations
        Dependencies: None
        Returns: None (initializes instance state)
        """
        self.original_content = original_content
        self.modified_content = modified_content
        self.original_lines = original_content.splitlines(keepends=True)
        self.modified_lines = modified_content.splitlines(keepends=True)

    def get_unified_diff(self, context_lines: int = 3) -> str:
        """
        Get unified diff format output.

        DOCGEN:
        Purpose: Generate unified diff string showing changes with context
        Usage: Call to get human-readable diff for logging or display
        Context: Standard diff format used by git and patch tools
        Dependencies: difflib.unified_diff
        Returns: String containing unified diff output
        """
        diff_lines = difflib.unified_diff(
            self.original_lines,
            self.modified_lines,
            fromfile='original',
            tofile='modified',
            lineterm='',
            n=context_lines
        )
        return '\n'.join(diff_lines)

    def calculate_patch_size_percent(self) -> float:
        """
        Calculate patch size as percentage of original file.

        DOCGEN:
        Purpose: Compute percentage of file modified for safety threshold checks
        Usage: Call to determine if patch exceeds max_patch_size_percent config
        Context: Critical safety metric - large patches are rejected as too risky
        Dependencies: None
        Returns: Float percentage (0-100) of lines modified relative to original
        """
        if not self.original_lines:
            return 100.0 if self.modified_lines else 0.0

        changes = self._count_changes()
        total_changes = changes['additions'] + changes['deletions']
        return (total_changes / len(self.original_lines)) * 100

    def _count_changes(self) -> Dict[str, int]:
        """
        Count additions, deletions, and modifications.

        DOCGEN:
        Purpose: Count number of added, deleted, and modified lines in diff
        Usage: Internal method called by other analysis functions
        Context: Provides detailed change statistics for impact assessment
        Dependencies: difflib.SequenceMatcher
        Returns: Dictionary with counts of additions, deletions, modifications
        """
        matcher = difflib.SequenceMatcher(None, self.original_lines, self.modified_lines)
        additions = 0
        deletions = 0
        modifications = 0

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'insert':
                additions += (j2 - j1)
            elif tag == 'delete':
                deletions += (i2 - i1)
            elif tag == 'replace':
                modifications += max(i2 - i1, j2 - j1)

        return {
            'additions': additions,
            'deletions': deletions,
            'modifications': modifications
        }

    def get_change_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive summary of changes.

        DOCGEN:
        Purpose: Provide detailed statistics about the patch for reporting and validation
        Usage: Call to get complete change metrics for telemetry or UI display
        Context: Aggregates all analysis metrics into single summary object
        Dependencies: _count_changes, calculate_patch_size_percent
        Returns: Dictionary with change counts, percentages, and line counts
        """
        changes = self._count_changes()
        return {
            'additions': changes['additions'],
            'deletions': changes['deletions'],
            'modifications': changes['modifications'],
            'total_changes': changes['additions'] + changes['deletions'] + changes['modifications'],
            'original_lines': len(self.original_lines),
            'modified_lines': len(self.modified_lines),
            'patch_size_percent': self.calculate_patch_size_percent(),
            'lines_changed': changes['additions'] + changes['deletions'],
        }

    def get_affected_line_ranges(self) -> List[Tuple[int, int]]:
        """
        Get line ranges affected by the patch.

        DOCGEN:
        Purpose: Identify specific line ranges modified for targeted test selection
        Usage: Call to determine which code sections were changed
        Context: Enables intelligent test selection based on modified regions
        Dependencies: difflib.SequenceMatcher
        Returns: List of (start_line, end_line) tuples for modified regions
        """
        matcher = difflib.SequenceMatcher(None, self.original_lines, self.modified_lines)
        affected_ranges = []

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != 'equal':
                # Use 1-based line numbers for human readability
                affected_ranges.append((i1 + 1, i2))

        return affected_ranges

    def is_safe_patch(self, max_percent: float) -> bool:
        """
        Check if patch is within safe size limits.

        DOCGEN:
        Purpose: Validate that patch size doesn't exceed configured safety threshold
        Usage: Call with max_patch_size_percent config to enforce safety limits
        Context: Primary safety check - rejects overly large automated changes
        Dependencies: calculate_patch_size_percent
        Returns: True if patch is safe (below threshold), False if too large
        """
        patch_size = self.calculate_patch_size_percent()
        is_safe = patch_size <= max_percent

        if not is_safe:
            logger.warning(
                f"Patch exceeds safety limit: {patch_size:.1f}% > {max_percent}%"
            )

        return is_safe

    def has_significant_changes(self, min_lines: int = 1) -> bool:
        """
        Check if patch has significant changes worth applying.

        DOCGEN:
        Purpose: Determine if patch contains meaningful changes vs whitespace-only
        Usage: Call to avoid applying empty or trivial patches
        Context: Prevents unnecessary git commits for insignificant changes
        Dependencies: _count_changes
        Returns: True if changes exceed minimum threshold, False otherwise
        """
        changes = self._count_changes()
        total_changes = changes['additions'] + changes['deletions'] + changes['modifications']
        return total_changes >= min_lines


def analyze_diff(original: str, modified: str) -> DiffAnalyzer:
    """
    Create diff analyzer for comparing two code versions.

    DOCGEN:
    Purpose: Factory function to create DiffAnalyzer instance
    Usage: Call with original and modified content strings to get analyzer
    Context: Convenience function for quick diff analysis
    Dependencies: DiffAnalyzer class
    Returns: DiffAnalyzer instance initialized with provided content
    """
    return DiffAnalyzer(original, modified)


def analyze_file_diff(original_path: Path, modified_path: Path) -> DiffAnalyzer:
    """
    Create diff analyzer for comparing two files.

    DOCGEN:
    Purpose: Factory function to create DiffAnalyzer from file paths
    Usage: Call with paths to original and modified files for analysis
    Context: Convenience function for file-based diff analysis
    Dependencies: DiffAnalyzer class, pathlib
    Returns: DiffAnalyzer instance with file contents loaded
    """
    with open(original_path, 'r', encoding='utf-8') as f:
        original_content = f.read()

    with open(modified_path, 'r', encoding='utf-8') as f:
        modified_content = f.read()

    return DiffAnalyzer(original_content, modified_content)


def quick_diff_summary(original: str, modified: str) -> Dict[str, Any]:
    """
    Get quick diff summary without creating analyzer instance.

    DOCGEN:
    Purpose: One-shot function to get diff summary without object lifecycle
    Usage: Call when only summary is needed, not full analyzer functionality
    Context: Performance optimization for simple cases
    Dependencies: DiffAnalyzer class
    Returns: Dictionary with change summary metrics
    """
    analyzer = DiffAnalyzer(original, modified)
    return analyzer.get_change_summary()
