"""Safety validation layer for generated fixes.

Prevents destructive or dangerous patches from being applied.

DOCGEN:LLM-FIRST
Purpose: Multi-layer safety validation for AI-generated code fixes
Usage: guard = PatchGuard(config); result = guard.validate_patch(path, old, new)
Context: Core security component preventing destructive changes and secret leaks
Dependencies: ast, pathlib, secrets_detector, sandbox
Returns: ValidationResult indicating pass/fail with detailed reasons
"""

import ast
import logging
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass

from src.secrets_detector import SecretsDetector
from src.sandbox import SandboxExecutor

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of patch validation.

    DOCGEN:LLM-FIRST
    Purpose: Store validation results with severity and details for patch safety checks
    Usage: Returned by PatchGuard validation methods to indicate pass/fail status
    Context: Used throughout patch guard validation pipeline to communicate check results
    Dependencies: None (dataclass)
    Returns: N/A (dataclass)
    """
    valid: bool
    reason: str
    severity: str  # "safe", "warning", "danger"
    details: Dict[str, Any]


class PatchGuard:
    """Validates fixes before application.

    DOCGEN:LLM-FIRST
    Purpose: Multi-layer validation to prevent destructive fixes from being applied
    Usage: Instantiate with config, call validate_patch() on proposed changes
    Context: Core safety layer in autonomous code quality auto-fix system
    Dependencies: ast, pathlib.Path
    Returns: ValidationResult objects indicating safety status
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize patch guard with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Configure patch guard safety thresholds and self-documentation requirements
        Usage: PatchGuard(global_config) where config contains safety and self_documentation sections
        Context: Called during fix pipeline initialization
        Dependencies: config dict with safety and self_documentation sections
        Returns: None

        Args:
            config: Global config with safety thresholds and self-documentation rules
        """
        # Basic safety settings
        safety_config = config.get('safety', {})
        self.max_patch_size_percent = safety_config.get('max_patch_size_percent', 30)

        # v3.7: Self-documentation configuration
        self_doc_config = config.get('self_documentation', {})
        self.require_docstrings = self_doc_config.get('require_docstrings', True)
        self.min_docstring_length = self_doc_config.get('min_docstring_length', 10)
        self.require_docgen_markers = self_doc_config.get('require_docgen_markers', True)
        self.docgen_required_fields = self_doc_config.get('docgen_required_fields', [
            'Purpose:', 'Usage:', 'Context:', 'Dependencies:', 'Returns:'
        ])
        self.enforce_test_updates = self_doc_config.get('enforce_test_updates', True)
        self.test_update_mode = self_doc_config.get('test_update_mode', 'warning')
        self.allow_exceptions = set(self_doc_config.get('allow_exceptions', [
            '__init__', '__str__', '__repr__'
        ]))

        # v3.8: Security components
        self.secrets_detector = SecretsDetector(config)
        self.sandbox = SandboxExecutor(config)

    def validate_patch(
        self,
        file_path: Path,
        old_content: str,
        new_content: str
    ) -> ValidationResult:
        """Validate a proposed fix through multiple safety checks.

        DOCGEN:LLM-FIRST
        Purpose: Main entry point for patch validation, runs all safety checks in sequence
        Usage: result = patch_guard.validate_patch(file_path, old_content, new_content)
        Context: Called before applying any AI-generated fix to ensure safety
        Dependencies: All internal _check_* methods
        Returns: ValidationResult indicating overall pass/fail status

        Runs multiple safety checks:
        1. Patch size check
        2. Syntax validation
        3. Import resolution check
        4. Logic deletion check
        5. Docstring requirement (v3.7)
        6. DOCGEN marker requirement (v3.7)
        7. Test update enforcement (v3.7)
        8. Secrets detection (v3.8)
        9. Sandbox validation (v3.8)

        Args:
            file_path: File being fixed
            old_content: Current file content
            new_content: Proposed new content

        Returns:
            ValidationResult: Pass/fail with reason
        """
        # Check 1: Patch size
        result = self._check_patch_size(old_content, new_content)
        if not result.valid:
            return result

        # Check 2: Syntax (for Python files)
        if file_path.suffix == '.py':
            result = self._check_python_syntax(new_content)
            if not result.valid:
                return result

            result = self._check_imports(old_content, new_content)
            if not result.valid:
                return result

            result = self._check_logic_deletion(old_content, new_content)
            if not result.valid:
                return result

            # v3.7: Self-documentation requirements
            result = self._check_docstring_requirement(old_content, new_content)
            if not result.valid:
                return result

            result = self._check_docgen_marker_requirement(old_content, new_content)
            if not result.valid:
                return result

            result = self._check_test_update_requirement(file_path, old_content, new_content)
            if not result.valid:
                return result

            # v3.8: Security checks
            result = self._check_secrets(old_content, new_content)
            if not result.valid:
                return result

            result = self._check_sandbox(new_content)
            if not result.valid:
                return result

        return ValidationResult(
            valid=True,
            reason="All safety checks passed",
            severity="safe",
            details={}
        )

    def _check_patch_size(self, old: str, new: str) -> ValidationResult:
        """Check if patch exceeds size threshold.

        DOCGEN:LLM-FIRST
        Purpose: Prevent excessively large patches that may indicate destructive changes
        Usage: Called internally by validate_patch() to verify patch size is acceptable
        Context: First safety check in validation pipeline
        Dependencies: None
        Returns: ValidationResult with valid=False if patch exceeds max_patch_size_percent

        Args:
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if patch size is acceptable
        """
        old_lines = old.count('\n')
        new_lines = new.count('\n')

        if old_lines == 0:
            change_percent = 100.0
        else:
            change_percent = abs(new_lines - old_lines) / old_lines * 100

        if change_percent > self.max_patch_size_percent:
            return ValidationResult(
                valid=False,
                reason=f"Patch too large: {change_percent:.1f}% > {self.max_patch_size_percent}%",
                severity="danger",
                details={
                    'old_lines': old_lines,
                    'new_lines': new_lines,
                    'change_percent': change_percent
                }
            )

        return ValidationResult(
            valid=True,
            reason="Patch size acceptable",
            severity="safe",
            details={'change_percent': change_percent}
        )

    def _check_python_syntax(self, code: str) -> ValidationResult:
        """Validate Python syntax using AST parsing.

        DOCGEN:LLM-FIRST
        Purpose: Ensure proposed changes contain valid Python syntax
        Usage: Called internally by validate_patch() for .py files
        Context: Prevents applying fixes with syntax errors
        Dependencies: ast.parse()
        Returns: ValidationResult with valid=False if syntax errors detected

        Args:
            code: Python code to validate

        Returns:
            ValidationResult indicating if syntax is valid
        """
        try:
            ast.parse(code)
            return ValidationResult(
                valid=True,
                reason="Python syntax valid",
                severity="safe",
                details={}
            )
        except SyntaxError as e:
            return ValidationResult(
                valid=False,
                reason=f"Syntax error: {e}",
                severity="danger",
                details={'error': str(e)}
            )

    def _check_imports(self, old: str, new: str) -> ValidationResult:
        """Check if critical imports were removed.

        DOCGEN:LLM-FIRST
        Purpose: Detect import removal that may break dependencies
        Usage: Called internally by validate_patch() to verify imports intact
        Context: Prevents fixes from accidentally removing required imports
        Dependencies: ast.parse(), _extract_imports()
        Returns: ValidationResult with valid=False if imports removed (warning severity)

        Args:
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if imports are intact
        """
        try:
            old_tree = ast.parse(old)
            new_tree = ast.parse(new)

            # Extract import names
            old_imports = self._extract_imports(old_tree)
            new_imports = self._extract_imports(new_tree)

            # Check if critical imports were removed
            removed = old_imports - new_imports
            if removed:
                return ValidationResult(
                    valid=False,
                    reason=f"Imports removed: {', '.join(removed)}",
                    severity="warning",  # Warning, not blocking
                    details={'removed_imports': list(removed)}
                )

            return ValidationResult(
                valid=True,
                reason="Imports intact",
                severity="safe",
                details={}
            )

        except Exception as e:
            # If we can't parse, let syntax check handle it
            return ValidationResult(valid=True, reason="", severity="safe", details={})

    def _extract_imports(self, tree: ast.AST) -> set:
        """Extract all import names from AST.

        DOCGEN:LLM-FIRST
        Purpose: Parse AST to extract all import module names
        Usage: Called by _check_imports() to get import sets for comparison
        Context: Helper method for import validation
        Dependencies: ast.walk()
        Returns: Set of import module names

        Args:
            tree: AST tree to extract imports from

        Returns:
            Set of import module names
        """
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module)
        return imports

    def _check_logic_deletion(self, old: str, new: str) -> ValidationResult:
        """Check if significant logic was deleted.

        DOCGEN:LLM-FIRST
        Purpose: Detect large-scale deletion of functions/classes that may indicate destructive changes
        Usage: Called internally by validate_patch() to verify logic preservation
        Context: Prevents fixes from accidentally deleting significant portions of code
        Dependencies: ast.parse()
        Returns: ValidationResult with valid=False if >30% of functions/classes deleted

        Uses heuristic: flags if >30% of functions or classes are removed.

        Args:
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if significant logic deletion detected
        """
        try:
            old_tree = ast.parse(old)
            new_tree = ast.parse(new)

            # Count function definitions
            old_funcs = len([n for n in ast.walk(old_tree) if isinstance(n, ast.FunctionDef)])
            new_funcs = len([n for n in ast.walk(new_tree) if isinstance(n, ast.FunctionDef)])

            if new_funcs < old_funcs * 0.7:  # Lost > 30% of functions
                return ValidationResult(
                    valid=False,
                    reason=f"Significant function deletion: {old_funcs} → {new_funcs}",
                    severity="danger",
                    details={'old_funcs': old_funcs, 'new_funcs': new_funcs}
                )

            # Count class definitions
            old_classes = len([n for n in ast.walk(old_tree) if isinstance(n, ast.ClassDef)])
            new_classes = len([n for n in ast.walk(new_tree) if isinstance(n, ast.ClassDef)])

            if new_classes < old_classes * 0.7:
                return ValidationResult(
                    valid=False,
                    reason=f"Significant class deletion: {old_classes} → {new_classes}",
                    severity="danger",
                    details={'old_classes': old_classes, 'new_classes': new_classes}
                )

            return ValidationResult(
                valid=True,
                reason="No significant logic deletion",
                severity="safe",
                details={}
            )

        except:
            return ValidationResult(valid=True, reason="", severity="safe", details={})

    # v3.7: Self-Documentation Enforcement

    def _check_docstring_requirement(self, old: str, new: str) -> ValidationResult:
        """Check if AI-generated or modified functions have docstrings.

        DOCGEN:LLM-FIRST
        Purpose: Enforce docstring requirement on all new/modified functions and classes
        Usage: Called internally by validate_patch() for self-documentation enforcement
        Context: v3.7 requirement - system must document its own changes
        Dependencies: ast.parse(), _extract_signatures()
        Returns: ValidationResult with valid=False if new functions lack docstrings

        HARD RULE (configurable): All new or modified functions/classes must have docstrings.
        This ensures the system documents its own changes.

        Args:
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if docstring requirements met
        """
        # Skip if disabled in config
        if not self.require_docstrings:
            return ValidationResult(
                valid=True,
                reason="Docstring enforcement disabled",
                severity="safe",
                details={}
            )

        try:
            old_tree = ast.parse(old)
            new_tree = ast.parse(new)

            # Extract function/class signatures
            old_signatures = self._extract_signatures(old_tree)
            new_signatures = self._extract_signatures(new_tree)

            # Find new or modified functions/classes
            added_or_modified = new_signatures - old_signatures

            if not added_or_modified:
                # No new/modified functions, skip check
                return ValidationResult(
                    valid=True,
                    reason="No new functions added",
                    severity="safe",
                    details={}
                )

            # Check if new/modified functions have docstrings
            missing_docstrings = []
            for node in ast.walk(new_tree):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                    signature = f"{node.__class__.__name__}:{node.name}"
                    if signature in added_or_modified:
                        # Skip exceptions (like __init__, __str__, etc.)
                        if node.name in self.allow_exceptions:
                            continue

                        # Check for docstring
                        docstring = ast.get_docstring(node)
                        if not docstring or len(docstring.strip()) < self.min_docstring_length:
                            missing_docstrings.append(node.name)

            if missing_docstrings:
                return ValidationResult(
                    valid=False,
                    reason=f"Missing docstrings on AI-generated code: {', '.join(missing_docstrings)}",
                    severity="danger",
                    details={
                        'missing_docstrings': missing_docstrings,
                        'rule': f'All AI-generated functions/classes must have docstrings (min {self.min_docstring_length} chars)'
                    }
                )

            return ValidationResult(
                valid=True,
                reason="All new/modified functions have docstrings",
                severity="safe",
                details={'checked_functions': list(added_or_modified)}
            )

        except Exception as e:
            # If parsing fails, let syntax check handle it
            return ValidationResult(valid=True, reason="", severity="safe", details={})

    def _check_docgen_marker_requirement(self, old: str, new: str) -> ValidationResult:
        """Check if AI-generated functions have DOCGEN markers.

        DOCGEN:LLM-FIRST
        Purpose: Enforce DOCGEN marker requirement on all new/modified functions
        Usage: Called internally by validate_patch() for self-documentation enforcement
        Context: v3.7 requirement - ensures LLM-first documentation with required fields
        Dependencies: ast.parse(), _extract_signatures()
        Returns: ValidationResult with valid=False if new functions lack DOCGEN markers

        HARD RULE (configurable): All AI-generated functions must have DOCGEN markers
        specifying Purpose, Usage, Context, Dependencies, Returns.

        Args:
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if DOCGEN marker requirements met
        """
        # Skip if disabled in config
        if not self.require_docgen_markers:
            return ValidationResult(
                valid=True,
                reason="DOCGEN marker enforcement disabled",
                severity="safe",
                details={}
            )

        try:
            old_tree = ast.parse(old)
            new_tree = ast.parse(new)

            # Find new or modified functions
            old_signatures = self._extract_signatures(old_tree)
            new_signatures = self._extract_signatures(new_tree)
            added_or_modified = new_signatures - old_signatures

            if not added_or_modified:
                return ValidationResult(
                    valid=True,
                    reason="No new functions added",
                    severity="safe",
                    details={}
                )

            # Check for DOCGEN markers in new/modified functions
            missing_markers = []
            for node in ast.walk(new_tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    signature = f"{node.__class__.__name__}:{node.name}"
                    if signature in added_or_modified:
                        # Skip exceptions
                        if node.name in self.allow_exceptions:
                            continue

                        docstring = ast.get_docstring(node)
                        if docstring:
                            # Check for DOCGEN marker
                            if 'DOCGEN:' not in docstring:
                                missing_markers.append(node.name)
                            else:
                                # Validate marker has required fields (from config)
                                missing_fields = [f for f in self.docgen_required_fields if f not in docstring]
                                if missing_fields:
                                    missing_markers.append(f"{node.name} (incomplete: {', '.join(missing_fields)})")

            if missing_markers:
                return ValidationResult(
                    valid=False,
                    reason=f"Missing DOCGEN markers: {', '.join(missing_markers)}",
                    severity="danger",
                    details={
                        'missing_markers': missing_markers,
                        'rule': f'All AI-generated functions must have DOCGEN:LLM-FIRST markers with {", ".join(self.docgen_required_fields)}'
                    }
                )

            return ValidationResult(
                valid=True,
                reason="All new functions have DOCGEN markers",
                severity="safe",
                details={'checked_functions': list(added_or_modified)}
            )

        except Exception as e:
            return ValidationResult(valid=True, reason="", severity="safe", details={})

    def _check_test_update_requirement(self, file_path: Path, old: str, new: str) -> ValidationResult:
        """Check if function signature changes require test updates.

        DOCGEN:LLM-FIRST
        Purpose: Flag function signature changes that may require test updates
        Usage: Called internally by validate_patch() to enforce test update awareness
        Context: v3.7 requirement - ensures tests stay synchronized with code changes
        Dependencies: ast.parse(), _extract_function_signatures(), _find_test_file()
        Returns: ValidationResult with warning/error if signature changes detected

        HARD RULE (configurable): If function signatures change (parameters added/removed),
        corresponding test file must be updated or flagged for manual review.

        Args:
            file_path: Path to source file being modified
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if test update requirements met
        """
        # Skip if disabled in config
        if not self.enforce_test_updates:
            return ValidationResult(
                valid=True,
                reason="Test update enforcement disabled",
                severity="safe",
                details={}
            )

        try:
            old_tree = ast.parse(old)
            new_tree = ast.parse(new)

            # Extract function signatures with parameters
            old_sigs = self._extract_function_signatures(old_tree)
            new_sigs = self._extract_function_signatures(new_tree)

            # Find functions with changed signatures
            changed_signatures = []
            for func_name in old_sigs.keys() & new_sigs.keys():
                if old_sigs[func_name] != new_sigs[func_name]:
                    changed_signatures.append(func_name)

            if not changed_signatures:
                return ValidationResult(
                    valid=True,
                    reason="No function signature changes",
                    severity="safe",
                    details={}
                )

            # Check if test file exists
            test_file = self._find_test_file(file_path)
            if not test_file or not test_file.exists():
                # No test file, handle based on config mode
                severity = "danger" if self.test_update_mode == "blocking" else "warning"
                is_valid = self.test_update_mode != "blocking"

                return ValidationResult(
                    valid=is_valid,
                    reason=f"Function signatures changed but no test file found: {', '.join(changed_signatures)}",
                    severity=severity,
                    details={
                        'changed_functions': changed_signatures,
                        'rule': f'Function signature changes require test updates (mode: {self.test_update_mode})',
                        'action': 'Flag for manual test creation'
                    }
                )

            # Test file exists - check if it was modified in this patch
            # (This is a heuristic - in real implementation, we'd track the full changeset)
            return ValidationResult(
                valid=True,
                reason=f"Function signatures changed: {', '.join(changed_signatures)} - verify tests",
                severity="safe",
                details={
                    'changed_functions': changed_signatures,
                    'test_file': str(test_file),
                    'action': 'Test verification recommended'
                }
            )

        except Exception as e:
            return ValidationResult(valid=True, reason="", severity="safe", details={})

    def _extract_signatures(self, tree: ast.AST) -> set:
        """Extract function/class signatures for comparison.

        DOCGEN:LLM-FIRST
        Purpose: Extract unique signatures of all functions and classes in AST
        Usage: Called by docstring/marker checks to identify new/modified code
        Context: Helper method for self-documentation validation
        Dependencies: ast.walk()
        Returns: Set of signature strings in format "NodeType:name"

        Args:
            tree: AST tree to extract signatures from

        Returns:
            Set of signature strings (e.g., "FunctionDef:my_func")
        """
        signatures = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                signatures.add(f"{node.__class__.__name__}:{node.name}")
        return signatures

    def _extract_function_signatures(self, tree: ast.AST) -> dict:
        """Extract function signatures with parameter details.

        DOCGEN:LLM-FIRST
        Purpose: Extract function signatures including parameter names for comparison
        Usage: Called by _check_test_update_requirement() to detect signature changes
        Context: Enables detection of parameter additions/removals/reordering
        Dependencies: ast.walk()
        Returns: Dict mapping function names to parameter tuples

        Args:
            tree: AST tree to extract function signatures from

        Returns:
            Dict mapping function name to tuple of parameter names
        """
        signatures = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Get parameter names
                params = [arg.arg for arg in node.args.args]
                signatures[node.name] = tuple(params)
        return signatures

    def _find_test_file(self, source_file: Path) -> Optional[Path]:
        """Find corresponding test file for a source file.

        DOCGEN:LLM-FIRST
        Purpose: Locate test file corresponding to source file using common patterns
        Usage: Called by _check_test_update_requirement() to verify test existence
        Context: Supports common test file naming conventions
        Dependencies: pathlib.Path
        Returns: Path to test file if found, None otherwise

        Common test patterns checked:
        - test_*.py (same directory)
        - *_test.py (same directory)
        - tests/*.py (parent/tests/)
        - tests/test_*.py (parent/tests/)

        Args:
            source_file: Path to source file

        Returns:
            Path to test file if found, None otherwise
        """
        # Common test patterns: test_*.py, *_test.py, tests/*.py
        patterns = [
            source_file.parent / f"test_{source_file.name}",
            source_file.parent / f"{source_file.stem}_test.py",
            source_file.parent.parent / "tests" / source_file.name,
            source_file.parent.parent / "tests" / f"test_{source_file.name}",
        ]
        for pattern in patterns:
            if pattern.exists():
                return pattern
        return None

    # v3.8: Security Methods

    def _check_secrets(self, old: str, new: str) -> ValidationResult:
        """Check if fix introduces new secrets.

        DOCGEN:LLM-FIRST
        Purpose: Detect hardcoded secrets in AI-generated fixes
        Usage: Called internally by validate_patch() for security validation
        Context: v3.8 requirement - prevents accidental secret commits
        Dependencies: SecretsDetector.validate_diff()
        Returns: ValidationResult with valid=False if new secrets detected

        Args:
            old: Original file content
            new: Proposed new content

        Returns:
            ValidationResult indicating if secrets check passed
        """
        is_valid, reasons = self.secrets_detector.validate_diff(old, new)

        if not is_valid:
            return ValidationResult(
                valid=False,
                reason=f"New secrets detected in fix: {'; '.join(reasons[:3])}",
                severity="danger",
                details={
                    'secrets_found': reasons,
                    'rule': 'AI-generated fixes must not introduce hardcoded secrets'
                }
            )

        return ValidationResult(
            valid=True,
            reason="No new secrets detected",
            severity="safe",
            details={}
        )

    def _check_sandbox(self, code: str) -> ValidationResult:
        """Validate code in sandbox environment.

        DOCGEN:LLM-FIRST
        Purpose: Run AI-generated code through sandbox validation
        Usage: Called internally by validate_patch() for security validation
        Context: v3.8 requirement - validates code doesn't contain dangerous patterns
        Dependencies: SandboxExecutor.validate_code()
        Returns: ValidationResult with valid=False if sandbox validation fails

        Args:
            code: Python code to validate

        Returns:
            ValidationResult indicating if sandbox check passed
        """
        is_valid, error = self.sandbox.validate_code(code)

        if not is_valid:
            return ValidationResult(
                valid=False,
                reason=f"Sandbox validation failed: {error}",
                severity="danger",
                details={
                    'sandbox_error': error,
                    'sandbox_level': self.sandbox.level.value,
                    'rule': 'AI-generated code must pass sandbox security validation'
                }
            )

        return ValidationResult(
            valid=True,
            reason="Sandbox validation passed",
            severity="safe",
            details={'sandbox_level': self.sandbox.level.value}
        )

    def get_security_statistics(self) -> Dict[str, Any]:
        """Get security component statistics.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve statistics from security components
        Usage: stats = patch_guard.get_security_statistics()
        Context: Diagnostic method for dashboard reporting
        Dependencies: SecretsDetector.get_statistics(), SandboxExecutor.get_statistics()
        Returns: Dictionary with security component stats

        Returns:
            Dictionary containing secrets_detector and sandbox statistics
        """
        return {
            'secrets_detector': self.secrets_detector.get_statistics(),
            'sandbox': self.sandbox.get_statistics()
        }
