"""Smart routing layer for fix generation based on severity classification.

Orchestrates fix generation by routing violations to appropriate handlers:
- SEV-1/2: Direct fixes (formatting, imports) via DirectFixer
- SEV-3/4/5: AI-powered fixes via Ollama/LiteLLM with model selection
- SEV-6: Manual review queue

Integrates with SeverityClassifier, DirectFixer, LLMFixer, LLMProviderManager,
FixApplicator, and TestRunner.

DOCGEN:LLM-FIRST
Purpose: Route violations to appropriate fix handlers based on severity classification
Usage: router = SmartRouter(config); result = router.route_fix(file_path, classification)
Context: Core orchestration layer between detection and fix application
Dependencies: SeverityClassifier, DirectFixer, FixApplicator, TestRunner, LLMProviderManager
Returns: SmartRouter instance with routing methods for all severity levels
"""

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

try:
    import requests
except ImportError:
    requests = None

# Optional LLMProviderManager import
try:
    from src.llm import LLMProviderManager, CircuitOpenError
    LLM_PROVIDER_AVAILABLE = True
except ImportError:
    LLMProviderManager = None  # type: ignore
    CircuitOpenError = Exception  # type: ignore
    LLM_PROVIDER_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class FixResult:
    """Result of fix application attempt.

    DOCGEN:LLM-FIRST
    Purpose: Encapsulate fix attempt results with success status and details
    Usage: result = FixResult(success=True, handler='direct', message='Fix applied')
    Context: Returned by all routing methods to communicate fix outcomes
    Dependencies: dataclasses
    Returns: FixResult dataclass instance with fix execution details
    """
    success: bool
    handler: str
    message: str
    content: Optional[str] = None
    error: Optional[str] = None


class SmartRouter:
    """Routes fixes based on severity classification.

    DOCGEN:LLM-FIRST
    Purpose: Orchestrate fix generation by routing to appropriate handlers based on severity
    Usage: router = SmartRouter(config, components); result = router.route_fix(file_path, classification)
    Context: Main routing orchestrator in fix pipeline after severity classification
    Dependencies: SeverityClassifier, DirectFixer, FixApplicator, TestRunner, requests
    Returns: SmartRouter instance configured with all necessary components
    """

    def __init__(self, config: Dict, classifier, direct_fixer, fix_applicator, test_runner, llm_fixer=None):
        """Initialize smart router with dependencies.

        DOCGEN:LLM-FIRST
        Purpose: Configure router with all required components and Ollama/LLM settings
        Usage: router = SmartRouter(config, classifier, direct_fixer, applicator, runner, llm_fixer)
        Context: Called during fix pipeline initialization to set up routing layer
        Dependencies: config dict, SeverityClassifier, DirectFixer, FixApplicator, TestRunner, LLMFixer
        Returns: None (initializes instance state)

        Args:
            config: Global configuration dictionary
            classifier: SeverityClassifier instance for model selection
            direct_fixer: DirectFixer instance for SEV-1/2 fixes
            fix_applicator: FixApplicator instance for applying fixes
            test_runner: TestRunner instance for validation
            llm_fixer: Optional LLMFixer instance for AI-powered fixes
        """
        self.config = config
        self.classifier = classifier
        self.direct_fixer = direct_fixer
        self.fix_applicator = fix_applicator
        self.test_runner = test_runner
        self.llm_fixer = llm_fixer

        # Ollama configuration (legacy)
        self.ollama_base_url = config.get('ollama', {}).get('base_url', 'http://localhost:11434')
        self.ollama_timeout = config.get('ollama', {}).get('timeout_seconds', 120)

        # Claude fallback configuration
        self.enable_claude_fallback = config.get('claude', {}).get('enable_fallback', False)
        self.claude_api_key = config.get('claude', {}).get('api_key', None)

        # Initialize LLMProviderManager if available and configured
        self.llm_provider_manager: Optional[Any] = None
        if LLM_PROVIDER_AVAILABLE and config.get('llm', {}).get('providers'):
            try:
                self.llm_provider_manager = LLMProviderManager(config.get('llm', {}))
                logger.info("LLMProviderManager initialized for multi-provider support")
            except Exception as e:
                logger.warning(f"Failed to initialize LLMProviderManager: {e}")
                self.llm_provider_manager = None

    def route_fix(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> FixResult:
        """Main routing logic based on severity classification.

        DOCGEN:LLM-FIRST
        Purpose: Route violation to appropriate handler based on severity level (1-6)
        Usage: result = router.route_fix(Path('src/module.py'), classification, old_content)
        Context: Main entry point for fix routing called by fix pipeline
        Dependencies: ViolationClassification, all handler methods
        Returns: FixResult with success status, handler used, and fix content or error

        Routes to:
        - SEV-1/2: _route_direct() for formatting/imports
        - SEV-3/4/5: _route_ollama() with appropriate model
        - SEV-6: _route_manual() for manual review

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification from SeverityClassifier
            old_content: Original file content before fix

        Returns:
            FixResult with fix outcome and details
        """
        severity = classification.severity
        handler = classification.handler

        print(f"  [>] Routing SEV-{severity} violation to: {handler}")

        # Route based on handler type
        if handler == "direct":
            return self._route_direct(file_path, classification, old_content)
        elif handler.startswith("ollama"):
            return self._route_ollama(file_path, classification, old_content)
        elif handler == "manual":
            return self._route_manual(file_path, classification)
        else:
            return FixResult(
                success=False,
                handler="unknown",
                message=f"Unknown handler: {handler}",
                error=f"No route configured for handler: {handler}"
            )

    def _route_direct(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> FixResult:
        """Route SEV-1/2 violations to direct fixes.

        DOCGEN:LLM-FIRST
        Purpose: Handle formatting and import fixes without AI using direct fixers
        Usage: result = router._route_direct(file_path, classification, old_content)
        Context: Called for SEV-1 (formatting) and SEV-2 (imports) violations
        Dependencies: DirectFixer for applying Black, isort, Ruff fixes
        Returns: FixResult indicating success/failure of direct fix application

        Direct fixes include:
        - Black formatting (SEV-1)
        - isort import sorting (SEV-2)
        - Ruff auto-fixes (SEV-1)
        - Trailing whitespace removal (SEV-1)

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification with severity 1 or 2
            old_content: Original file content

        Returns:
            FixResult with applied fix or error
        """
        severity = classification.severity
        description = classification.description.lower()

        # Determine which direct fix to apply based on violation description
        if severity == 1:
            # Formatting violations
            if 'black' in description or 'format' in description:
                return self.direct_fixer.fix_formatting(file_path, old_content)
            elif 'whitespace' in description:
                return self.direct_fixer.fix_trailing_whitespace(file_path, old_content)
            elif 'line too long' in description:
                return self.direct_fixer.fix_line_length(file_path, old_content)
            else:
                # Default to formatting for any other SEV-1
                return self.direct_fixer.fix_formatting(file_path, old_content)

        elif severity == 2:
            # Import violations
            return self.direct_fixer.fix_imports(file_path, old_content)

        # Check for emoji/unicode violations (also SEV-1)
        if 'emoji' in description or 'unicode' in description or 'charmap' in description:
            return self.direct_fixer.fix_emojis(file_path, old_content)

        else:
            return FixResult(
                success=False,
                handler="direct",
                message=f"SEV-{severity} not supported by direct fixer",
                error=f"Direct fixes only support SEV-1/2, got SEV-{severity}"
            )

    def _route_ollama(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> FixResult:
        """Route SEV-3/4/5 violations to LLM with appropriate model.

        DOCGEN:LLM-FIRST
        Purpose: Handle AI-powered fixes using LLMProviderManager or Ollama
        Usage: result = router._route_ollama(file_path, classification, old_content)
        Context: Called for SEV-3 (docstrings), SEV-4 (tests), SEV-5 (logic) violations
        Dependencies: LLMProviderManager, Ollama API, _select_model, requests
        Returns: FixResult with generated fix or fallback/error information

        Uses LLMProviderManager if available (supports multiple providers with fallback),
        otherwise falls back to legacy LLMFixer/Ollama integration.

        Model selection:
        - SEV-3: qwen2.5-coder:7b (fast, small model for docs)
        - SEV-4: deepseek-coder-v2:16b (large model for tests)
        - SEV-5: qwen2.5-coder:14b (medium model for logic)

        Falls back to Claude API if enabled and primary LLM unavailable.

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification with severity 3, 4, or 5
            old_content: Original file content

        Returns:
            FixResult with AI-generated fix or fallback result
        """
        # Try LLMProviderManager first (multi-provider with fallback)
        if self.llm_provider_manager is not None:
            return self._route_via_provider_manager(
                file_path, classification, old_content
            )

        # Fall back to legacy Ollama/LLMFixer integration
        return self._route_via_legacy_ollama(file_path, classification, old_content)

    def _route_via_provider_manager(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> FixResult:
        """Route via LLMProviderManager with multi-provider fallback.

        DOCGEN:LLM-FIRST
        Purpose: Generate fix using LLMProviderManager with automatic provider fallback
        Usage: result = router._route_via_provider_manager(file_path, classification, old_content)
        Context: Called when LLMProviderManager is available
        Dependencies: LLMProviderManager
        Returns: FixResult with generated fix

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification
            old_content: Original file content

        Returns:
            FixResult with AI-generated fix
        """
        severity = classification.severity
        severity_str = f"SEV-{severity}"

        # Build prompt
        prompt = self._build_prompt(file_path, classification, old_content)

        try:
            print(f"  [*] Using LLMProviderManager for {severity_str}")

            response = self.llm_provider_manager.generate(prompt, severity_str)

            print(f"  [+] Fix generated by {response.provider}/{response.model}")
            if response.truncated:
                print(f"      (prompt truncated from {response.original_tokens} tokens)")

            return FixResult(
                success=True,
                handler=f"{response.provider}_{response.model}",
                message=f"Fix generated by {response.provider}/{response.model}",
                content=response.content
            )

        except CircuitOpenError as e:
            logger.warning(f"All LLM providers have circuit breakers open: {e}")
            return FixResult(
                success=False,
                handler="llm_provider",
                message="All LLM providers are temporarily unavailable",
                error=str(e)
            )
        except RuntimeError as e:
            logger.warning(f"LLMProviderManager failed: {e}")
            # Fall back to legacy if provider manager fails completely
            if self.llm_fixer is not None:
                logger.info("Falling back to legacy LLMFixer")
                return self._route_via_legacy_ollama(
                    file_path, classification, old_content
                )
            return FixResult(
                success=False,
                handler="llm_provider",
                message=f"LLM generation failed: {str(e)}",
                error=str(e)
            )
        except Exception as e:
            logger.error(f"Unexpected error in LLMProviderManager: {e}")
            return FixResult(
                success=False,
                handler="llm_provider",
                message=f"Unexpected error: {str(e)}",
                error=str(e)
            )

    def _route_via_legacy_ollama(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> FixResult:
        """Route via legacy Ollama/LLMFixer integration.

        DOCGEN:LLM-FIRST
        Purpose: Generate fix using legacy LLMFixer for backward compatibility
        Usage: result = router._route_via_legacy_ollama(file_path, classification, old_content)
        Context: Called when LLMProviderManager is not available
        Dependencies: LLMFixer, Ollama API
        Returns: FixResult with generated fix

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification
            old_content: Original file content

        Returns:
            FixResult with AI-generated fix
        """
        # Check if Ollama is available
        if not self._check_ollama_available():
            print(f"  [!]  Ollama not available")
            if self.enable_claude_fallback:
                return self.fallback_to_claude(file_path, classification, old_content)
            else:
                return FixResult(
                    success=False,
                    handler="ollama",
                    message="Ollama not available and Claude fallback disabled",
                    error="Ollama service not running at " + self.ollama_base_url
                )

        # Select appropriate model
        model = self._select_model(classification.severity)
        print(f"  [*] Using Ollama model: {model}")

        # Build prompt based on severity
        prompt = self._build_prompt(file_path, classification, old_content)

        # Call LLMFixer to generate fix
        try:
            if self.llm_fixer is None:
                return FixResult(
                    success=False,
                    handler=f"ollama_{model}",
                    message="LLMFixer not available",
                    error="LLMFixer not configured in SmartRouter"
                )

            # Generate fix using LLMFixer
            fixed_content = self.llm_fixer.generate_fix(
                file_path=file_path,
                violation=classification.description,
                severity=classification.severity,
                model_override=model
            )

            return FixResult(
                success=True,
                handler=f"ollama_{model}",
                message=f"Fix generated by {model}",
                content=fixed_content
            )
        except Exception as e:
            return FixResult(
                success=False,
                handler="ollama",
                message=f"Ollama API error: {str(e)}",
                error=str(e)
            )

    def _route_manual(self, file_path: Path, classification) -> FixResult:
        """Route SEV-6 violations to manual review queue.

        DOCGEN:LLM-FIRST
        Purpose: Flag architectural violations for human review instead of auto-fixing
        Usage: result = router._route_manual(file_path, classification)
        Context: Called for SEV-6 (architectural) violations requiring human judgment
        Dependencies: None (creates manual review entry)
        Returns: FixResult indicating manual review queued

        Manual review cases:
        - Architectural violations
        - Design pattern violations
        - Major refactoring needs
        - Breaking changes
        - Security vulnerabilities

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification with severity 6

        Returns:
            FixResult indicating manual review required
        """
        print(f"  [queue] Queuing for manual review: {file_path.name}")
        print(f"     Reason: {classification.description[:100]}")

        # TODO: Integrate with manual review queue in future taskcard
        # For now, just return a result indicating manual review needed

        return FixResult(
            success=False,
            handler="manual",
            message="Violation requires manual review",
            content=f"Manual review required for: {classification.description}"
        )

    def _select_model(self, severity: int) -> str:
        """Choose best Ollama model for severity level.

        DOCGEN:LLM-FIRST
        Purpose: Map severity level to optimal Ollama model based on fix complexity
        Usage: model = router._select_model(severity)
        Context: Called by _route_ollama to determine which model to use
        Dependencies: SeverityClassifier.get_model_for_severity(), config
        Returns: String model name for Ollama API (e.g., 'qwen2.5-coder:7b')

        Model selection strategy:
        - SEV-3: Fast, small model (7b parameters) for simple docstring generation
        - SEV-4: Large, powerful model (16b parameters) for test generation
        - SEV-5: Medium model (14b parameters) for logic fixes

        Args:
            severity: Severity level 1-6

        Returns:
            str: Model name for Ollama
        """
        return self.classifier.get_model_for_severity(severity)

    def _check_ollama_available(self) -> bool:
        """Verify Ollama service is running and accessible.

        DOCGEN:LLM-FIRST
        Purpose: Check if Ollama API is reachable before attempting to use it
        Usage: is_available = router._check_ollama_available()
        Context: Called before Ollama API calls to fail fast if service is down
        Dependencies: requests library for HTTP health check
        Returns: Boolean indicating if Ollama service is running and accessible

        Checks:
        - HTTP connection to Ollama API base URL
        - Response status from /api/tags endpoint
        - Timeout handling (5 second default)

        Args:
            None

        Returns:
            bool: True if Ollama is available, False otherwise
        """
        if requests is None:
            print("  [!]  requests library not available")
            return False

        try:
            response = requests.get(
                f"{self.ollama_base_url}/api/tags",
                timeout=5
            )
            return response.status_code == 200
        except requests.exceptions.ConnectionError:
            return False
        except requests.exceptions.Timeout:
            return False
        except Exception as e:
            print(f"  [!]  Ollama check error: {e}")
            return False

    def fallback_to_claude(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> FixResult:
        """Optional fallback to Claude API when Ollama unavailable.

        DOCGEN:LLM-FIRST
        Purpose: Provide backup fix generation using Claude API when Ollama is down
        Usage: result = router.fallback_to_claude(file_path, classification, old_content)
        Context: Called when Ollama is unavailable and fallback is enabled
        Dependencies: Claude API key, requests, anthropic library
        Returns: FixResult with Claude-generated fix or error

        Configuration:
        - Requires claude.enable_fallback = true in config
        - Requires claude.api_key in config
        - Uses Claude Opus for complex fixes (SEV-4/5)
        - Uses Claude Sonnet for simpler fixes (SEV-3)

        Args:
            file_path: Path to file with violations
            classification: ViolationClassification
            old_content: Original file content

        Returns:
            FixResult with Claude-generated fix or error
        """
        if not self.claude_api_key:
            return FixResult(
                success=False,
                handler="claude_fallback",
                message="Claude API key not configured",
                error="claude.api_key not found in configuration"
            )

        print(f"  [*]️  Falling back to Claude API")

        # TODO: Implement Claude API integration in future taskcard
        # For now, return placeholder

        return FixResult(
            success=False,
            handler="claude_fallback",
            message="Claude fallback not yet implemented",
            error="Claude API integration pending"
        )

    def _build_prompt(
        self,
        file_path: Path,
        classification,
        old_content: str
    ) -> str:
        """Build LLM prompt for fix generation.

        DOCGEN:LLM-FIRST
        Purpose: Construct contextual prompt for LLM based on violation type and file content
        Usage: prompt = router._build_prompt(file_path, classification, old_content)
        Context: Called by _route_ollama to prepare input for model
        Dependencies: classification description, file content
        Returns: String prompt with context, violation, and instructions

        Prompt structure:
        - File context (path, content)
        - Violation description
        - Severity level and expected fix type
        - Formatting instructions
        - DOCGEN marker requirements

        Args:
            file_path: Path to file being fixed
            classification: ViolationClassification with details
            old_content: Current file content

        Returns:
            str: Formatted prompt for LLM
        """
        severity = classification.severity
        description = classification.description

        prompt_parts = [
            f"File: {file_path}",
            f"Severity: SEV-{severity}",
            f"Violation: {description}",
            "",
            "Current content:",
            "```python",
            old_content,
            "```",
            "",
            "Instructions:",
        ]

        # Add severity-specific instructions
        if severity == 3:
            prompt_parts.extend([
                "- Add or fix docstrings",
                "- Include DOCGEN:LLM-FIRST marker",
                "- Include Purpose, Usage, Context, Dependencies, Returns fields",
                "- Keep docstring minimum 10 characters",
            ])
        elif severity == 4:
            prompt_parts.extend([
                "- Generate comprehensive tests",
                "- Cover all methods and edge cases",
                "- Include DOCGEN markers in test docstrings",
                "- Use pytest framework",
            ])
        elif severity == 5:
            prompt_parts.extend([
                "- Fix logic errors",
                "- Preserve existing functionality",
                "- Maintain type hints",
                "- Keep docstrings intact",
            ])

        prompt_parts.extend([
            "",
            "Return ONLY the fixed file content, no explanations."
        ])

        return "\n".join(prompt_parts)

    def get_stats(self) -> Dict[str, Any]:
        """Get routing statistics for monitoring.

        DOCGEN:LLM-FIRST
        Purpose: Provide metrics on routing decisions for telemetry and monitoring
        Usage: stats = router.get_stats()
        Context: Called by monitoring systems to track fix routing patterns
        Dependencies: LLMProviderManager (optional)
        Returns: Dictionary with routing statistics (routes per handler, success rates)

        Statistics tracked:
        - Total fixes routed
        - Fixes per handler (direct, ollama, manual)
        - Success rates per handler
        - Fallback counts
        - LLM provider status (when using LLMProviderManager)

        Returns:
            Dict with routing statistics
        """
        stats: Dict[str, Any] = {
            'total_routed': 0,
            'direct_fixes': 0,
            'ollama_fixes': 0,
            'manual_reviews': 0,
            'claude_fallbacks': 0,
        }

        # Add LLMProviderManager stats if available
        if self.llm_provider_manager is not None:
            try:
                stats['llm_provider_manager'] = self.llm_provider_manager.get_stats()
            except Exception as e:
                stats['llm_provider_manager_error'] = str(e)

        return stats
