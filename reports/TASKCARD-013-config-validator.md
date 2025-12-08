# TASKCARD-013: Configuration Validator

## Status: COMPLETED

## Priority: CRITICAL

## Estimated Effort: 1 hour

---

## Overview

Implement JSON Schema validation for configuration files to catch errors early at startup rather than experiencing cryptic runtime errors.

## Problem Statement

Invalid config files cause cryptic runtime errors deep in the system. Need early validation with clear error messages at startup.

## Requirements

### 1. JSON Schema Definition

Create `schemas/global_config.schema.json` with:
- Required sections: severity, fix_tiers, safety
- Type validation for all fields
- Range constraints (min/max values)
- Pattern validation where applicable

### 2. ConfigValidator Class

Create `src/config_validator.py` with:
- Schema loading from JSON file
- YAML config validation against schema
- Semantic validation beyond schema (e.g., threshold consistency)
- Clear error messages with path to invalid field

### 3. Integration Points

- Called at startup before any other initialization
- Called when config files are modified
- CLI command for manual validation: `python -m src.config_validator`

## Implementation

### Schema Structure

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["safety"],
  "properties": {
    "safety": { "required": ["max_patch_size_percent"] },
    "models": { "model name -> model config mapping" },
    "confidence": { "thresholds must be consistent" },
    "ollama": { "lazy_load, preload_models, auto_pull" }
  }
}
```

### Semantic Validations

1. `auto_reject_threshold < review_threshold` (confidence)
2. `max_patch_size_percent <= 50` (safety warning)
3. `max_concurrent_fixes >= 1` (safety)
4. Model names must be valid Ollama model format

## Files Modified/Created

- `schemas/global_config.schema.json` (NEW)
- `src/config_validator.py` (NEW)
- `src/config_loader.py` (MODIFIED - add validation call)

## Testing

```bash
# Validate config
python -m src.config_validator ~/.autofix/global.yaml

# Test invalid config
python -m src.config_validator tests/fixtures/invalid_config.yaml
```

## Acceptance Criteria

- [x] JSON Schema created for global config
- [x] ConfigValidator class implemented
- [x] Semantic validation for threshold consistency
- [x] CLI validation command works
- [x] Integration with ConfigLoader startup
- [x] Clear error messages with field paths
- [x] Unit tests for validation scenarios (29 tests)

## Notes

- Uses jsonschema library (already in requirements)
- Schema should be flexible for future extensions
- Warnings vs errors distinction (warnings don't block startup)
