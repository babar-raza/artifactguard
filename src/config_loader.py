"""
Configuration loader for the Auto-Fix System.

Loads and merges global and project-specific configurations,
and initializes logging with configurable levels and formats.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

import yaml

from src.config_validator import ConfigValidator


class JsonFormatter(logging.Formatter):
    """
    JSON formatter for structured logging.

    Formats log records as JSON for easy parsing by log aggregation systems.

    DOCGEN:
    Purpose: Format log records as JSON for structured logging in production environments
    Usage: Used by ConfigLoader when log format is set to 'json' in configuration
    Context: Part of the logging infrastructure, enables integration with ELK, Splunk, etc.
    Dependencies: logging, json, datetime modules
    Returns: JSON-formatted log string
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        Format a log record as a JSON string.

        DOCGEN:
        Purpose: Convert a logging.LogRecord into a JSON-formatted string
        Usage: Called automatically by the logging framework when emitting logs
        Context: Transforms log records into structured JSON for log aggregation
        Dependencies: logging.LogRecord, json, datetime
        Returns: JSON string representation of the log record
        """
        log_obj = {
            'timestamp': datetime.fromtimestamp(record.created).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }

        # Add exception info if present
        if record.exc_info:
            log_obj['exception'] = self.formatException(record.exc_info)

        # Add extra fields
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'created', 'filename', 'funcName',
                          'levelname', 'levelno', 'lineno', 'module', 'msecs',
                          'pathname', 'process', 'processName', 'relativeCreated',
                          'thread', 'threadName', 'exc_info', 'exc_text', 'stack_info']:
                log_obj[key] = value

        return json.dumps(log_obj)


class ConfigLoader:
    """
    Configuration loader and manager for the Auto-Fix System.

    Loads global configuration from ~/.autofix/global.yaml and merges it
    with project-specific configurations. Initializes logging based on config.

    DOCGEN:
    Purpose: Load, merge, and manage global and project-specific configurations
    Usage: Instantiate once at startup to initialize configuration and logging
    Context: Core configuration management for the entire Auto-Fix System
    Dependencies: yaml, pathlib, logging modules
    Returns: ConfigLoader instance with loaded configurations
    """

    def __init__(self, project_config_path: Optional[Path] = None):
        """
        Initialize the configuration loader.

        DOCGEN:
        Purpose: Initialize ConfigLoader with global and optional project config paths
        Usage: Called at system startup to load configurations
        Context: Sets up configuration system and initializes logging
        Dependencies: Path, yaml
        Returns: None (initializes instance state)
        """
        self.global_config_path = Path.home() / '.autofix' / 'global.yaml'
        self.project_config_path = project_config_path
        self.global_config = self._load_global_config()
        self.project_config = self._load_project_config() if project_config_path else {}
        self.merged_config = self._merge_configs()

    def _load_global_config(self) -> Dict[str, Any]:
        """
        Load global configuration from ~/.autofix/global.yaml.

        DOCGEN:
        Purpose: Load global configuration file and initialize logging subsystem
        Usage: Called during ConfigLoader initialization to load global settings
        Context: Provides system-wide default configuration for all projects
        Dependencies: Path, yaml, logging
        Returns: Dictionary containing global configuration settings
        """
        if not self.global_config_path.exists():
            logging.warning(f"Global config not found: {self.global_config_path}")
            logging.info("Using default configuration")
            return self._get_default_config()

        try:
            with open(self.global_config_path) as f:
                config = yaml.safe_load(f)

            # Validate configuration against schema
            validator = ConfigValidator()
            result = validator.validate_dict(config or {})
            if not result.is_valid:
                for error in result.errors:
                    logging.error(f"Config validation error: {error}")
                logging.warning("Configuration has errors - using defaults for invalid sections")
            elif result.warnings:
                for warning in result.warnings:
                    logging.warning(f"Config warning: {warning}")

            # Initialize logging based on config
            self._setup_logging(config.get('logging', {}))

            logging.info(f"Loaded global config from: {self.global_config_path}")
            return config

        except Exception as e:
            logging.error(f"Failed to load global config: {e}")
            return self._get_default_config()

    def _load_project_config(self) -> Dict[str, Any]:
        """
        Load project-specific configuration.

        DOCGEN:
        Purpose: Load project-specific overrides from .autofix.yaml in project root
        Usage: Called during initialization if project_config_path is provided
        Context: Allows per-project customization of global settings
        Dependencies: Path, yaml
        Returns: Dictionary containing project-specific configuration overrides
        """
        if not self.project_config_path or not self.project_config_path.exists():
            return {}

        try:
            with open(self.project_config_path) as f:
                config = yaml.safe_load(f)
            logging.info(f"Loaded project config from: {self.project_config_path}")
            return config

        except Exception as e:
            logging.error(f"Failed to load project config: {e}")
            return {}

    def _merge_configs(self) -> Dict[str, Any]:
        """
        Merge global and project configurations (project overrides global).

        DOCGEN:
        Purpose: Deep merge global config with project config, giving priority to project settings
        Usage: Called after both configs are loaded to create final configuration
        Context: Implements configuration hierarchy (global < project)
        Dependencies: copy module for deep merging
        Returns: Dictionary containing merged configuration with project overrides
        """
        merged = self.global_config.copy()

        # Deep merge project config into global config
        for key, value in self.project_config.items():
            if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
                merged[key].update(value)
            else:
                merged[key] = value

        return merged

    def _setup_logging(self, logging_config: Dict[str, Any]) -> None:
        """
        Configure logging based on configuration settings.

        DOCGEN:
        Purpose: Initialize logging with configurable level, format (text/json), and output
        Usage: Called by _load_global_config to setup logging system
        Context: Configures root logger with console and optional file handlers
        Dependencies: logging, Path, JsonFormatter
        Returns: None (configures global logging system)
        """
        log_level_str = logging_config.get('level', 'INFO').upper()
        log_format = logging_config.get('format', 'text')
        log_file = logging_config.get('file', None)

        # Map string to logging level
        log_level = getattr(logging, log_level_str, logging.INFO)

        # Define formatters
        if log_format == 'json':
            formatter = JsonFormatter()
        else:
            formatter = logging.Formatter(
                fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )

        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(log_level)

        # Remove existing handlers
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)

        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(log_level)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

        # File handler (if specified)
        if log_file:
            log_path = Path(log_file).expanduser()
            log_path.parent.mkdir(parents=True, exist_ok=True)

            file_handler = logging.FileHandler(log_path)
            file_handler.setLevel(log_level)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)

            root_logger.info(f"Logging to file: {log_path}")

        root_logger.info(f"Logging configured: level={log_level_str}, format={log_format}")

    def _get_default_config(self) -> Dict[str, Any]:
        """
        Get default configuration when no config file exists.

        DOCGEN:
        Purpose: Provide safe default configuration when global config is missing
        Usage: Called when ~/.autofix/global.yaml doesn't exist
        Context: Ensures system can run with sensible defaults
        Dependencies: None
        Returns: Dictionary containing default configuration values
        """
        return {
            'logging': {
                'level': 'INFO',
                'format': 'text',
                'file': None
            },
            'safety': {
                'max_patch_size_percent': 30,
                'require_test_validation': True,
                'require_git_snapshot': True,
                'max_concurrent_fixes': 1
            },
            'self_documentation': {
                'require_docstrings': True,
                'min_docstring_length': 10,
                'require_docgen_markers': True,
                'docgen_required_fields': [
                    'Purpose:',
                    'Usage:',
                    'Context:',
                    'Dependencies:',
                    'Returns:'
                ],
                'enforce_test_updates': True,
                'test_update_mode': 'warning',
                'allow_exceptions': ['__init__', '__str__', '__repr__']
            },
            'holistic_generation': {
                'enabled': True,
                'fallback_to_separate': True,
                'required_artifacts': ['code', 'docgen_markers', 'docstrings', 'tests', 'docs'],
                'allow_partial_success': False,
                'atomic_commit': True
            },
            'throttling': {
                'debounce_seconds': 2.0,
                'batch_mode': True,
                'batch_wait_seconds': 3.0
            },
            'gpu': {
                'enabled': True,
                'device': 'cuda',
                'memory_fraction': 0.5
            },
            'ollama': {
                'lazy_load': True,
                'preload_models': [],
                'auto_pull_on_demand': True
            },
            'ci_mode': {
                'enabled': False,
                'skip_ai_fixes': False,
                'model_override': 'qwen2.5-coder:1.5b',
                'max_fix_time': 60,
                'require_gpu': False
            },
            'models': {
                'docstrings': {
                    'model': 'qwen2.5-coder:7b',
                    'max_tokens': 2048,
                    'temperature': 0.3
                },
                'tests': {
                    'model': 'deepseek-coder-v2:16b',
                    'max_tokens': 4096,
                    'temperature': 0.2
                },
                'logic': {
                    'model': 'qwen2.5-coder:14b',
                    'max_tokens': 3072,
                    'temperature': 0.3
                }
            },
            'severity_routing': {
                'SEV-1': 'direct',
                'SEV-2': 'direct',
                'SEV-3': 'ollama_small',
                'SEV-4': 'ollama_large',
                'SEV-5': 'ollama_medium',
                'SEV-6': 'manual'
            },
            'exclude_patterns': [
                '**/node_modules/**',
                '**/__pycache__/**',
                '**/.venv/**',
                '**/.git/**',
                '**/dist/**',
                '**/build/**'
            ],
            'telemetry': {
                'enabled': True,
                'log_dir': 'telemetry',
                'metrics_retention_days': 30
            }
        }

    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value by key.

        DOCGEN:
        Purpose: Retrieve configuration value with optional default fallback
        Usage: Call to access any configuration setting from merged config
        Context: Primary interface for accessing configuration values
        Dependencies: None
        Returns: Configuration value or default if key doesn't exist
        """
        return self.merged_config.get(key, default)

    def get_nested(self, *keys: str, default: Any = None) -> Any:
        """
        Get a nested configuration value using key path.

        DOCGEN:
        Purpose: Access deeply nested configuration values using dot notation path
        Usage: config.get_nested('safety', 'max_patch_size_percent', default=30)
        Context: Convenient access to nested config without manual dict traversal
        Dependencies: None
        Returns: Nested configuration value or default if path doesn't exist
        """
        value = self.merged_config
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return default
            else:
                return default
        return value

    def get_all(self) -> Dict[str, Any]:
        """
        Get the complete merged configuration.

        DOCGEN:
        Purpose: Return entire merged configuration dictionary
        Usage: Called when full config dump is needed for debugging or persistence
        Context: Provides complete view of active configuration
        Dependencies: None
        Returns: Complete merged configuration dictionary
        """
        return self.merged_config.copy()
