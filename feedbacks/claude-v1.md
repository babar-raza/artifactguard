Let me first read through your plan to understand the current architecture, then I'll provide a thorough analysis addressing all four gaps you've identified.Let me see more sections to understand the current architecture and integration points:Now I have a comprehensive understanding of your plan. This is a well-thought-out system with solid safety mechanisms and architectural decisions. Let me address all four gaps you've identified with concrete enhancement recommendations.

---

## Comprehensive Review: Four Critical Gaps

Your plan is production-ready for a single-user, file-watcher-based system. However, to make it company-wide and tool-agnostic, you need significant architectural enhancements. Here's my detailed analysis:

---

### Gap 1: MCP Integration for External Tool Compatibility

**Current State**: TASKCARD-019 defines a VSCode companion extension that talks to the auto-fix daemon via HTTP REST endpoints. This works for a custom extension but won't integrate with Kilo Code, Claude Code, ChatGPT Codex, or Cursor.

**The Problem**: Modern AI coding assistants use the **Model Context Protocol (MCP)** standard for tool integration. Your HTTP API won't be discoverable by these tools.

**Recommended Enhancement**:

```yaml
# New Section: AD-11: MCP Server Integration

# Purpose: Expose auto-fix capabilities as MCP tools for universal compatibility

mcp:
  enabled: true
  transport: "stdio"  # stdio | sse | http
  server_name: "autofix-server"
  version: "1.0.0"
```

**New TASKCARD-023: MCP Server Implementation (6h)**

```python
# src/mcp_server.py
"""MCP Server for Auto-Fix System - Universal Tool Integration"""

from mcp.server import Server
from mcp.types import Tool, TextContent
from pydantic import BaseModel

class AutoFixMCPServer:
    """Exposes auto-fix as MCP tools for Claude Code, Kilo Code, etc."""
    
    def __init__(self, autofix_engine):
        self.server = Server("autofix-server")
        self.engine = autofix_engine
        self._register_tools()
    
    def _register_tools(self):
        # Tool 1: Validate file/project
        @self.server.tool("validate_file")
        async def validate_file(file_path: str) -> dict:
            """Run validation on a single file and return violations."""
            violations = self.engine.validate(file_path)
            return {"violations": violations, "count": len(violations)}
        
        # Tool 2: Auto-fix file
        @self.server.tool("fix_file")
        async def fix_file(file_path: str, violation_type: str = None) -> dict:
            """Auto-fix violations in a file."""
            result = self.engine.fix_file(file_path, violation_type)
            return {
                "success": result.success,
                "changes": result.changes,
                "confidence": result.confidence
            }
        
        # Tool 3: Get fix preview (dry-run)
        @self.server.tool("preview_fix")
        async def preview_fix(file_path: str) -> dict:
            """Preview proposed fixes without applying."""
            preview = self.engine.preview_fix(file_path)
            return {"diff": preview.diff, "confidence": preview.confidence}
        
        # Tool 4: Approve/reject pending fix
        @self.server.tool("review_fix")
        async def review_fix(fix_id: str, action: str) -> dict:
            """Approve or reject a pending fix. action: approve|reject"""
            return self.engine.review(fix_id, action)
        
        # Tool 5: Get status
        @self.server.tool("get_status")
        async def get_status() -> dict:
            """Get auto-fix system status (queue, recent fixes)."""
            return self.engine.get_status()
        
        # Tool 6: Undo last fix
        @self.server.tool("undo_fix")
        async def undo_fix(count: int = 1, file_path: str = None) -> dict:
            """Undo recent auto-fix changes."""
            return self.engine.undo(count, file_path)

# Entry point for MCP transport
async def main():
    from mcp.server.stdio import stdio_server
    server = AutoFixMCPServer(get_autofix_engine())
    async with stdio_server() as streams:
        await server.server.run(*streams)
```

**MCP Configuration for Different Tools**:

```json
// For Claude Code (~/.config/claude-code/mcp.json)
{
  "mcpServers": {
    "autofix": {
      "command": "python",
      "args": ["-m", "autofix.mcp_server"],
      "env": {
        "AUTOFIX_CONFIG": "~/.autofix/global.yaml"
      }
    }
  }
}

// For Kilo Code (similar pattern)
// For Cursor (MCP support coming)
```

**Benefits**:
- Works with Claude Code, Kilo Code, Cursor, and any MCP-compatible tool
- AI assistants can discover and use auto-fix capabilities automatically
- No custom extension needed for each tool

---

### Gap 2: Flexible LLM Provider Configuration

**Current State**: The plan hardcodes Ollama models with Claude API as optional fallback. Configuration is model-specific, not provider-agnostic.

**The Problem**: Team members have different setups—some have GPUs with Ollama, others use OpenAI API, some use your company model (OSS 5.1 with 128K context). The system must adapt.

**Recommended Enhancement**:

```yaml
# New Section: AD-12: LLM Provider Abstraction

# global.yaml - Enhanced LLM Configuration
llm:
  # Provider priority (fallback chain)
  providers:
    - name: "ollama"
      enabled: true
      priority: 1
      endpoint: "http://localhost:11434"
      models:
        default: "qwen2.5-coder:7b"
        large: "deepseek-coder-v2:16b"
      context_limit: 32768  # tokens
      
    - name: "openai"
      enabled: true
      priority: 2
      api_key_env: "OPENAI_API_KEY"
      models:
        default: "gpt-4o-mini"
        large: "gpt-4o"
      context_limit: 128000
      
    - name: "anthropic"
      enabled: true
      priority: 3
      api_key_env: "ANTHROPIC_API_KEY"
      models:
        default: "claude-sonnet-4-20250514"
        large: "claude-sonnet-4-20250514"
      context_limit: 200000
      
    - name: "company"
      enabled: true
      priority: 4
      endpoint: "https://ai.company.internal/v1"
      api_key_env: "COMPANY_AI_KEY"
      models:
        default: "oss-5.1"
      context_limit: 128000  # Your OSS 5.1 limit
      
  # Auto-selection rules
  selection:
    prefer_local: true          # Try local (Ollama) first
    fallback_on_error: true     # Try next provider if current fails
    context_aware: true         # Choose provider based on input size
    
  # Context handling for limited models
  context_strategy:
    truncation: "smart"         # smart | head | tail | middle
    preserve_sections:          # Always include these even when truncating
      - "function_signature"
      - "imports"
      - "violations"
    max_context_ratio: 0.7      # Use max 70% of context for input
```

**New TASKCARD-024: LLM Provider Abstraction Layer (4h)**

```python
# src/llm/provider_factory.py
"""LLM Provider Abstraction - Supports Ollama, OpenAI, Claude, Company API"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional
from dataclasses import dataclass

@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    tokens_used: int
    latency_ms: float

class BaseLLMProvider(ABC):
    """Base interface for all LLM providers."""
    
    @abstractmethod
    def generate(self, prompt: str, max_tokens: int = 4096) -> LLMResponse:
        pass
    
    @abstractmethod
    def get_context_limit(self) -> int:
        pass
    
    @abstractmethod
    def is_available(self) -> bool:
        pass

class OllamaProvider(BaseLLMProvider):
    def __init__(self, config: Dict):
        self.endpoint = config.get('endpoint', 'http://localhost:11434')
        self.model = config.get('models', {}).get('default', 'qwen2.5-coder:7b')
        self.context_limit = config.get('context_limit', 32768)
    
    def is_available(self) -> bool:
        # Check if Ollama is running and model exists
        try:
            response = requests.get(f"{self.endpoint}/api/tags", timeout=2)
            return response.status_code == 200
        except:
            return False
    
    # ... implementation

class OpenAIProvider(BaseLLMProvider):
    def __init__(self, config: Dict):
        import openai
        self.client = openai.OpenAI(api_key=os.getenv(config.get('api_key_env')))
        self.model = config.get('models', {}).get('default', 'gpt-4o-mini')
        self.context_limit = config.get('context_limit', 128000)
    
    # ... implementation

class ProviderManager:
    """Manages LLM provider selection and fallback."""
    
    def __init__(self, config: Dict):
        self.providers: List[BaseLLMProvider] = []
        self.context_strategy = ContextManager(config.get('context_strategy', {}))
        
        # Initialize providers by priority
        for provider_config in sorted(config['providers'], key=lambda x: x['priority']):
            if not provider_config.get('enabled', True):
                continue
            provider = self._create_provider(provider_config)
            if provider:
                self.providers.append(provider)
    
    def generate(self, prompt: str, required_output_tokens: int = 4096) -> LLMResponse:
        """Generate with automatic provider selection and fallback."""
        
        # Find suitable provider based on context size
        prompt_tokens = self._estimate_tokens(prompt)
        
        for provider in self.providers:
            if not provider.is_available():
                continue
            
            available_context = provider.get_context_limit() - required_output_tokens
            
            if prompt_tokens <= available_context:
                try:
                    return provider.generate(prompt, required_output_tokens)
                except Exception as e:
                    logger.warning(f"Provider {provider.__class__.__name__} failed: {e}")
                    continue
            else:
                # Context too large - truncate and try
                truncated = self.context_strategy.truncate(prompt, available_context)
                try:
                    return provider.generate(truncated, required_output_tokens)
                except Exception as e:
                    logger.warning(f"Provider failed even after truncation: {e}")
                    continue
        
        raise RuntimeError("No available LLM provider could handle request")
```

**Context-Aware Truncation for Limited Models (OSS 5.1)**:

```python
# src/llm/context_manager.py
class ContextManager:
    """Smart context management for limited-context models."""
    
    def __init__(self, config: Dict):
        self.strategy = config.get('truncation', 'smart')
        self.preserve = config.get('preserve_sections', [])
        self.max_ratio = config.get('max_context_ratio', 0.7)
    
    def truncate(self, prompt: str, max_tokens: int) -> str:
        """Truncate prompt while preserving critical sections."""
        
        if self.strategy == 'smart':
            return self._smart_truncate(prompt, max_tokens)
        elif self.strategy == 'head':
            return prompt[:max_tokens * 4]  # Rough char estimate
        # ...
    
    def _smart_truncate(self, prompt: str, max_tokens: int) -> str:
        """Keep: signature, imports, violations. Truncate: code body."""
        
        sections = self._parse_prompt_sections(prompt)
        
        # Always keep these
        preserved = ""
        for section_name in self.preserve:
            if section_name in sections:
                preserved += sections[section_name]
        
        # Calculate remaining budget
        preserved_tokens = self._estimate_tokens(preserved)
        remaining = max_tokens - preserved_tokens
        
        # Truncate code body intelligently
        code_body = sections.get('code_body', '')
        truncated_body = self._truncate_code_smartly(code_body, remaining)
        
        return self._reassemble_prompt(sections, truncated_body)
```

---

### Gap 3: Prompt Management System

**Current State**: Prompts are inline strings in Python code (lines 3824-3836, 4047-4067). No versioning, no templates, no A/B testing.

**The Problem**: Hard to iterate on prompts, test variations, or let non-developers improve them. Thompson Sampling (TASKCARD-014) has no prompt variants to sample from.

**Recommended Enhancement**: Use a dedicated prompt management approach. I recommend **DSPy** or a custom YAML-based system over LangChain for this use case (more lightweight, better for structured outputs).

```yaml
# New Section: AD-13: Prompt Management Architecture

prompts:
  storage: "yaml"              # yaml | database | dspy
  directory: "~/.autofix/prompts"
  versioning: true
  active_version: "v2"
  
  # A/B testing for Thompson Sampling
  experiments:
    enabled: true
    variants_per_task: 3
```

**New TASKCARD-025: Prompt Management System (3h)**

```
prompts/
├── schemas/
│   ├── base_prompt.schema.yaml     # JSON Schema for validation
│   └── variables.schema.yaml
├── templates/
│   ├── docstring_fix/
│   │   ├── v1.yaml
│   │   ├── v2.yaml                 # Current active
│   │   └── v3_experimental.yaml    # For A/B testing
│   ├── test_generation/
│   │   ├── v1.yaml
│   │   └── v2.yaml
│   ├── import_fix/
│   │   └── v1.yaml
│   └── docgen_marker/
│       └── v1.yaml
└── registry.yaml                    # Maps task types to templates
```

**Prompt Template Format**:

```yaml
# prompts/templates/test_generation/v2.yaml
meta:
  name: "test_generation"
  version: "v2"
  description: "Generate pytest tests for Python functions"
  author: "babar"
  created: "2025-12-05"
  tags: ["SEV-4", "tests", "pytest"]
  
  # Performance tracking (fed by Thompson Sampling)
  metrics:
    success_rate: 0.78
    avg_confidence: 0.72
    sample_count: 234

# Input contract (validates context before prompt generation)
input_schema:
  required:
    - function_code
    - function_signature
    - existing_tests  # Can be empty
  optional:
    - docstring
    - docgen_marker
    - project_conventions

# The actual prompt template (Jinja2)
template: |
  You are a senior Python developer writing pytest tests.
  
  ## Function to Test
  ```python
  {{ function_code }}
  ```
  
  ## Function Signature
  {{ function_signature }}
  
  {% if docstring %}
  ## Docstring
  {{ docstring }}
  {% endif %}
  
  {% if docgen_marker %}
  ## DOCGEN Context
  {{ docgen_marker }}
  {% endif %}
  
  {% if existing_tests %}
  ## Existing Tests (for context, don't duplicate)
  ```python
  {{ existing_tests }}
  ```
  {% endif %}
  
  ## Project Conventions
  {{ project_conventions | default("Use pytest, parametrize for multiple inputs") }}
  
  ## Requirements
  - Write comprehensive pytest tests
  - Include edge cases: empty input, None, invalid types
  - Use parametrize for multiple test cases
  - Follow AAA pattern (Arrange, Act, Assert)
  - Test return values AND side effects
  
  ## Output Format
  Return ONLY valid Python test code. No explanations.

# Output contract (validates LLM response)
output_schema:
  format: "python_code"
  must_contain:
    - "def test_"
    - "import pytest" | "from pytest import"
  must_not_contain:
    - "# TODO"
    - "pass  # implement"
```

**Prompt Manager Implementation**:

```python
# src/prompts/manager.py
from jinja2 import Environment, FileSystemLoader
from pathlib import Path
import yaml

class PromptManager:
    """Loads, validates, and renders prompt templates."""
    
    def __init__(self, config: Dict):
        self.prompts_dir = Path(config.get('directory', '~/.autofix/prompts')).expanduser()
        self.registry = self._load_registry()
        self.env = Environment(loader=FileSystemLoader(self.prompts_dir / 'templates'))
    
    def get_prompt(self, task_type: str, context: Dict, variant: str = None) -> str:
        """Render prompt for task type with given context."""
        
        # Get active version or specific variant
        template_info = self.registry[task_type]
        version = variant or template_info['active_version']
        
        # Load template
        template_path = f"{task_type}/{version}.yaml"
        template_data = yaml.safe_load((self.prompts_dir / 'templates' / template_path).read_text())
        
        # Validate input against schema
        self._validate_input(template_data['input_schema'], context)
        
        # Render template
        template = self.env.from_string(template_data['template'])
        return template.render(**context)
    
    def get_variants(self, task_type: str) -> List[str]:
        """Get all available variants for Thompson Sampling."""
        task_dir = self.prompts_dir / 'templates' / task_type
        return [f.stem for f in task_dir.glob('*.yaml')]
    
    def record_outcome(self, task_type: str, variant: str, success: bool, confidence: float):
        """Record prompt performance for Thompson Sampling."""
        # Update metrics in template file or separate DB
        self.metrics_tracker.record(task_type, variant, success, confidence)
```

**Integration with Thompson Sampling (TASKCARD-014)**:

```python
# Modified src/learning/thompson_sampler.py
class ThompsonSamplerWithPrompts:
    """Thompson Sampling over prompt variants."""
    
    def __init__(self, prompt_manager: PromptManager):
        self.prompt_manager = prompt_manager
    
    def select_prompt_variant(self, task_type: str) -> str:
        """Select prompt variant using Thompson Sampling."""
        variants = self.prompt_manager.get_variants(task_type)
        
        # Sample from Beta distributions for each variant
        samples = {}
        for variant in variants:
            metrics = self.prompt_manager.get_metrics(task_type, variant)
            alpha = metrics.successes + 1
            beta = metrics.failures + 1
            samples[variant] = np.random.beta(alpha, beta)
        
        # Return variant with highest sample
        return max(samples, key=samples.get)
```

---

### Gap 4: Agent Communication Contracts

**Current State**: AD-2 defines validation exit codes. Data classes exist but no formal contracts between internal components.

**The Problem**: Without contracts, agents can silently break each other. The plan mentions "99% expected results" but has no enforcement mechanism.

**Recommended Enhancement**: Use **Pydantic models** as contracts for all inter-component communication.

```yaml
# New Section: AD-14: Inter-Agent Communication Contracts

contracts:
  validation: "strict"          # strict | warn | disabled
  schema_registry: "~/.autofix/schemas"
  generate_docs: true           # Auto-generate OpenAPI-like docs
```

**New TASKCARD-026: Contract Enforcement Layer (3h)**

```python
# src/contracts/models.py
"""Pydantic contracts for all inter-agent communication."""

from pydantic import BaseModel, Field, validator
from typing import List, Optional, Literal
from enum import Enum

# ============ Enums ============

class Severity(str, Enum):
    SEV_1 = "SEV-1"  # Formatting
    SEV_2 = "SEV-2"  # Imports
    SEV_3 = "SEV-3"  # Docstrings
    SEV_4 = "SEV-4"  # Tests
    SEV_5 = "SEV-5"  # Logic
    SEV_6 = "SEV-6"  # Architecture

class FixStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    REJECTED = "rejected"
    NEEDS_REVIEW = "needs_review"

# ============ Request Contracts ============

class ValidationRequest(BaseModel):
    """Contract: Watcher → Validator"""
    file_path: str = Field(..., description="Absolute path to file")
    trigger: Literal["file_change", "manual", "scheduled"]
    timestamp: float
    
    @validator('file_path')
    def must_be_absolute(cls, v):
        if not v.startswith('/'):
            raise ValueError('file_path must be absolute')
        return v

class ValidationResponse(BaseModel):
    """Contract: Validator → Severity Classifier"""
    file_path: str
    exit_code: Literal[0, 1, 2]  # 0=clean, 1=error, 2=violations
    violations: List['Violation'] = []
    raw_output: Optional[str] = None
    duration_ms: float

class Violation(BaseModel):
    """Single violation detected by validator."""
    file: str
    line: Optional[int]
    column: Optional[int]
    type: str  # e.g., "missing_docstring", "import_unused"
    message: str
    severity: Optional[Severity] = None  # Set by classifier
    auto_fixable: bool = True

class FixRequest(BaseModel):
    """Contract: Router → LLM Handler"""
    file_path: str
    violation: Violation
    context: 'FileContext'
    model: str
    max_tokens: int = 4096
    temperature: float = 0.3

class FileContext(BaseModel):
    """Context extracted from file for LLM."""
    functions: List[str]
    classes: List[str]
    imports: List[str]
    docgen_markers: List[str] = []
    related_tests: List[str] = []
    dependencies: List[str] = []

class FixResponse(BaseModel):
    """Contract: LLM Handler → Patch Guard"""
    success: bool
    fixed_content: Optional[str] = None
    diff: Optional[str] = None
    model_used: str
    provider: str
    tokens_used: int
    latency_ms: float
    error: Optional[str] = None

class PatchValidationRequest(BaseModel):
    """Contract: Fix Applicator → Patch Guard"""
    file_path: str
    original_content: str
    fixed_content: str
    original_hash: str  # For optimistic locking

class PatchValidationResponse(BaseModel):
    """Contract: Patch Guard → Fix Applicator"""
    valid: bool
    rejection_reasons: List[str] = []
    patch_size_percent: float
    syntax_valid: bool
    imports_valid: bool
    secrets_detected: List[str] = []

class FixResult(BaseModel):
    """Contract: Complete fix result for telemetry."""
    id: str
    file_path: str
    severity: Severity
    status: FixStatus
    confidence: float
    tests_passed: Optional[bool]
    model_used: str
    provider: str
    duration_ms: float
    prompt_variant: Optional[str] = None  # For Thompson Sampling
    error: Optional[str] = None

# ============ MCP Tool Contracts ============

class MCPValidateRequest(BaseModel):
    """Contract: MCP Client → Auto-Fix Server"""
    file_path: str
    
class MCPValidateResponse(BaseModel):
    """Contract: Auto-Fix Server → MCP Client"""
    violations: List[Violation]
    count: int

class MCPFixRequest(BaseModel):
    """Contract: MCP Client → Auto-Fix Server"""
    file_path: str
    violation_type: Optional[str] = None
    dry_run: bool = False

class MCPFixResponse(BaseModel):
    """Contract: Auto-Fix Server → MCP Client"""
    success: bool
    changes: List[str]
    confidence: float
    diff: Optional[str] = None
    fix_id: Optional[str] = None  # For review/undo
```

**Contract Validation Decorator**:

```python
# src/contracts/validator.py
from functools import wraps
from pydantic import ValidationError

def validate_contract(request_model: type, response_model: type):
    """Decorator to enforce input/output contracts."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Validate request
            if args:
                try:
                    validated_request = request_model.parse_obj(args[0])
                    args = (validated_request,) + args[1:]
                except ValidationError as e:
                    raise ContractViolation(f"Invalid request: {e}")
            
            # Execute function
            result = func(*args, **kwargs)
            
            # Validate response
            try:
                if isinstance(result, dict):
                    validated_response = response_model.parse_obj(result)
                else:
                    validated_response = response_model.parse_obj(result.dict())
                return validated_response
            except ValidationError as e:
                raise ContractViolation(f"Invalid response: {e}")
        
        return wrapper
    return decorator

# Usage
class Validator:
    @validate_contract(ValidationRequest, ValidationResponse)
    def validate(self, request: ValidationRequest) -> ValidationResponse:
        # Implementation guaranteed to receive valid request
        # and must return valid response
        ...
```

---

## Summary: Updated Plan with All Four Gaps Closed

| Gap | Solution | New Taskcard | Effort |
|-----|----------|--------------|--------|
| **MCP Integration** | MCP Server exposing 6 tools | TASKCARD-023 | 6h |
| **LLM Provider Flexibility** | Provider abstraction + context manager | TASKCARD-024 | 4h |
| **Prompt Management** | YAML templates + versioning + A/B testing | TASKCARD-025 | 3h |
| **Agent Contracts** | Pydantic models + validation decorators | TASKCARD-026 | 3h |

**Additional Effort**: 16 hours

**New Total**: 55h + 16h = **71 hours** (Option B would become ~62.5h)

---

## Recommended Implementation Order

1. **TASKCARD-026** (Contracts) - Do this FIRST. It forces clean interfaces for everything else.
2. **TASKCARD-024** (LLM Providers) - Unblocks team members without GPUs immediately.
3. **TASKCARD-025** (Prompts) - Enables prompt iteration without code changes.
4. **TASKCARD-023** (MCP) - Enables company-wide adoption via existing tools.

Would you like me to expand any of these sections into full taskcard format matching your existing document style?