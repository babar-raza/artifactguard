"""LLM integration for AI-powered code fixes with GPU acceleration.

Provides intelligent code fixing using LLM models (Ollama, etc.) with automatic GPU detection,
model management, and robust response parsing.

DOCGEN:
Purpose: Interface to LLM providers for AI-powered code generation and fixes
Usage: fixer = LLMFixer(config); fix = fixer.generate_fix(file_path, violation, context)
Context: Core AI integration layer that bridges validation violations to LLM fixes
Dependencies: requests, pathlib, json, re, gpu_detector, context_extractor
Returns: LLMFixer instance with GPU-accelerated code fix generation
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

try:
    import requests
except ImportError:
    requests = None

from src.utils.gpu_detector import get_gpu_detector
from src.context_extractor import ContextExtractor
from src.fix_tracker import FixTracker, FixOutcome
from src.prompt_templates import PromptTemplateManager

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Base exception for LLM-related errors.

    DOCGEN:
    Purpose: Custom exception for LLM API and model errors
    Usage: raise LLMError("Model not available")
    Context: Used throughout LLMFixer for error handling
    Dependencies: Exception base class
    Returns: Exception instance with error message
    """
    pass


class ModelNotFoundError(LLMError):
    """Exception raised when LLM model is not found.

    DOCGEN:
    Purpose: Specific exception for missing model errors
    Usage: raise ModelNotFoundError("qwen2.5-coder:7b not found")
    Context: Triggered when auto-pull fails or is disabled
    Dependencies: LLMError
    Returns: Exception instance with model name
    """
    pass


class ResponseParseError(LLMError):
    """Exception raised when AI response cannot be parsed.

    DOCGEN:
    Purpose: Specific exception for response parsing failures
    Usage: raise ResponseParseError("Invalid response format")
    Context: Triggered when LLM output doesn't match expected format
    Dependencies: LLMError
    Returns: Exception instance with parsing details
    """
    pass


class LLMFixer:
    """AI-powered code fixer using LLM providers with GPU acceleration.

    DOCGEN:
    Purpose: Main interface for generating AI-powered code fixes using LLM
    Usage: fixer = LLMFixer(config); fixed_code = fixer.generate_fix(file_path, violation, context)
    Context: Central component for AI integration in auto-fix pipeline
    Dependencies: requests, gpu_detector, context_extractor, prompt templates
    Returns: LLMFixer instance with fix generation capabilities

    Features:
    - GPU acceleration with automatic detection
    - Lazy model loading (pull on first use)
    - Model caching and management
    - Robust response parsing with conflict detection
    - Post-processing for clean AI output
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize Ollama fixer with configuration.

        DOCGEN:
        Purpose: Initialize LLMFixer with config, GPU detection, and API setup
        Usage: fixer = LLMFixer(config_dict)
        Context: Called once at system startup to prepare AI fix capabilities
        Dependencies: requests, gpu_detector, config dict
        Returns: None (initializes instance state)

        Args:
            config: Configuration dictionary with Ollama settings
        """
        if requests is None:
            raise ImportError("requests library is required for LLMFixer. Install with: pip install requests")

        self.config = config
        self.ollama_config = config.get('ollama', {})
        self.models_config = config.get('models', {})

        # Ollama API endpoint
        self.api_base_url = self.ollama_config.get('api_base_url', 'http://localhost:11434')
        self.api_timeout = self.ollama_config.get('timeout', 120)

        # GPU detection
        self.gpu_detector = get_gpu_detector()
        self.use_gpu = self.gpu_detector.should_use_gpu(config)

        logger.info(f"LLMFixer initialized (GPU: {self.use_gpu})")

        # Model cache tracking
        self._loaded_models = set()

        # Context extractor for file analysis
        self.context_extractor = ContextExtractor()

        # Load prompt templates
        self._load_prompts()

        # Initialize fix tracker for learning
        tracker_path = Path(
            config.get('learning', {}).get(
                'tracker_db',
                '~/.autofix/fix_outcomes.jsonl'
            )
        ).expanduser()
        self.fix_tracker = FixTracker(tracker_path)

        # Initialize prompt template manager with Thompson sampling
        self.prompt_manager = PromptTemplateManager(
            fix_tracker=self.fix_tracker,
            exploration_weight=config.get('learning', {}).get('exploration_weight', 1.0)
        )

        # Track last used template for recording outcome
        self._last_template_name: Optional[str] = None
        self._last_fix_start_time: float = 0.0

    def _load_prompts(self) -> None:
        """Load prompt templates from files.

        DOCGEN:
        Purpose: Load prompt templates from src/prompts/ directory
        Usage: Called during initialization to cache prompt templates
        Context: Internal method for loading and caching template files
        Dependencies: pathlib.Path, src/prompts/ directory
        Returns: None (stores templates in instance variables)
        """
        prompts_dir = Path(__file__).parent / 'prompts'

        self.prompts = {}

        # Load each prompt template
        prompt_files = {
            'formatting': 'formatting_fix.txt',
            'test_generation': 'test_generation.txt',
            'logic': 'logic_fix.txt'
        }

        for prompt_type, filename in prompt_files.items():
            prompt_path = prompts_dir / filename
            try:
                if prompt_path.exists():
                    self.prompts[prompt_type] = prompt_path.read_text(encoding='utf-8')
                    logger.debug(f"Loaded prompt template: {prompt_type}")
                else:
                    logger.warning(f"Prompt template not found: {prompt_path}")
                    self.prompts[prompt_type] = self._get_default_prompt(prompt_type)
            except Exception as e:
                logger.error(f"Failed to load prompt {prompt_type}: {e}")
                self.prompts[prompt_type] = self._get_default_prompt(prompt_type)

    def _get_default_prompt(self, prompt_type: str) -> str:
        """Get default prompt template if file not found.

        DOCGEN:
        Purpose: Provide fallback prompt template when file is missing
        Usage: prompt = self._get_default_prompt('formatting')
        Context: Fallback mechanism for missing prompt files
        Dependencies: None
        Returns: String with default prompt template

        Args:
            prompt_type: Type of prompt ('formatting', 'test_generation', 'logic')

        Returns:
            Default prompt template string
        """
        defaults = {
            'formatting': "Fix the following code:\n\n{file_content}\n\nViolation: {violation}",
            'test_generation': "Generate tests for:\n\n{file_content}\n\nViolation: {violation}",
            'logic': "Fix the logic error:\n\n{file_content}\n\nViolation: {violation}"
        }
        return defaults.get(prompt_type, "Fix the code:\n\n{file_content}")

    def generate_fix(
        self,
        file_path: Path,
        violation: str,
        severity: int,
        model_override: Optional[str] = None
    ) -> str:
        """Generate AI-powered fix for code violation.

        DOCGEN:
        Purpose: Main entry point for generating AI-powered code fixes
        Usage: fixed_code = fixer.generate_fix(Path("src/utils.py"), "missing docstring", 3)
        Context: Called by fix pipeline to generate fixes for violations
        Dependencies: All other methods, Ollama API
        Returns: String containing fixed code ready for application

        This is the main entry point for fix generation. It orchestrates:
        1. Context extraction
        2. Prompt building
        3. Model selection and loading
        4. API call to Ollama
        5. Response parsing
        6. Post-processing

        Args:
            file_path: Path to file with violation
            violation: Description of violation to fix
            severity: Severity level (1-6) for model selection
            model_override: Optional model name to use instead of default

        Returns:
            Fixed code as string

        Raises:
            LLMError: If fix generation fails
            ModelNotFoundError: If model not available
            ResponseParseError: If response cannot be parsed
        """
        logger.info(f"Generating fix for {file_path.name} (SEV-{severity})")

        # Start timing for learning
        self._last_fix_start_time = time.time()

        # Extract context
        context = self.context_extractor.extract_context(file_path)

        # Read file content
        try:
            file_content = file_path.read_text(encoding='utf-8')
        except Exception as e:
            raise LLMError(f"Failed to read file {file_path}: {e}")

        # Select model
        model = model_override or self._select_model_for_severity(severity)

        # Ensure model is loaded
        self._ensure_model_loaded(model)

        # Select prompt template via Thompson sampling (learning)
        violation_type = self._classify_violation_type(violation)
        template_name, template = self.prompt_manager.select_and_get(
            violation_type=violation_type,
            model=model,
            use_exploration=True
        )
        self._last_template_name = template_name
        logger.debug(f"Selected template '{template_name}' via Thompson sampling")

        # Build prompt using selected template
        prompt = self._build_prompt_from_template(
            template=template,
            file_path=file_path,
            file_content=file_content,
            violation=violation,
            violation_type=violation_type,
            severity=severity,
            context=context
        )

        # Call Ollama API
        response = self._call_ollama_api(model, prompt)

        # Parse response
        fixed_code = self._parse_response(response)

        # Post-process
        fixed_code = self._post_process(fixed_code)

        # Detect conflict markers
        if self._detect_conflict_markers(fixed_code):
            raise ResponseParseError("AI response contains conflict markers (<<<, >>>)")

        logger.info(f"Successfully generated fix for {file_path.name}")
        return fixed_code

    def _select_model_for_severity(self, severity: int) -> str:
        """Select appropriate Ollama model based on severity level.

        DOCGEN:
        Purpose: Map severity level to appropriate model size/capability
        Usage: model = self._select_model_for_severity(3)
        Context: Model selection logic based on fix complexity
        Dependencies: config dict with models section
        Returns: String model name for Ollama

        Severity mapping:
        - SEV-3 (docstrings): Fast model (qwen2.5-coder:7b)
        - SEV-4 (tests): Powerful model (deepseek-coder-v2:16b)
        - SEV-5 (logic): Medium model (qwen2.5-coder:14b)

        Args:
            severity: Severity level (1-6)

        Returns:
            Model name string
        """
        if severity == 3:
            # SEV-3: Documentation (fast model)
            return self.models_config.get('docstrings', {}).get('model', 'qwen2.5-coder:7b')
        elif severity == 4:
            # SEV-4: Tests (powerful model)
            return self.models_config.get('tests', {}).get('model', 'deepseek-coder-v2:16b')
        elif severity == 5:
            # SEV-5: Logic (medium model)
            return self.models_config.get('logic', {}).get('model', 'qwen2.5-coder:14b')
        else:
            # Default: Fast model
            return 'qwen2.5-coder:7b'

    def _build_prompt(
        self,
        severity: int,
        file_path: Path,
        file_content: str,
        violation: str,
        context: Any
    ) -> str:
        """Build prompt for Ollama with context.

        DOCGEN:
        Purpose: Construct comprehensive prompt with file context and violation details
        Usage: prompt = self._build_prompt(3, file_path, content, violation, context)
        Context: Prompt engineering for optimal AI fix generation
        Dependencies: context_extractor, prompt templates
        Returns: String prompt ready for Ollama API

        Constructs prompt by:
        1. Selecting appropriate template based on severity
        2. Formatting context from ContextExtractor
        3. Including violation details
        4. Adding file content

        Args:
            severity: Severity level for template selection
            file_path: Path to file being fixed
            file_content: Current file content
            violation: Violation description
            context: FileContext from ContextExtractor

        Returns:
            Formatted prompt string
        """
        # Select prompt template based on severity
        if severity == 3:
            template = self.prompts.get('formatting', '')
        elif severity == 4:
            template = self.prompts.get('test_generation', '')
        elif severity == 5:
            template = self.prompts.get('logic', '')
        else:
            template = self.prompts.get('formatting', '')

        # Format context
        context_str = self.context_extractor.format_context_for_llm(context)

        # Build prompt
        prompt = template.format(
            context=context_str,
            file_content=file_content,
            violation=violation,
            error_details="",  # Can be enhanced later
            existing_tests=""  # Can be enhanced later
        )

        return prompt

    def _call_ollama_api(self, model: str, prompt: str) -> Dict[str, Any]:
        """Make HTTP request to Ollama API.

        DOCGEN:
        Purpose: Execute HTTP POST request to Ollama generate endpoint
        Usage: response = self._call_ollama_api("qwen2.5-coder:7b", prompt_text)
        Context: Low-level API communication with error handling and retries
        Dependencies: requests library, Ollama server
        Returns: Dictionary with response data including generated text

        Makes POST request to /api/generate endpoint with:
        - Model name
        - Prompt text
        - Generation parameters (temperature, max_tokens)
        - Stream=false for complete response

        Args:
            model: Model name to use
            prompt: Prompt text

        Returns:
            Response dictionary from Ollama

        Raises:
            LLMError: If API call fails
        """
        url = f"{self.api_base_url}/api/generate"

        # Build request payload
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.3,
                "num_predict": 4096,
            }
        }

        # Add GPU configuration if available
        if self.use_gpu:
            payload["options"]["num_gpu"] = 1

        logger.debug(f"Calling Ollama API with model: {model}")

        try:
            response = requests.post(
                url,
                json=payload,
                timeout=self.api_timeout
            )
            response.raise_for_status()

            data = response.json()
            logger.debug(f"Ollama API call successful (model: {model})")

            return data

        except requests.exceptions.Timeout:
            raise LLMError(f"Ollama API timeout after {self.api_timeout}s")
        except requests.exceptions.ConnectionError:
            raise LLMError(f"Cannot connect to Ollama at {self.api_base_url}")
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                raise ModelNotFoundError(f"Model {model} not found in Ollama")
            raise LLMError(f"Ollama API error: {e}")
        except Exception as e:
            raise LLMError(f"Unexpected error calling Ollama: {e}")

    def _ensure_model_loaded(self, model: str) -> None:
        """Ensure Ollama model is available (pull if needed).

        DOCGEN:
        Purpose: Lazy load Ollama model by pulling if not available
        Usage: self._ensure_model_loaded("qwen2.5-coder:7b")
        Context: Model management with auto-pull for slim Docker images
        Dependencies: Ollama API, requests
        Returns: None (pulls model if needed, raises on failure)

        Implements lazy loading strategy:
        1. Check if model already loaded (cache)
        2. Check if model exists in Ollama
        3. Auto-pull if missing and auto_pull_on_demand=true
        4. Cache model as loaded

        Args:
            model: Model name to ensure is loaded

        Raises:
            ModelNotFoundError: If model not available and auto-pull disabled
        """
        # Check cache first
        if model in self._loaded_models:
            logger.debug(f"Model {model} already loaded (cached)")
            return

        # Check if model exists
        if self._check_model_exists(model):
            logger.info(f"Model {model} is available")
            self._loaded_models.add(model)
            return

        # Model not found - try to pull if auto_pull enabled
        auto_pull = self.ollama_config.get('auto_pull_on_demand', True)

        if not auto_pull:
            raise ModelNotFoundError(
                f"Model {model} not found and auto_pull_on_demand is disabled"
            )

        # Pull model
        logger.info(f"Pulling model {model} (this may take a few minutes)...")
        self._pull_model(model)
        self._loaded_models.add(model)
        logger.info(f"Model {model} successfully pulled and loaded")

    def _check_model_exists(self, model: str) -> bool:
        """Check if model exists in Ollama.

        DOCGEN:
        Purpose: Verify if model is available in local Ollama instance
        Usage: exists = self._check_model_exists("qwen2.5-coder:7b")
        Context: Model availability check before generation
        Dependencies: Ollama API /api/tags endpoint
        Returns: True if model exists, False otherwise

        Makes GET request to /api/tags to list available models.

        Args:
            model: Model name to check

        Returns:
            True if model exists, False otherwise
        """
        try:
            url = f"{self.api_base_url}/api/tags"
            response = requests.get(url, timeout=10)
            response.raise_for_status()

            data = response.json()
            models = data.get('models', [])

            # Check if model in list
            for m in models:
                if m.get('name') == model:
                    return True

            return False

        except Exception as e:
            logger.warning(f"Failed to check model existence: {e}")
            return False

    def _pull_model(self, model: str) -> None:
        """Pull model from Ollama registry.

        DOCGEN:
        Purpose: Download and install Ollama model from registry
        Usage: self._pull_model("qwen2.5-coder:7b")
        Context: Model installation for lazy loading strategy
        Dependencies: Ollama API /api/pull endpoint
        Returns: None (blocks until pull complete or timeout)

        Makes POST request to /api/pull with streaming response
        to monitor pull progress.

        Args:
            model: Model name to pull

        Raises:
            ModelNotFoundError: If model doesn't exist in registry
            LLMError: If pull fails
        """
        url = f"{self.api_base_url}/api/pull"

        payload = {
            "name": model,
            "stream": True
        }

        try:
            # Use longer timeout for model pulling
            pull_timeout = 600  # 10 minutes

            response = requests.post(
                url,
                json=payload,
                stream=True,
                timeout=pull_timeout
            )
            response.raise_for_status()

            # Monitor pull progress
            for line in response.iter_lines():
                if line:
                    data = json.loads(line)
                    status = data.get('status', '')

                    if 'error' in data:
                        raise ModelNotFoundError(f"Failed to pull model: {data['error']}")

                    # Log progress
                    if status:
                        logger.debug(f"Pull progress: {status}")

            logger.info(f"Model {model} pulled successfully")

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                raise ModelNotFoundError(f"Model {model} not found in registry")
            raise LLMError(f"Failed to pull model: {e}")
        except requests.exceptions.Timeout:
            raise LLMError(f"Model pull timeout after {pull_timeout}s")
        except Exception as e:
            raise LLMError(f"Failed to pull model: {e}")

    def _parse_response(self, response: Dict[str, Any]) -> str:
        """Extract code from Ollama API response.

        DOCGEN:
        Purpose: Parse Ollama response and extract generated code
        Usage: code = self._parse_response(api_response)
        Context: Response parsing with markdown code block handling
        Dependencies: json, re for pattern matching
        Returns: Extracted code string

        Handles multiple response formats:
        1. Direct code (no markdown)
        2. Markdown code blocks (```python...```)
        3. Multiple code blocks (takes first)

        Args:
            response: Response dictionary from Ollama API

        Returns:
            Extracted code as string

        Raises:
            ResponseParseError: If response cannot be parsed
        """
        try:
            # Get response text
            response_text = response.get('response', '')

            if not response_text:
                raise ResponseParseError("Empty response from Ollama")

            # Try to extract code from markdown blocks
            code_blocks = re.findall(r'```(?:python)?\n(.*?)```', response_text, re.DOTALL)

            if code_blocks:
                # Use first code block
                code = code_blocks[0].strip()
                logger.debug("Extracted code from markdown block")
                return code

            # No markdown blocks - assume entire response is code
            logger.debug("No markdown blocks found, using entire response")
            return response_text.strip()

        except Exception as e:
            raise ResponseParseError(f"Failed to parse response: {e}")

    def _post_process(self, code: str) -> str:
        """Clean up AI-generated code (WF-4).

        DOCGEN:
        Purpose: Post-process AI output to remove artifacts and clean formatting
        Usage: clean_code = self._post_process(raw_code)
        Context: WF-4 implementation for cleaning AI output
        Dependencies: re for pattern matching
        Returns: Cleaned code string

        Post-processing steps:
        1. Remove common AI artifacts (explanations, notes)
        2. Strip leading/trailing whitespace
        3. Ensure single trailing newline
        4. Remove duplicate blank lines
        5. Clean up common formatting issues

        Args:
            code: Raw code from AI

        Returns:
            Cleaned code string
        """
        # Remove common AI explanation patterns
        patterns_to_remove = [
            r'^Here\'s the fixed code:.*?\n',
            r'^Here is the.*?:.*?\n',
            r'^I\'ve (?:fixed|added|updated).*?\n',
            r'^The (?:fixed|updated).*?:.*?\n',
        ]

        for pattern in patterns_to_remove:
            code = re.sub(pattern, '', code, flags=re.IGNORECASE | re.MULTILINE)

        # Remove any remaining markdown artifacts
        code = re.sub(r'^```(?:python)?\n?', '', code)
        code = re.sub(r'\n?```$', '', code)

        # Clean up whitespace
        code = code.strip()

        # Remove excessive blank lines (more than 2 consecutive)
        code = re.sub(r'\n{3,}', '\n\n', code)

        # Ensure single trailing newline
        if code and not code.endswith('\n'):
            code += '\n'

        return code

    def _detect_conflict_markers(self, code: str) -> bool:
        """Check for Git conflict markers in code.

        DOCGEN:
        Purpose: Detect Git-style conflict markers that indicate parsing issues
        Usage: has_conflicts = self._detect_conflict_markers(code_text)
        Context: Safety check to prevent applying malformed AI output
        Dependencies: re for pattern matching
        Returns: True if conflict markers detected, False otherwise

        Checks for patterns like:
        - <<<<<<< HEAD
        - =======
        - >>>>>>> branch

        These indicate the AI included diff-style markers instead
        of clean code.

        Args:
            code: Code to check

        Returns:
            True if conflict markers found, False otherwise
        """
        conflict_patterns = [
            r'^<{7}\s',  # <<<<<<<
            r'^={7}\s',  # =======
            r'^>{7}\s',  # >>>>>>>
        ]

        for pattern in conflict_patterns:
            if re.search(pattern, code, re.MULTILINE):
                logger.warning("Detected conflict markers in AI output")
                return True

        return False

    def get_model_info(self, model: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific model.

        DOCGEN:
        Purpose: Retrieve model metadata from Ollama
        Usage: info = fixer.get_model_info("qwen2.5-coder:7b")
        Context: Diagnostic method for model inspection
        Dependencies: Ollama API /api/show endpoint
        Returns: Dictionary with model info or None if not found

        Args:
            model: Model name

        Returns:
            Model info dictionary or None
        """
        try:
            url = f"{self.api_base_url}/api/show"
            response = requests.post(
                url,
                json={"name": model},
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.warning(f"Failed to get model info: {e}")
            return None

    def list_available_models(self) -> list:
        """List all available models in Ollama.

        DOCGEN:
        Purpose: Get list of all installed Ollama models
        Usage: models = fixer.list_available_models()
        Context: Diagnostic method for model management
        Dependencies: Ollama API /api/tags endpoint
        Returns: List of model name strings

        Returns:
            List of model names
        """
        try:
            url = f"{self.api_base_url}/api/tags"
            response = requests.get(url, timeout=10)
            response.raise_for_status()

            data = response.json()
            models = data.get('models', [])

            return [m.get('name') for m in models]

        except Exception as e:
            logger.warning(f"Failed to list models: {e}")
            return []

    def get_gpu_info(self) -> Dict[str, Any]:
        """Get GPU information and status.

        DOCGEN:
        Purpose: Return GPU detection results and status
        Usage: gpu_info = fixer.get_gpu_info()
        Context: Diagnostic method for GPU configuration
        Dependencies: gpu_detector
        Returns: Dictionary with GPU status and capabilities

        Returns:
            Dictionary with GPU info
        """
        return {
            'gpu_available': self.gpu_detector.is_available(),
            'gpu_enabled': self.use_gpu,
            'device': self.gpu_detector.get_device(),
            'gpu_info': self.gpu_detector.get_info()
        }

    def _classify_violation_type(self, violation: str) -> str:
        """Classify violation into a category for learning.

        DOCGEN:LLM-FIRST
        Purpose: Map violation description to category for Thompson sampling
        Usage: vtype = self._classify_violation_type("missing docstring")
        Context: Used to group violations for learning statistics
        Dependencies: None
        Returns: String category name

        Args:
            violation: Violation description text

        Returns:
            Category string (formatting, docstring, imports, tests, logic, other)
        """
        violation_lower = violation.lower()

        # Formatting violations
        if any(x in violation_lower for x in ['format', 'indent', 'whitespace', 'line length', 'blank']):
            return 'formatting'

        # Docstring violations
        if any(x in violation_lower for x in ['docstring', 'documentation', 'missing doc', 'docgen']):
            return 'docstring'

        # Import violations
        if any(x in violation_lower for x in ['import', 'unused import', 'module']):
            return 'imports'

        # Test violations
        if any(x in violation_lower for x in ['test', 'assert', 'coverage']):
            return 'tests'

        # Type hint violations
        if any(x in violation_lower for x in ['type hint', 'type:', 'annotation', 'mypy']):
            return 'type_hints'

        # Logic/code issues
        if any(x in violation_lower for x in ['error', 'bug', 'logic', 'undefined', 'exception']):
            return 'logic'

        return 'other'

    def _build_prompt_from_template(
        self,
        template: str,
        file_path: Path,
        file_content: str,
        violation: str,
        violation_type: str,
        severity: int,
        context: Any
    ) -> str:
        """Build prompt using selected template.

        DOCGEN:LLM-FIRST
        Purpose: Format selected template with context and violation details
        Usage: prompt = self._build_prompt_from_template(template, ...)
        Context: Called during fix generation to construct LLM prompt
        Dependencies: context_extractor
        Returns: Formatted prompt string

        Args:
            template: Template string with placeholders
            file_path: Path to file being fixed
            file_content: Current file content
            violation: Violation description
            violation_type: Classified violation type
            severity: Severity level
            context: FileContext from ContextExtractor

        Returns:
            Formatted prompt string
        """
        # Format context for LLM
        context_str = self.context_extractor.format_context_for_llm(context) if context else ""

        # Extract context parts for detailed templates
        imports_str = ""
        classes_str = ""
        functions_str = ""

        if hasattr(context, 'imports'):
            imports_str = ', '.join(context.imports) if context.imports else "None"
        if hasattr(context, 'classes'):
            # Classes are List[Dict] with 'name' key
            classes_str = ', '.join(c.get('name', str(c)) if isinstance(c, dict) else str(c) for c in context.classes) if context.classes else "None"
        if hasattr(context, 'functions'):
            # Functions are List[Dict] with 'name' key
            functions_str = ', '.join(f.get('name', str(f)) if isinstance(f, dict) else str(f) for f in context.functions) if context.functions else "None"

        # Safe template formatting
        try:
            return template.format(
                file_path=str(file_path),
                code=file_content,
                file_content=file_content,
                violation=violation,
                violation_description=violation,
                violation_type=violation_type,
                severity=severity,
                context=context_str,
                imports=imports_str,
                classes=classes_str,
                functions=functions_str
            )
        except KeyError as e:
            logger.warning(f"Template formatting error for key {e}, using fallback")
            # Fallback: use default prompt format
            return f"Fix the following violation in the code:\n\nViolation: {violation}\n\n```python\n{file_content}\n```"

    def record_outcome(
        self,
        file_path: Path,
        violation: str,
        model: str,
        confidence: float,
        success: bool,
        reason: str = "",
        patch_size_lines: int = 0
    ) -> None:
        """Record fix outcome for learning.

        DOCGEN:LLM-FIRST
        Purpose: Record fix attempt outcome to persistent storage for learning
        Usage: fixer.record_outcome(path, violation, model, 0.95, True)
        Context: Called after fix validation (patch guard + tests) to record result
        Dependencies: FixTracker, FixOutcome
        Returns: None (writes to fix tracker database)

        Args:
            file_path: Path to file that was fixed
            violation: Violation that was addressed
            model: Model name used
            confidence: Confidence score of the fix
            success: Whether fix passed validation
            reason: Reason for failure if unsuccessful
            patch_size_lines: Number of lines changed
        """
        # Calculate fix duration
        duration_ms = int((time.time() - self._last_fix_start_time) * 1000) if self._last_fix_start_time else 0

        # Get violation type
        violation_type = self._classify_violation_type(violation)

        # Get template name used
        template_name = self._last_template_name or 'unknown'

        # Create outcome record
        outcome = FixOutcome(
            timestamp=time.time(),
            file_path=str(file_path),
            violation_type=violation_type,
            severity=self._get_severity_from_violation(violation),
            model=model,
            prompt_template=template_name,
            confidence_score=confidence,
            success=success,
            rollback_reason=reason,
            fix_duration_ms=duration_ms,
            patch_size_lines=patch_size_lines
        )

        # Record to tracker
        self.fix_tracker.record_fix(outcome)
        logger.debug(f"Recorded fix outcome: success={success}, template={template_name}")

    def _get_severity_from_violation(self, violation: str) -> int:
        """Get severity level from violation text.

        DOCGEN:LLM-FIRST
        Purpose: Estimate severity from violation description
        Usage: sev = self._get_severity_from_violation("missing docstring")
        Context: Used when recording fix outcome without explicit severity
        Dependencies: None
        Returns: Integer severity level (1-6)

        Args:
            violation: Violation description

        Returns:
            Severity level (1=critical to 6=info)
        """
        violation_lower = violation.lower()

        # Security issues (SEV-1)
        if any(x in violation_lower for x in ['security', 'vulnerability', 'injection', 'xss']):
            return 1

        # Breaking changes (SEV-2)
        if any(x in violation_lower for x in ['error', 'exception', 'crash', 'undefined']):
            return 2

        # Missing docs (SEV-3)
        if any(x in violation_lower for x in ['docstring', 'documentation', 'docgen']):
            return 3

        # Missing tests (SEV-4)
        if any(x in violation_lower for x in ['test', 'coverage']):
            return 4

        # Logic issues (SEV-5)
        if any(x in violation_lower for x in ['logic', 'bug', 'type']):
            return 5

        # Formatting (SEV-6)
        return 6

    def get_learning_statistics(self) -> Dict[str, Any]:
        """Get learning statistics from fix tracker.

        DOCGEN:LLM-FIRST
        Purpose: Get aggregate learning statistics for dashboard/reporting
        Usage: stats = fixer.get_learning_statistics()
        Context: Diagnostic method for monitoring learning performance
        Dependencies: FixTracker, PromptTemplateManager
        Returns: Dictionary with learning statistics

        Returns:
            Dictionary with fix tracker and template manager stats
        """
        return {
            'fix_tracker': self.fix_tracker.get_statistics(),
            'template_manager': self.prompt_manager.get_template_stats(),
            'recent_selections': self.prompt_manager.get_selection_history(10)
        }
