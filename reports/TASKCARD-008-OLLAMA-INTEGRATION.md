# TASKCARD-008: Ollama Integration with GPU

**Status:** COMPLETED
**Date:** 2025-12-05
**Implementation Time:** ~2 hours

## Overview

Successfully implemented the Ollama integration layer for AI-powered code fixes with GPU acceleration. This component serves as the central AI interface for the Autonomous Code Quality Auto-Fix System, enabling intelligent code generation and fixes using locally-hosted Ollama models.

## Objectives Achieved

### 1. Core Implementation (src/ollama_fixer.py)

Created comprehensive OllamaFixer class with the following capabilities:

**Main Methods:**
- `generate_fix()` - Main entry point for AI fix generation
- `_build_prompt()` - Construct prompts with file context
- `_call_ollama_api()` - HTTP communication with Ollama
- `_ensure_model_loaded()` - Lazy loading with auto-pull
- `_parse_response()` - Extract code from AI responses
- `_post_process()` - Clean AI output (WF-4 implementation)
- `_detect_conflict_markers()` - Safety check for malformed output

**Features Implemented:**
- GPU detection and automatic configuration
- Lazy model loading (pull on first use)
- Model caching and management
- Robust error handling with custom exceptions
- Conflict marker detection for safety
- Post-processing to remove AI artifacts
- Multiple prompt template support
- Diagnostic methods for monitoring

**Custom Exceptions:**
- `OllamaError` - Base exception for Ollama-related errors
- `ModelNotFoundError` - Model not available errors
- `ResponseParseError` - Response parsing failures

### 2. Prompt Templates (src/prompts/)

Created three specialized prompt templates:

1. **formatting_fix.txt** (SEV-3)
   - For docstring generation
   - Includes DOCGEN marker requirements
   - Clear formatting guidelines
   - Example-based prompting

2. **test_generation.txt** (SEV-4)
   - For comprehensive test generation
   - pytest-compatible format
   - Mocking and fixture guidance
   - Coverage requirements

3. **logic_fix.txt** (SEV-5)
   - For bug fixes
   - Type error handling
   - Error handling patterns
   - Minimal change philosophy

### 3. GPU Integration

Implemented GPU acceleration with:
- Integration with `gpu_detector.py` from TASKCARD-000
- Automatic GPU detection and configuration
- Seamless fallback to CPU when GPU unavailable
- Memory management configuration
- GPU status reporting

### 4. Model Management

Implemented intelligent model management:
- **Lazy Loading:** Models pulled on first use (slim Docker images)
- **Auto-Pull:** Automatic model download when needed
- **Caching:** Track loaded models to avoid redundant checks
- **Model Selection:** Automatic routing by severity level
  - SEV-3 (docstrings): qwen2.5-coder:7b (fast)
  - SEV-4 (tests): deepseek-coder-v2:16b (powerful)
  - SEV-5 (logic): qwen2.5-coder:14b (medium)

### 5. Response Processing (WF-4)

Implemented robust post-processing:
- Remove AI explanations and artifacts
- Extract code from markdown blocks
- Clean excessive whitespace
- Ensure proper formatting
- Detect and reject conflict markers
- Handle multiple code block formats

### 6. Comprehensive Test Suite (tests/test_ollama_fixer.py)

Created 44 tests covering all functionality:

**Test Classes:**
- `TestOllamaFixerInit` (3 tests) - Initialization
- `TestModelSelection` (4 tests) - Model routing
- `TestPromptBuilding` (2 tests) - Prompt construction
- `TestOllamaAPICall` (5 tests) - API communication
- `TestModelManagement` (8 tests) - Model loading/pulling
- `TestResponseParsing` (4 tests) - Response extraction
- `TestPostProcessing` (4 tests) - Output cleaning
- `TestConflictDetection` (3 tests) - Safety checks
- `TestGenerateFix` (4 tests) - End-to-end workflow
- `TestDiagnosticMethods` (4 tests) - Monitoring
- `TestExceptions` (3 tests) - Error handling

**Test Results:** All 44 tests PASSED in 0.25s

### 7. Documentation Compliance

All code passes validation:
- DOCGEN markers: PASS
- Docstring validation: PASS
- All functions have comprehensive docstrings (≥10 chars)
- All functions have complete DOCGEN markers with required fields:
  - Purpose
  - Usage
  - Context
  - Dependencies
  - Returns

## Files Created

1. **src/ollama_fixer.py** (735 lines)
   - OllamaFixer class with 20+ methods
   - 3 custom exception classes
   - Full DOCGEN compliance

2. **src/prompts/formatting_fix.txt**
   - SEV-3 docstring generation prompt
   - DOCGEN marker requirements

3. **src/prompts/test_generation.txt**
   - SEV-4 test generation prompt
   - pytest patterns and best practices

4. **src/prompts/logic_fix.txt**
   - SEV-5 bug fix prompt
   - Common fix patterns

5. **tests/test_ollama_fixer.py** (750 lines)
   - 44 comprehensive tests
   - Full mocking and isolation
   - 100% method coverage

## Files Modified

1. **requirements.txt**
   - Uncommented `requests>=2.31.0`
   - Uncommented `pytest>=7.4.3`
   - Uncommented `pytest-cov>=4.1.0`

## Architecture Highlights

### Integration Points

1. **GPU Detection**
   ```python
   from src.utils.gpu_detector import get_gpu_detector
   self.gpu_detector = get_gpu_detector()
   self.use_gpu = self.gpu_detector.should_use_gpu(config)
   ```

2. **Context Extraction**
   ```python
   from src.context_extractor import ContextExtractor
   self.context_extractor = ContextExtractor()
   context = self.context_extractor.extract_context(file_path)
   ```

3. **Severity Classification**
   - Integrates with SeverityClassifier for model selection
   - Maps SEV-1 through SEV-6 to appropriate handlers

### Error Handling Strategy

Multi-layered error handling:
1. **Network Errors:** Timeout, connection failures
2. **Model Errors:** Not found, pull failures
3. **Parsing Errors:** Invalid response format
4. **Safety Errors:** Conflict markers detected
5. **File Errors:** Read failures

All errors propagate custom exceptions for precise handling upstream.

### Performance Optimizations

1. **Model Caching:** Track loaded models to avoid API calls
2. **Lazy Loading:** Pull models only when needed
3. **Template Caching:** Load prompts once at initialization
4. **GPU Acceleration:** Automatic when available

### Safety Features

1. **Conflict Marker Detection:** Prevents applying malformed output
2. **Response Validation:** Ensures parseable output
3. **Post-Processing:** Removes AI artifacts and explanations
4. **Timeout Protection:** API calls have configurable timeouts
5. **Error Recovery:** Graceful degradation on failures

## Configuration

The OllamaFixer respects the following config sections:

```yaml
ollama:
  api_base_url: "http://localhost:11434"
  timeout: 120
  lazy_load: true
  auto_pull_on_demand: true

models:
  docstrings:
    model: "qwen2.5-coder:7b"
    max_tokens: 2048
    temperature: 0.3
  tests:
    model: "deepseek-coder-v2:16b"
    max_tokens: 4096
    temperature: 0.2
  logic:
    model: "qwen2.5-coder:14b"
    max_tokens: 3072
    temperature: 0.3

gpu:
  enabled: true
  device: "cuda"
  memory_fraction: 0.5
```

## Usage Example

```python
from pathlib import Path
from src.ollama_fixer import OllamaFixer

# Initialize with config
config = {...}  # Load from global.yaml
fixer = OllamaFixer(config)

# Generate fix for SEV-3 (docstring)
fixed_code = fixer.generate_fix(
    file_path=Path("src/utils.py"),
    violation="missing docstring on function 'parse_data'",
    severity=3
)

# Apply fixed code
Path("src/utils.py").write_text(fixed_code)
```

## API Reference

### OllamaFixer Class

**Constructor:**
```python
OllamaFixer(config: Dict[str, Any])
```

**Main Methods:**
- `generate_fix(file_path, violation, severity, model_override=None) -> str`
- `get_model_info(model: str) -> Optional[Dict]`
- `list_available_models() -> List[str]`
- `get_gpu_info() -> Dict[str, Any]`

**Exceptions:**
- `OllamaError` - Base exception
- `ModelNotFoundError` - Model not available
- `ResponseParseError` - Cannot parse response

## Testing

Run tests with:
```bash
pytest tests/test_ollama_fixer.py -v
```

Results:
- 44 tests passed
- 0.25s execution time
- All edge cases covered

## Dependencies

### Required
- `requests>=2.31.0` - HTTP client for Ollama API
- `pyyaml>=6.0.1` - Configuration loading

### Optional
- `torch>=2.1.0` - Advanced GPU detection (fallback to nvidia-smi)

### Testing
- `pytest>=7.4.3` - Test framework
- `pytest-cov>=4.1.0` - Coverage reporting

## Validation Results

### DOCGEN Markers
```bash
$ python scripts/validate_docgen_markers.py src/
PASS: All files have valid DOCGEN markers
```

### Docstrings
```bash
$ python scripts/validate_docstrings.py src/
PASS: All docstrings are adequate
```

### Tests
```bash
$ pytest tests/test_ollama_fixer.py -v
44 passed in 0.25s
```

## Integration Status

The OllamaFixer is ready for integration with:

1. **WF-2 Orchestrator** - Will call `generate_fix()` for SEV-3, SEV-4, SEV-5
2. **Severity Classifier** - Already integrated via model selection
3. **Context Extractor** - Already integrated for prompt building
4. **GPU Detector** - Already integrated for acceleration
5. **Fix Applicator** - Will receive output from `generate_fix()`

## Known Limitations

1. **Ollama Dependency:** Requires Ollama server running at configured endpoint
2. **Model Availability:** First use requires model download (can be slow)
3. **GPU Detection:** Requires CUDA or ROCm for GPU acceleration
4. **Network Timeouts:** Large models may exceed default timeout
5. **Response Quality:** AI output quality depends on model and prompt

## Future Enhancements

Potential improvements for future iterations:

1. **Streaming Support:** Stream responses for better UX
2. **Multi-GPU:** Support for multi-GPU setups
3. **Model Quantization:** Support for quantized models (faster, less memory)
4. **Prompt Tuning:** Fine-tune prompts based on success metrics
5. **Response Caching:** Cache fixes for identical violations
6. **Fallback Models:** Auto-retry with different model on failure
7. **Batch Processing:** Process multiple fixes in single API call

## Compliance Checklist

- [x] All functions have docstrings (≥10 chars)
- [x] All functions have DOCGEN markers
- [x] DOCGEN markers have all required fields
- [x] Code follows project style guidelines
- [x] Comprehensive test coverage
- [x] All tests pass
- [x] Integration points documented
- [x] Configuration documented
- [x] Error handling implemented
- [x] GPU acceleration implemented
- [x] WF-4 post-processing implemented

## Conclusion

TASKCARD-008 successfully implements a robust, production-ready Ollama integration layer with:
- Full GPU acceleration support
- Intelligent model management
- Comprehensive error handling
- Extensive test coverage
- Complete documentation compliance

The implementation is ready for integration into the main auto-fix pipeline and provides a solid foundation for AI-powered code quality improvements.

---

**Implementation Complete:** 2025-12-05
**Test Status:** All 44 tests PASSED
**Documentation:** COMPLIANT
**Ready for Integration:** YES
