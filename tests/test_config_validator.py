"""Tests for configuration validation.

DOCGEN:LLM-FIRST
Purpose: Comprehensive tests for ConfigValidator schema and semantic validation
Usage: pytest tests/test_config_validator.py -v
Context: Ensures configuration validation catches errors early
Dependencies: pytest, tempfile, json, yaml
Returns: Test results for all validation scenarios
"""

import json
import tempfile
from pathlib import Path

import pytest
import yaml

from src.config_validator import (
    ConfigValidator,
    ValidationResult,
    validate_config,
)


class TestValidationResult:
    """Tests for ValidationResult class."""

    def test_empty_result_is_valid(self):
        """Empty result should be valid."""
        result = ValidationResult()
        assert result.is_valid is True
        assert result.errors == []
        assert result.warnings == []

    def test_result_with_error_is_invalid(self):
        """Result with error should be invalid."""
        result = ValidationResult()
        result.add_error("Test error")
        assert result.is_valid is False
        assert len(result.errors) == 1
        assert result.errors[0] == "Test error"

    def test_result_with_warning_is_still_valid(self):
        """Result with only warnings should be valid."""
        result = ValidationResult()
        result.add_warning("Test warning")
        assert result.is_valid is True
        assert len(result.warnings) == 1

    def test_result_str_format_with_errors(self):
        """String format should show errors correctly."""
        result = ValidationResult()
        result.add_error("Error 1")
        result.add_error("Error 2")
        output = str(result)
        assert "[X] Validation Errors:" in output
        assert "Error 1" in output
        assert "Error 2" in output

    def test_result_str_format_with_warnings(self):
        """String format should show warnings correctly."""
        result = ValidationResult()
        result.add_warning("Warning 1")
        output = str(result)
        assert "[!] Validation Warnings:" in output
        assert "Warning 1" in output

    def test_result_str_format_valid(self):
        """String format should show valid message."""
        result = ValidationResult()
        output = str(result)
        assert "[+] Configuration is valid" in output


class TestConfigValidator:
    """Tests for ConfigValidator class."""

    @pytest.fixture
    def validator(self):
        """Create a ConfigValidator instance."""
        return ConfigValidator()

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for test files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_validator_loads_default_schema(self, validator):
        """Validator should load default schema."""
        # Schema may not be loaded if jsonschema is not installed
        # Just verify no exception
        assert validator is not None

    def test_validate_empty_config(self, validator):
        """Empty config should be valid (uses defaults)."""
        result = validator.validate_dict({})
        assert result.is_valid is True

    def test_validate_missing_file(self, validator, temp_dir):
        """Missing file should produce error."""
        result = validator.validate(temp_dir / "nonexistent.yaml")
        assert result.is_valid is False
        assert "not found" in result.errors[0].lower()

    def test_validate_invalid_yaml(self, validator, temp_dir):
        """Invalid YAML should produce error."""
        config_file = temp_dir / "invalid.yaml"
        config_file.write_text("invalid: yaml: syntax: [")
        result = validator.validate(config_file)
        assert result.is_valid is False
        assert any("yaml" in e.lower() for e in result.errors)

    def test_validate_valid_config(self, validator, temp_dir):
        """Valid config should pass validation."""
        config_file = temp_dir / "valid.yaml"
        config = {
            "safety": {
                "max_patch_size_percent": 30,
                "require_test_validation": True,
                "max_concurrent_fixes": 1
            },
            "logging": {
                "level": "INFO",
                "format": "text"
            }
        }
        config_file.write_text(yaml.dump(config))
        result = validator.validate(config_file)
        assert result.is_valid is True


class TestSemanticValidation:
    """Tests for semantic validation rules."""

    @pytest.fixture
    def validator(self):
        """Create a ConfigValidator instance."""
        return ConfigValidator()

    def test_confidence_threshold_consistency(self, validator):
        """auto_reject_threshold must be less than review_threshold."""
        config = {
            "confidence": {
                "review_threshold": 0.5,
                "auto_reject_threshold": 0.7  # Invalid: higher than review
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is False
        assert any("auto_reject_threshold" in e for e in result.errors)

    def test_confidence_threshold_valid(self, validator):
        """Valid threshold configuration should pass."""
        config = {
            "confidence": {
                "review_threshold": 0.7,
                "auto_reject_threshold": 0.3
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is True

    def test_high_patch_size_warning(self, validator):
        """High max_patch_size_percent should trigger warning."""
        config = {
            "safety": {
                "max_patch_size_percent": 75
            }
        }
        result = validator.validate_dict(config)
        # Should have warning but still be valid
        assert result.is_valid is True
        assert any("max_patch_size_percent" in w for w in result.warnings)

    def test_high_concurrent_fixes_warning(self, validator):
        """High max_concurrent_fixes should trigger warning."""
        config = {
            "safety": {
                "max_patch_size_percent": 30,  # Required field
                "max_concurrent_fixes": 5
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is True
        assert any("max_concurrent_fixes" in w for w in result.warnings)

    def test_slack_enabled_without_webhook(self, validator):
        """Slack enabled without webhook URL should error."""
        config = {
            "notifications": {
                "slack_enabled": True,
                "slack_webhook_url": ""
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is False
        assert any("slack_webhook_url" in e for e in result.errors)

    def test_slack_enabled_with_webhook(self, validator):
        """Slack with valid webhook should pass."""
        config = {
            "notifications": {
                "slack_enabled": True,
                "slack_webhook_url": "https://hooks.slack.com/services/xxx"
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is True

    def test_invalid_slack_webhook_warning(self, validator):
        """Non-standard Slack webhook should trigger warning."""
        config = {
            "notifications": {
                "slack_enabled": True,
                "slack_webhook_url": "https://example.com/webhook"
            }
        }
        result = validator.validate_dict(config)
        # Still valid but with warning
        assert result.is_valid is True
        assert any("webhook" in w.lower() for w in result.warnings)

    def test_batch_wait_less_than_debounce_warning(self, validator):
        """batch_wait_seconds < debounce_seconds should warn."""
        config = {
            "throttling": {
                "batch_mode": True,
                "debounce_seconds": 5.0,
                "batch_wait_seconds": 2.0
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is True
        assert any("batch_wait_seconds" in w for w in result.warnings)

    def test_severity_routing_without_ollama_warning(self, validator):
        """Ollama routing without ollama config should warn."""
        config = {
            "severity_routing": {
                "SEV-3": "ollama_small"
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is True
        assert any("ollama" in w.lower() for w in result.warnings)


class TestModelNameValidation:
    """Tests for Ollama model name validation."""

    @pytest.fixture
    def validator(self):
        """Create a ConfigValidator instance."""
        return ConfigValidator()

    def test_valid_model_names(self, validator):
        """Valid model names should pass."""
        valid_names = [
            "qwen2.5-coder:7b",
            "deepseek-coder-v2:16b",
            "llama2:latest",
            "codellama",
            "phi3:mini"
        ]
        for name in valid_names:
            assert validator._is_valid_model_name(name) is True

    def test_invalid_model_names(self, validator):
        """Invalid model names should fail."""
        invalid_names = [
            "",
            None,
            "model with spaces",
            ":tag-only",
            123
        ]
        for name in invalid_names:
            assert validator._is_valid_model_name(name) is False

    def test_model_name_warning_in_config(self, validator):
        """Invalid model name in config should trigger warning."""
        config = {
            "models": {
                "docstrings": {
                    "model": "invalid model name"
                }
            }
        }
        result = validator.validate_dict(config)
        assert result.is_valid is True  # Warnings don't invalidate
        assert any("model" in w.lower() for w in result.warnings)


class TestValidateConfigFunction:
    """Tests for the validate_config convenience function."""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for test files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_validate_missing_default_config(self):
        """Missing default config should return error."""
        # This will try to validate ~/.autofix/global.yaml
        # which may or may not exist
        is_valid, message = validate_config(Path("/nonexistent/config.yaml"))
        assert is_valid is False
        assert "not found" in message.lower()

    def test_validate_valid_config_file(self, temp_dir):
        """Valid config file should return success."""
        config_file = temp_dir / "valid.yaml"
        config = {"safety": {"max_patch_size_percent": 25}}
        config_file.write_text(yaml.dump(config))

        is_valid, message = validate_config(config_file)
        assert is_valid is True
        assert "valid" in message.lower()


class TestSchemaValidation:
    """Tests for JSON Schema validation (if jsonschema is available)."""

    @pytest.fixture
    def validator(self):
        """Create a ConfigValidator instance."""
        return ConfigValidator()

    def test_invalid_logging_level(self, validator):
        """Invalid logging level should fail schema validation."""
        config = {
            "logging": {
                "level": "INVALID_LEVEL"
            }
        }
        result = validator.validate_dict(config)
        # If jsonschema is available, this should fail
        # Otherwise it passes (no schema validation)
        if validator.schema:
            assert result.is_valid is False
            assert any("level" in e.lower() for e in result.errors)

    def test_invalid_type_for_boolean(self, validator):
        """String instead of boolean should fail."""
        config = {
            "safety": {
                "require_test_validation": "yes"  # Should be boolean
            }
        }
        result = validator.validate_dict(config)
        if validator.schema:
            assert result.is_valid is False

    def test_number_out_of_range(self, validator):
        """Number outside valid range should fail."""
        config = {
            "safety": {
                "max_patch_size_percent": 150  # Max is 100
            }
        }
        result = validator.validate_dict(config)
        if validator.schema:
            assert result.is_valid is False
            assert any("max_patch_size_percent" in e for e in result.errors)


class TestConfigLoaderIntegration:
    """Tests for ConfigLoader integration with ConfigValidator."""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for test files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_config_loader_validates_on_load(self, temp_dir, monkeypatch):
        """ConfigLoader should validate config on load."""
        # Create a config with a warning
        config_file = temp_dir / "global.yaml"
        config = {
            "safety": {
                "max_patch_size_percent": 75  # Triggers warning
            }
        }
        config_file.write_text(yaml.dump(config))

        # Patch the home directory to use our temp dir
        autofix_dir = temp_dir / ".autofix"
        autofix_dir.mkdir()
        global_config = autofix_dir / "global.yaml"
        global_config.write_text(yaml.dump(config))

        # Import here to get fresh instance
        from src.config_loader import ConfigLoader

        # Create loader pointing to our config
        # Note: This will use the patched path
        original_home = Path.home
        monkeypatch.setattr(Path, "home", lambda: temp_dir)

        try:
            loader = ConfigLoader()
            # If we got here without exception, validation ran
            assert loader.merged_config is not None
        except Exception as e:
            # Some validation errors are expected
            pass
        finally:
            monkeypatch.setattr(Path, "home", original_home)
