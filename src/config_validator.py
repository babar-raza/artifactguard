"""Configuration file validation with JSON Schema.

Validates YAML configuration files against a JSON Schema to catch
errors early at startup rather than experiencing cryptic runtime errors.

DOCGEN:LLM-FIRST
Purpose: Validate configuration files against JSON Schema with semantic checks
Usage: ConfigValidator(schema_path).validate(config_path) -> (bool, list[str])
Context: Called at startup and on config reload to ensure valid configuration
Dependencies: jsonschema, yaml, json, pathlib
Returns: ConfigValidator instance with validate() method
"""

import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

logger = logging.getLogger(__name__)

# Try to import jsonschema, provide fallback if not available
try:
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    JSONSCHEMA_AVAILABLE = False
    logger.warning("[!] jsonschema not installed - schema validation disabled")


class ValidationResult:
    """Result of configuration validation.

    DOCGEN:LLM-FIRST
    Purpose: Container for validation results with errors and warnings
    Usage: Returned by ConfigValidator.validate() to report validation status
    Context: Distinguishes between blocking errors and non-blocking warnings
    Dependencies: dataclasses
    Returns: ValidationResult with is_valid, errors, and warnings
    """

    def __init__(self):
        """Initialize empty validation result."""
        self.errors: List[str] = []
        self.warnings: List[str] = []

    @property
    def is_valid(self) -> bool:
        """Check if config is valid (no errors, warnings OK)."""
        return len(self.errors) == 0

    def add_error(self, message: str) -> None:
        """Add a blocking error."""
        self.errors.append(message)

    def add_warning(self, message: str) -> None:
        """Add a non-blocking warning."""
        self.warnings.append(message)

    def __str__(self) -> str:
        """Format result as string."""
        lines = []
        if self.errors:
            lines.append("[X] Validation Errors:")
            for err in self.errors:
                lines.append(f"    - {err}")
        if self.warnings:
            lines.append("[!] Validation Warnings:")
            for warn in self.warnings:
                lines.append(f"    - {warn}")
        if self.is_valid and not self.warnings:
            lines.append("[+] Configuration is valid")
        return "\n".join(lines)


class ConfigValidator:
    """Validates YAML configuration against JSON Schema.

    DOCGEN:LLM-FIRST
    Purpose: Comprehensive config validation with schema and semantic checks
    Usage: validator = ConfigValidator(); result = validator.validate(config_path)
    Context: Core validation component called at startup and config reload
    Dependencies: jsonschema, yaml, json, Path
    Returns: ConfigValidator instance with validate() and validate_dict() methods
    """

    DEFAULT_SCHEMA_PATH = Path(__file__).parent.parent / "schemas" / "global_config.schema.json"

    def __init__(self, schema_path: Optional[Path] = None):
        """Initialize validator with JSON Schema.

        DOCGEN:LLM-FIRST
        Purpose: Load JSON Schema for validation
        Usage: ConfigValidator() or ConfigValidator(custom_schema_path)
        Context: Schema is loaded once and reused for all validations
        Dependencies: json, Path
        Returns: None (initializes instance state)

        Args:
            schema_path: Path to JSON Schema file. Uses default if None.
        """
        self.schema_path = schema_path or self.DEFAULT_SCHEMA_PATH
        self.schema: Optional[Dict[str, Any]] = None

        if JSONSCHEMA_AVAILABLE and self.schema_path.exists():
            try:
                with open(self.schema_path, encoding='utf-8') as f:
                    self.schema = json.load(f)
                logger.debug(f"[*] Loaded schema from: {self.schema_path}")
            except Exception as e:
                logger.error(f"[-] Failed to load schema: {e}")

    def validate(self, config_path: Path) -> ValidationResult:
        """Validate a YAML configuration file.

        DOCGEN:LLM-FIRST
        Purpose: Load YAML file and validate against schema + semantic rules
        Usage: result = validator.validate(Path('~/.autofix/global.yaml'))
        Context: Primary validation entry point for file-based configs
        Dependencies: yaml, Path, ValidationResult
        Returns: ValidationResult with errors and warnings

        Args:
            config_path: Path to YAML configuration file

        Returns:
            ValidationResult with validation status
        """
        result = ValidationResult()

        # Expand user path
        config_path = Path(config_path).expanduser()

        # Check file exists
        if not config_path.exists():
            result.add_error(f"Configuration file not found: {config_path}")
            return result

        # Load YAML
        try:
            with open(config_path, encoding='utf-8') as f:
                config = yaml.safe_load(f)
        except yaml.YAMLError as e:
            result.add_error(f"Invalid YAML syntax: {e}")
            return result
        except Exception as e:
            result.add_error(f"Failed to load config: {e}")
            return result

        if config is None:
            config = {}

        # Validate against schema and semantic rules
        return self.validate_dict(config, result)

    def validate_dict(
        self,
        config: Dict[str, Any],
        result: Optional[ValidationResult] = None
    ) -> ValidationResult:
        """Validate a configuration dictionary.

        DOCGEN:LLM-FIRST
        Purpose: Validate config dict against schema and semantic rules
        Usage: result = validator.validate_dict(config_dict)
        Context: Used for validating in-memory configs or merged configs
        Dependencies: jsonschema, Dict
        Returns: ValidationResult with errors and warnings

        Args:
            config: Configuration dictionary to validate
            result: Optional existing result to append to

        Returns:
            ValidationResult with validation status
        """
        if result is None:
            result = ValidationResult()

        # Schema validation
        if JSONSCHEMA_AVAILABLE and self.schema:
            self._validate_schema(config, result)

        # Semantic validation (always run)
        self._validate_semantics(config, result)

        return result

    def _validate_schema(
        self,
        config: Dict[str, Any],
        result: ValidationResult
    ) -> None:
        """Validate config against JSON Schema.

        Args:
            config: Configuration dictionary
            result: ValidationResult to append errors to
        """
        try:
            jsonschema.validate(instance=config, schema=self.schema)
        except jsonschema.ValidationError as e:
            # Format error path
            path = ".".join(str(p) for p in e.absolute_path) if e.absolute_path else "root"
            result.add_error(f"Schema error at '{path}': {e.message}")
        except jsonschema.SchemaError as e:
            result.add_error(f"Invalid schema: {e.message}")

    def _validate_semantics(
        self,
        config: Dict[str, Any],
        result: ValidationResult
    ) -> None:
        """Additional semantic validation beyond schema.

        DOCGEN:LLM-FIRST
        Purpose: Check semantic constraints that JSON Schema can't express
        Usage: Called internally by validate_dict()
        Context: Validates cross-field constraints and business rules
        Dependencies: Dict
        Returns: None (modifies result in place)

        Args:
            config: Configuration dictionary
            result: ValidationResult to append errors/warnings to
        """
        # Confidence threshold consistency
        if 'confidence' in config:
            conf = config['confidence']
            review = conf.get('review_threshold', 0.7)
            reject = conf.get('auto_reject_threshold', 0.3)

            if reject >= review:
                result.add_error(
                    f"auto_reject_threshold ({reject}) must be less than "
                    f"review_threshold ({review})"
                )

        # Safety limits warnings
        if 'safety' in config:
            safety = config['safety']

            max_patch = safety.get('max_patch_size_percent', 30)
            if max_patch > 50:
                result.add_warning(
                    f"max_patch_size_percent ({max_patch}%) is high - "
                    "consider reducing to 50% or less for safety"
                )

            max_concurrent = safety.get('max_concurrent_fixes', 1)
            if max_concurrent > 3:
                result.add_warning(
                    f"max_concurrent_fixes ({max_concurrent}) is high - "
                    "may cause resource contention"
                )

        # Ollama model format validation
        if 'models' in config:
            for task_name, task_config in config['models'].items():
                if isinstance(task_config, dict) and 'model' in task_config:
                    model = task_config['model']
                    if not self._is_valid_model_name(model):
                        result.add_warning(
                            f"Model '{model}' for {task_name} may not be a valid "
                            "Ollama model name (expected format: name:tag)"
                        )

        # Throttling sanity checks
        if 'throttling' in config:
            throttle = config['throttling']
            debounce = throttle.get('debounce_seconds', 2.0)
            batch_wait = throttle.get('batch_wait_seconds', 3.0)

            if throttle.get('batch_mode', True) and batch_wait < debounce:
                result.add_warning(
                    f"batch_wait_seconds ({batch_wait}) is less than "
                    f"debounce_seconds ({debounce}) - batch mode may not be effective"
                )

        # Notification webhook validation
        if 'notifications' in config:
            notif = config['notifications']
            if notif.get('slack_enabled', False):
                webhook = notif.get('slack_webhook_url', '')
                if not webhook:
                    result.add_error(
                        "slack_enabled is true but slack_webhook_url is not set"
                    )
                elif not webhook.startswith('https://hooks.slack.com/'):
                    result.add_warning(
                        "slack_webhook_url doesn't look like a standard Slack webhook URL"
                    )

        # Severity routing consistency
        if 'severity_routing' in config:
            routing = config['severity_routing']
            for sev in ['SEV-1', 'SEV-2', 'SEV-3', 'SEV-4', 'SEV-5', 'SEV-6']:
                if sev in routing:
                    handler = routing[sev]
                    if handler.startswith('ollama_') and 'ollama' not in config:
                        result.add_warning(
                            f"{sev} routes to '{handler}' but ollama config is missing"
                        )

    def _is_valid_model_name(self, model: str) -> bool:
        """Check if model name follows Ollama format.

        Args:
            model: Model name to validate

        Returns:
            True if valid format
        """
        # Basic format: name or name:tag
        if not model or not isinstance(model, str):
            return False

        # Should contain only alphanumeric, dash, underscore, colon, dot
        import re
        pattern = r'^[a-zA-Z0-9][a-zA-Z0-9._-]*(?::[a-zA-Z0-9._-]+)?$'
        return bool(re.match(pattern, model))


def validate_config(config_path: Optional[Path] = None) -> Tuple[bool, str]:
    """Convenience function to validate configuration.

    DOCGEN:LLM-FIRST
    Purpose: Quick validation function for CLI and startup
    Usage: is_valid, message = validate_config()
    Context: Uses default paths if not specified
    Dependencies: ConfigValidator, Path
    Returns: Tuple of (is_valid: bool, message: str)

    Args:
        config_path: Path to config file. Uses default if None.

    Returns:
        Tuple of (is_valid, formatted_message)
    """
    default_path = Path.home() / '.autofix' / 'global.yaml'
    path = config_path or default_path

    validator = ConfigValidator()
    result = validator.validate(path)

    return result.is_valid, str(result)


# CLI entry point
if __name__ == '__main__':
    # Setup basic logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(message)s'
    )

    # Get config path from args or use default
    if len(sys.argv) > 1:
        config_path = Path(sys.argv[1])
    else:
        config_path = Path.home() / '.autofix' / 'global.yaml'

    print(f"[*] Validating: {config_path}")
    print()

    validator = ConfigValidator()
    result = validator.validate(config_path)

    print(result)

    if not result.is_valid:
        sys.exit(1)
    elif result.warnings:
        sys.exit(0)  # Warnings don't fail
    else:
        sys.exit(0)
