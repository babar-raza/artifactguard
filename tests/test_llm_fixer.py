"""Tests for LLM integration with GPU acceleration.

Comprehensive test suite for LLMFixer including prompt building,
API calls, model management, and response parsing.

DOCGEN:
Purpose: Test suite for LLMFixer AI integration functionality
Usage: pytest tests/test_llm_fixer.py -v
Context: Tests for src/llm_fixer.py implementation
Dependencies: pytest, unittest.mock, pathlib, json
Returns: Test results via pytest
"""

import json
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, mock_open
from typing import Dict, Any

from src.llm_fixer import (
    LLMFixer,
    LLMError,
    ModelNotFoundError,
    ResponseParseError
)
from src.context_extractor import FileContext


@pytest.fixture
def mock_config() -> Dict[str, Any]:
    """Create mock configuration for testing.

    DOCGEN:
    Purpose: Provide test configuration dictionary
    Usage: Called automatically by pytest for tests needing config
    Context: Fixture for consistent test configuration
    Dependencies: pytest
    Returns: Dictionary with test configuration
    """
    return {
        'ollama': {
            'api_base_url': 'http://localhost:11434',
            'timeout': 60,
            'lazy_load': True,
            'auto_pull_on_demand': True
        },
        'models': {
            'docstrings': {'model': 'qwen2.5-coder:7b', 'max_tokens': 2048},
            'tests': {'model': 'deepseek-coder-v2:16b', 'max_tokens': 4096},
            'logic': {'model': 'qwen2.5-coder:14b', 'max_tokens': 3072}
        },
        'gpu': {
            'enabled': True,
            'device': 'cuda',
            'memory_fraction': 0.5
        }
    }


@pytest.fixture
def mock_gpu_detector():
    """Create mock GPU detector.

    DOCGEN:
    Purpose: Mock GPU detector for testing without GPU
    Usage: Automatic fixture for GPU-related tests
    Context: Isolates GPU dependencies in tests
    Dependencies: unittest.mock
    Returns: Mock GPUDetector instance
    """
    detector = Mock()
    detector.is_available.return_value = True
    detector.should_use_gpu.return_value = True
    detector.get_device.return_value = 'cuda'
    detector.get_info.return_value = {
        'device': 'cuda',
        'device_name': 'Mock GPU',
        'device_count': 1
    }
    return detector


@pytest.fixture
def mock_context_extractor():
    """Create mock context extractor.

    DOCGEN:
    Purpose: Mock ContextExtractor for testing without file system
    Usage: Automatic fixture for context extraction tests
    Context: Isolates file system dependencies
    Dependencies: unittest.mock, FileContext
    Returns: Mock ContextExtractor instance
    """
    extractor = Mock()

    # Mock context
    mock_context = FileContext(
        file_path=Path('test.py'),
        imports=['import os', 'from pathlib import Path'],
        classes=[{'name': 'TestClass', 'methods': []}],
        functions=[{'name': 'test_func', 'signature': 'def test_func()'}],
        module_docstring='Test module',
        related_files=[],
        dependents=[]
    )

    extractor.extract_context.return_value = mock_context
    extractor.format_context_for_llm.return_value = "# Mock context"

    return extractor


@pytest.fixture
@patch('src.llm_fixer.get_gpu_detector')
@patch('src.llm_fixer.ContextExtractor')
def llm_fixer(mock_ctx_class, mock_gpu_func, mock_config, mock_gpu_detector, mock_context_extractor):
    """Create LLMFixer instance for testing.

    DOCGEN:
    Purpose: Provide configured LLMFixer instance for tests
    Usage: Automatic fixture for LLMFixer tests
    Context: Main test fixture with all dependencies mocked
    Dependencies: pytest, mocks
    Returns: LLMFixer instance with mocked dependencies
    """
    mock_gpu_func.return_value = mock_gpu_detector
    mock_ctx_class.return_value = mock_context_extractor

    with patch('builtins.open', mock_open(read_data='Mock prompt template: {file_content}')):
        with patch('pathlib.Path.exists', return_value=True):
            fixer = LLMFixer(mock_config)

    return fixer


class TestLLMFixerInit:
    """Test suite for LLMFixer initialization.

    DOCGEN:
    Purpose: Test LLMFixer initialization and configuration
    Usage: pytest tests/test_llm_fixer.py::TestLLMFixerInit
    Context: Tests for __init__ method
    Dependencies: pytest, mocks
    Returns: Test results
    """

    @patch('src.llm_fixer.get_gpu_detector')
    @patch('src.llm_fixer.ContextExtractor')
    def test_init_success(self, mock_ctx_class, mock_gpu_func, mock_config, mock_gpu_detector, mock_context_extractor):
        """Test successful initialization."""
        mock_gpu_func.return_value = mock_gpu_detector
        mock_ctx_class.return_value = mock_context_extractor

        with patch('builtins.open', mock_open(read_data='Test prompt')):
            with patch('pathlib.Path.exists', return_value=True):
                fixer = LLMFixer(mock_config)

        assert fixer.config == mock_config
        assert fixer.use_gpu is True
        assert fixer.api_base_url == 'http://localhost:11434'

    @patch('src.llm_fixer.requests', None)
    def test_init_without_requests(self, mock_config):
        """Test initialization fails without requests library."""
        with pytest.raises(ImportError, match="requests library is required"):
            LLMFixer(mock_config)

    @patch('src.llm_fixer.get_gpu_detector')
    @patch('src.llm_fixer.ContextExtractor')
    def test_init_loads_prompts(self, mock_ctx_class, mock_gpu_func, mock_config, mock_gpu_detector, mock_context_extractor):
        """Test prompt templates are loaded during init."""
        mock_gpu_func.return_value = mock_gpu_detector
        mock_ctx_class.return_value = mock_context_extractor

        prompt_content = 'Test prompt: {file_content}'

        with patch('builtins.open', mock_open(read_data=prompt_content)):
            with patch('pathlib.Path.exists', return_value=True):
                fixer = LLMFixer(mock_config)

        assert 'formatting' in fixer.prompts
        assert 'test_generation' in fixer.prompts
        assert 'logic' in fixer.prompts


class TestModelSelection:
    """Test suite for model selection logic.

    DOCGEN:
    Purpose: Test model selection based on severity levels
    Usage: pytest tests/test_llm_fixer.py::TestModelSelection
    Context: Tests for _select_model_for_severity method
    Dependencies: pytest, LLMFixer
    Returns: Test results
    """

    def test_select_model_sev3_docstrings(self, llm_fixer):
        """Test model selection for SEV-3 (docstrings)."""
        model = llm_fixer._select_model_for_severity(3)
        assert model == 'qwen2.5-coder:7b'

    def test_select_model_sev4_tests(self, llm_fixer):
        """Test model selection for SEV-4 (tests)."""
        model = llm_fixer._select_model_for_severity(4)
        assert model == 'deepseek-coder-v2:16b'

    def test_select_model_sev5_logic(self, llm_fixer):
        """Test model selection for SEV-5 (logic)."""
        model = llm_fixer._select_model_for_severity(5)
        assert model == 'qwen2.5-coder:14b'

    def test_select_model_default(self, llm_fixer):
        """Test model selection for other severity levels."""
        model = llm_fixer._select_model_for_severity(1)
        assert model == 'qwen2.5-coder:7b'


class TestPromptBuilding:
    """Test suite for prompt building.

    DOCGEN:
    Purpose: Test prompt construction with context
    Usage: pytest tests/test_llm_fixer.py::TestPromptBuilding
    Context: Tests for _build_prompt method
    Dependencies: pytest, LLMFixer, FileContext
    Returns: Test results
    """

    def test_build_prompt_sev3(self, llm_fixer):
        """Test prompt building for SEV-3 (formatting/docstrings)."""
        mock_context = FileContext(
            file_path=Path('test.py'),
            imports=[],
            classes=[],
            functions=[],
            module_docstring='',
            related_files=[],
            dependents=[]
        )

        prompt = llm_fixer._build_prompt(
            severity=3,
            file_path=Path('test.py'),
            file_content='def test(): pass',
            violation='missing docstring',
            context=mock_context
        )

        assert isinstance(prompt, str)
        assert len(prompt) > 0

    def test_build_prompt_includes_context(self, llm_fixer):
        """Test that prompt includes context."""
        mock_context = FileContext(
            file_path=Path('test.py'),
            imports=['import os'],
            classes=[],
            functions=[{'name': 'test_func', 'signature': 'def test_func()'}],
            module_docstring='Test module',
            related_files=[],
            dependents=[]
        )

        llm_fixer.context_extractor.format_context_for_llm.return_value = "# Context\nimport os"

        prompt = llm_fixer._build_prompt(
            severity=3,
            file_path=Path('test.py'),
            file_content='def test(): pass',
            violation='missing docstring',
            context=mock_context
        )

        # Verify context extractor was called
        llm_fixer.context_extractor.format_context_for_llm.assert_called_once_with(mock_context)


class TestOllamaAPICall:
    """Test suite for Ollama API calls.

    DOCGEN:
    Purpose: Test HTTP communication with Ollama API
    Usage: pytest tests/test_llm_fixer.py::TestOllamaAPICall
    Context: Tests for _call_ollama_api method
    Dependencies: pytest, requests mock
    Returns: Test results
    """

    @patch('src.llm_fixer.requests.post')
    def test_call_api_success(self, mock_post, llm_fixer):
        """Test successful API call."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'response': 'def test():\n    """Test function."""\n    pass',
            'model': 'qwen2.5-coder:7b'
        }
        mock_post.return_value = mock_response

        result = llm_fixer._call_ollama_api('qwen2.5-coder:7b', 'test prompt')

        assert 'response' in result
        mock_post.assert_called_once()

    @patch('src.llm_fixer.requests.post')
    def test_call_api_timeout(self, mock_post, llm_fixer):
        """Test API timeout handling."""
        import requests
        mock_post.side_effect = requests.exceptions.Timeout()

        with pytest.raises(LLMError, match="timeout"):
            llm_fixer._call_ollama_api('qwen2.5-coder:7b', 'test prompt')

    @patch('src.llm_fixer.requests.post')
    def test_call_api_connection_error(self, mock_post, llm_fixer):
        """Test connection error handling."""
        import requests
        mock_post.side_effect = requests.exceptions.ConnectionError()

        with pytest.raises(LLMError, match="Cannot connect"):
            llm_fixer._call_ollama_api('qwen2.5-coder:7b', 'test prompt')

    @patch('src.llm_fixer.requests.post')
    def test_call_api_model_not_found(self, mock_post, llm_fixer):
        """Test model not found error."""
        import requests
        mock_response = Mock()
        mock_response.status_code = 404
        mock_post.side_effect = requests.exceptions.HTTPError(response=mock_response)

        with pytest.raises(ModelNotFoundError):
            llm_fixer._call_ollama_api('nonexistent:model', 'test prompt')

    @patch('src.llm_fixer.requests.post')
    def test_call_api_with_gpu(self, mock_post, llm_fixer):
        """Test API call includes GPU configuration."""
        mock_response = Mock()
        mock_response.json.return_value = {'response': 'test'}
        mock_post.return_value = mock_response

        llm_fixer.use_gpu = True
        llm_fixer._call_ollama_api('qwen2.5-coder:7b', 'test prompt')

        # Check that payload includes num_gpu
        call_args = mock_post.call_args
        payload = call_args[1]['json']
        assert payload['options']['num_gpu'] == 1


class TestModelManagement:
    """Test suite for model loading and management.

    DOCGEN:
    Purpose: Test model lazy loading and auto-pull functionality
    Usage: pytest tests/test_llm_fixer.py::TestModelManagement
    Context: Tests for _ensure_model_loaded, _check_model_exists, _pull_model
    Dependencies: pytest, requests mock
    Returns: Test results
    """

    @patch.object(LLMFixer, '_check_model_exists')
    def test_ensure_model_loaded_cached(self, mock_check, llm_fixer):
        """Test model loading from cache."""
        llm_fixer._loaded_models.add('qwen2.5-coder:7b')

        llm_fixer._ensure_model_loaded('qwen2.5-coder:7b')

        # Should not check existence if cached
        mock_check.assert_not_called()

    @patch.object(LLMFixer, '_check_model_exists')
    def test_ensure_model_loaded_exists(self, mock_check, llm_fixer):
        """Test model loading when model exists."""
        mock_check.return_value = True

        llm_fixer._ensure_model_loaded('qwen2.5-coder:7b')

        assert 'qwen2.5-coder:7b' in llm_fixer._loaded_models

    @patch.object(LLMFixer, '_check_model_exists')
    @patch.object(LLMFixer, '_pull_model')
    def test_ensure_model_loaded_auto_pull(self, mock_pull, mock_check, llm_fixer):
        """Test auto-pull when model doesn't exist."""
        mock_check.return_value = False

        llm_fixer._ensure_model_loaded('qwen2.5-coder:7b')

        mock_pull.assert_called_once_with('qwen2.5-coder:7b')
        assert 'qwen2.5-coder:7b' in llm_fixer._loaded_models

    @patch.object(LLMFixer, '_check_model_exists')
    def test_ensure_model_loaded_no_auto_pull(self, mock_check, llm_fixer):
        """Test error when auto-pull disabled."""
        mock_check.return_value = False
        llm_fixer.ollama_config['auto_pull_on_demand'] = False

        with pytest.raises(ModelNotFoundError, match="auto_pull_on_demand is disabled"):
            llm_fixer._ensure_model_loaded('qwen2.5-coder:7b')

    @patch('src.llm_fixer.requests.get')
    def test_check_model_exists_true(self, mock_get, llm_fixer):
        """Test checking model existence - model exists."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'models': [
                {'name': 'qwen2.5-coder:7b'},
                {'name': 'other:model'}
            ]
        }
        mock_get.return_value = mock_response

        result = llm_fixer._check_model_exists('qwen2.5-coder:7b')

        assert result is True

    @patch('src.llm_fixer.requests.get')
    def test_check_model_exists_false(self, mock_get, llm_fixer):
        """Test checking model existence - model doesn't exist."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'models': [
                {'name': 'other:model'}
            ]
        }
        mock_get.return_value = mock_response

        result = llm_fixer._check_model_exists('qwen2.5-coder:7b')

        assert result is False

    @patch('src.llm_fixer.requests.post')
    def test_pull_model_success(self, mock_post, llm_fixer):
        """Test successful model pull."""
        mock_response = Mock()
        mock_response.iter_lines.return_value = [
            b'{"status": "downloading"}',
            b'{"status": "complete"}'
        ]
        mock_post.return_value = mock_response

        llm_fixer._pull_model('qwen2.5-coder:7b')

        mock_post.assert_called_once()

    @patch('src.llm_fixer.requests.post')
    def test_pull_model_not_found(self, mock_post, llm_fixer):
        """Test pulling non-existent model."""
        import requests
        mock_response = Mock()
        mock_response.status_code = 404
        mock_post.side_effect = requests.exceptions.HTTPError(response=mock_response)

        with pytest.raises(ModelNotFoundError):
            llm_fixer._pull_model('nonexistent:model')


class TestResponseParsing:
    """Test suite for response parsing.

    DOCGEN:
    Purpose: Test AI response parsing and code extraction
    Usage: pytest tests/test_llm_fixer.py::TestResponseParsing
    Context: Tests for _parse_response method
    Dependencies: pytest, LLMFixer
    Returns: Test results
    """

    def test_parse_response_with_markdown(self, llm_fixer):
        """Test parsing response with markdown code blocks."""
        response = {
            'response': '```python\ndef test():\n    """Test."""\n    pass\n```'
        }

        code = llm_fixer._parse_response(response)

        assert 'def test():' in code
        assert '"""Test."""' in code
        assert '```' not in code

    def test_parse_response_without_markdown(self, llm_fixer):
        """Test parsing response without markdown."""
        response = {
            'response': 'def test():\n    """Test."""\n    pass'
        }

        code = llm_fixer._parse_response(response)

        assert 'def test():' in code
        assert '"""Test."""' in code

    def test_parse_response_multiple_blocks(self, llm_fixer):
        """Test parsing response with multiple code blocks."""
        response = {
            'response': 'Here is the code:\n```python\ndef test1():\n    pass\n```\nAnd another:\n```python\ndef test2():\n    pass\n```'
        }

        code = llm_fixer._parse_response(response)

        # Should use first block
        assert 'def test1():' in code

    def test_parse_response_empty(self, llm_fixer):
        """Test parsing empty response."""
        response = {'response': ''}

        with pytest.raises(ResponseParseError, match="Empty response"):
            llm_fixer._parse_response(response)


class TestPostProcessing:
    """Test suite for post-processing (WF-4).

    DOCGEN:
    Purpose: Test AI output cleaning and post-processing
    Usage: pytest tests/test_llm_fixer.py::TestPostProcessing
    Context: Tests for _post_process method
    Dependencies: pytest, LLMFixer
    Returns: Test results
    """

    def test_post_process_removes_explanations(self, llm_fixer):
        """Test removal of AI explanations."""
        code = "Here's the fixed code:\ndef test():\n    pass"

        cleaned = llm_fixer._post_process(code)

        assert "Here's the fixed code:" not in cleaned
        assert 'def test():' in cleaned

    def test_post_process_removes_markdown(self, llm_fixer):
        """Test removal of markdown artifacts."""
        code = "```python\ndef test():\n    pass\n```"

        cleaned = llm_fixer._post_process(code)

        assert '```' not in cleaned
        assert 'def test():' in cleaned

    def test_post_process_cleans_whitespace(self, llm_fixer):
        """Test whitespace cleaning."""
        code = "\n\n\ndef test():\n    pass\n\n\n\n"

        cleaned = llm_fixer._post_process(code)

        # Should remove excessive blank lines
        assert not cleaned.startswith('\n\n\n')
        assert 'def test():' in cleaned

    def test_post_process_ensures_trailing_newline(self, llm_fixer):
        """Test ensures single trailing newline."""
        code = "def test():\n    pass"

        cleaned = llm_fixer._post_process(code)

        assert cleaned.endswith('\n')
        assert not cleaned.endswith('\n\n')


class TestConflictDetection:
    """Test suite for conflict marker detection.

    DOCGEN:
    Purpose: Test detection of Git conflict markers in AI output
    Usage: pytest tests/test_llm_fixer.py::TestConflictDetection
    Context: Tests for _detect_conflict_markers method
    Dependencies: pytest, LLMFixer
    Returns: Test results
    """

    def test_detect_conflict_markers_present(self, llm_fixer):
        """Test detection when conflict markers present."""
        code = "def test():\n<<<<<<< HEAD\n    pass\n=======\n    return None\n>>>>>>> branch"

        result = llm_fixer._detect_conflict_markers(code)

        assert result is True

    def test_detect_conflict_markers_absent(self, llm_fixer):
        """Test detection when no conflict markers."""
        code = "def test():\n    pass"

        result = llm_fixer._detect_conflict_markers(code)

        assert result is False

    def test_detect_conflict_markers_head(self, llm_fixer):
        """Test detection of HEAD marker."""
        code = "<<<<<<< HEAD\ndef test():\n    pass"

        result = llm_fixer._detect_conflict_markers(code)

        assert result is True


class TestGenerateFix:
    """Test suite for main fix generation method.

    DOCGEN:
    Purpose: Test end-to-end fix generation workflow
    Usage: pytest tests/test_llm_fixer.py::TestGenerateFix
    Context: Integration tests for generate_fix method
    Dependencies: pytest, all LLMFixer methods
    Returns: Test results
    """

    @patch.object(LLMFixer, '_ensure_model_loaded')
    @patch.object(LLMFixer, '_call_ollama_api')
    @patch('pathlib.Path.read_text')
    def test_generate_fix_success(self, mock_read, mock_api, mock_ensure, llm_fixer):
        """Test successful fix generation."""
        mock_read.return_value = "def test(): pass"
        mock_api.return_value = {
            'response': '```python\ndef test():\n    """Test function."""\n    pass\n```'
        }

        result = llm_fixer.generate_fix(
            file_path=Path('test.py'),
            violation='missing docstring',
            severity=3
        )

        assert 'def test():' in result
        assert '"""Test function."""' in result
        mock_ensure.assert_called_once()

    @patch.object(LLMFixer, '_ensure_model_loaded')
    @patch.object(LLMFixer, '_call_ollama_api')
    @patch('pathlib.Path.read_text')
    def test_generate_fix_with_model_override(self, mock_read, mock_api, mock_ensure, llm_fixer):
        """Test fix generation with custom model."""
        mock_read.return_value = "def test(): pass"
        mock_api.return_value = {'response': 'def test():\n    """Test."""\n    pass'}

        llm_fixer.generate_fix(
            file_path=Path('test.py'),
            violation='missing docstring',
            severity=3,
            model_override='custom:model'
        )

        # Should use custom model
        mock_ensure.assert_called_once_with('custom:model')

    @patch.object(LLMFixer, '_ensure_model_loaded')
    @patch.object(LLMFixer, '_call_ollama_api')
    @patch('pathlib.Path.read_text')
    def test_generate_fix_conflict_markers(self, mock_read, mock_api, mock_ensure, llm_fixer):
        """Test fix generation rejects conflict markers."""
        mock_read.return_value = "def test(): pass"
        mock_api.return_value = {
            'response': 'def test():\n<<<<<<< HEAD\n    pass\n=======\n    return None\n>>>>>>>'
        }

        with pytest.raises(ResponseParseError, match="conflict markers"):
            llm_fixer.generate_fix(
                file_path=Path('test.py'),
                violation='missing docstring',
                severity=3
            )

    @patch('pathlib.Path.read_text')
    def test_generate_fix_file_read_error(self, mock_read, llm_fixer):
        """Test fix generation handles file read errors."""
        mock_read.side_effect = IOError("Cannot read file")

        with pytest.raises(LLMError, match="Failed to read file"):
            llm_fixer.generate_fix(
                file_path=Path('test.py'),
                violation='missing docstring',
                severity=3
            )


class TestDiagnosticMethods:
    """Test suite for diagnostic methods.

    DOCGEN:
    Purpose: Test diagnostic and info methods
    Usage: pytest tests/test_llm_fixer.py::TestDiagnosticMethods
    Context: Tests for get_model_info, list_available_models, get_gpu_info
    Dependencies: pytest, requests mock
    Returns: Test results
    """

    @patch('src.llm_fixer.requests.post')
    def test_get_model_info_success(self, mock_post, llm_fixer):
        """Test getting model info."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'name': 'qwen2.5-coder:7b',
            'size': 4000000000
        }
        mock_post.return_value = mock_response

        info = llm_fixer.get_model_info('qwen2.5-coder:7b')

        assert info is not None
        assert info['name'] == 'qwen2.5-coder:7b'

    @patch('src.llm_fixer.requests.post')
    def test_get_model_info_error(self, mock_post, llm_fixer):
        """Test getting model info with error."""
        mock_post.side_effect = Exception("API error")

        info = llm_fixer.get_model_info('qwen2.5-coder:7b')

        assert info is None

    @patch('src.llm_fixer.requests.get')
    def test_list_available_models(self, mock_get, llm_fixer):
        """Test listing available models."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'models': [
                {'name': 'qwen2.5-coder:7b'},
                {'name': 'deepseek-coder-v2:16b'}
            ]
        }
        mock_get.return_value = mock_response

        models = llm_fixer.list_available_models()

        assert len(models) == 2
        assert 'qwen2.5-coder:7b' in models

    def test_get_gpu_info(self, llm_fixer):
        """Test getting GPU information."""
        info = llm_fixer.get_gpu_info()

        assert 'gpu_available' in info
        assert 'gpu_enabled' in info
        assert 'device' in info


class TestExceptions:
    """Test suite for custom exceptions.

    DOCGEN:
    Purpose: Test custom exception classes
    Usage: pytest tests/test_llm_fixer.py::TestExceptions
    Context: Tests for LLMError, ModelNotFoundError, ResponseParseError
    Dependencies: pytest
    Returns: Test results
    """

    def test_ollama_error(self):
        """Test LLMError exception."""
        error = LLMError("Test error")
        assert str(error) == "Test error"
        assert isinstance(error, Exception)

    def test_model_not_found_error(self):
        """Test ModelNotFoundError exception."""
        error = ModelNotFoundError("Model not found")
        assert str(error) == "Model not found"
        assert isinstance(error, LLMError)

    def test_response_parse_error(self):
        """Test ResponseParseError exception."""
        error = ResponseParseError("Parse failed")
        assert str(error) == "Parse failed"
        assert isinstance(error, LLMError)
