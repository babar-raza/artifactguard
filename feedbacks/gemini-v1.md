This is a **high-impact pivot**. You are moving from a "Local Developer Tool" to an **"Enterprise AI Service Platform."**

Your critique is spot-on. To support Kilo Code, Claude Code, and company-wide adoption without hardware friction, we must decouple the *logic* (auto-fix) from the *interface* (VSCode/Watcher) and the *inference* (Ollama).

Here is the **v4.0 Architectural Upgrade Plan** to address your four specific gaps.

-----

### 1\. The Integration Layer: MCP Server (Model Context Protocol)

**Problem:** The current plan relies on a file watcher or a custom VSCode extension. This requires users to install *your* specific tool.
**Solution:** Implement an **MCP Server**.
**Why:** Claude Desktop, Cursor, Windsurf, Kilo Code, and future IDEs are all adopting MCP. By building an MCP Server, your Auto-Fix system becomes instantly available as a "Tool" inside all these agents.

**Implementation Strategy:**
Instead of just a file watcher, the core system exposes an MCP interface.

```python
# src/mcp_server.py
from mcp.server.fastmcp import FastMCP
from src.fix_pipeline import execute_fix_pipeline
from src.validator import Validator

mcp = FastMCP("AutoFix-Enterprise")

@mcp.tool()
async def analyze_file(file_path: str) -> str:
    """Scans a file for violations and returns a report."""
    validator = Validator()
    return validator.scan(file_path)

@mcp.tool()
async def fix_file(file_path: str, violation_type: str = "all") -> str:
    """Autonomous agent that fixes code quality issues in a file."""
    # This triggers the existing robust pipeline (Snapshot -> Fix -> Test)
    result = execute_fix_pipeline(file_path, violation_type)
    return f"Fixed {file_path}. Snapshot: {result.snapshot_id}"

@mcp.resource("autofix://logs/recent")
async def get_recent_logs() -> str:
    """Expose recent auto-fix logs to the AI assistant."""
    return read_recent_jsonl_logs()
```

**Workflow:**

1.  User in Claude Desktop/Kilo Code says: "Fix the linting errors in `utils.py`."
2.  Claude checks its MCP tools.
3.  Claude calls `AutoFix-Enterprise.fix_file("utils.py")`.
4.  Your system handles the git snapshots, testing, and safety checks.
5.  Your system returns "Success".

-----

### 2\. The Inference Layer: Model Agnosticism (LiteLLM)

**Problem:** The plan is hardcoded for Ollama.
**Solution:** Replace direct Ollama calls with **LiteLLM**.
**Why:** LiteLLM provides a unified interface for OpenAI, Anthropic, Azure, Bedrock, and Ollama. It handles the API differences.

**Implementation Strategy:**

**Config Update (`global.yaml`):**

```yaml
llm:
  provider: "openai" # or "ollama", "azure", "anthropic"
  
  # Profile for simple tasks (Docstrings)
  fast_model: 
    name: "gpt-4o-mini" # or "ollama/qwen2.5-coder:7b"
    api_base: "https://api.openai.com/v1"
    api_key: "${ENV_OPENAI_API_KEY}"
  
  # Profile for complex tasks (Logic/Tests)
  smart_model:
    name: "gpt-4o" # or "ollama/deepseek-coder-v2:16b" or "azure/company-model-v1"
    context_window: 128000
```

**Code Abstraction:**

```python
from litellm import completion

def generate_fix(prompt, config_profile):
    response = completion(
        model=config_profile['name'],
        api_key=config_profile['api_key'],
        api_base=config_profile['api_base'],
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content
```

-----

### 3\. Prompt Management: Jinja2 + External Storage

**Problem:** Hardcoded strings are hard to maintain and version.
**Solution:** Use **Jinja2** templates stored in a `prompts/` directory.
**Why:** Allows non-engineers to tweak prompts and supports logic (if/else) within prompts based on the specific violation context.

**File Structure:**

```
src/prompts/
├── docstring_fix.j2
├── test_generation.j2
└── logic_repair.j2
```

**Example `docstring_fix.j2`:**

````jinja2
You are a Python code quality expert.
Your task is to fix a missing docstring in the following code.

CONTEXT:
File: {{ file_path }}
Imports: {{ context.imports | join(', ') }}

CODE:
```python
{{ function_code }}
````

{% if strict\_mode %}
Ensure the docstring follows Google Style Guide exactly.
{% endif %}

Return ONLY the valid Python code for the function.

````

---

### 4. Communication Contracts: Pydantic + Instructor

**Problem:** "Expected results 99% of the time." Raw text output from LLMs is flaky.
**Solution:** Use **Instructor** (built on Pydantic) to enforce structured output.
**Why:** It forces the LLM to output valid JSON that matches your strict schema, retrying automatically if validation fails.

**Implementation Strategy:**

**Define the Contract:**
```python
from pydantic import BaseModel, Field
from typing import List, Optional

class CodeChange(BaseModel):
    file_path: str
    diff_hunk: str = Field(description="The diff to apply")
    explanation: str = Field(description="Why this change is necessary")
    safety_rating: int = Field(description="1-10 safety score")

class AgentResponse(BaseModel):
    changes: List[CodeChange]
    thought_process: str
    final_status: str
````

**Enforce the Contract (Using Instructor):**

```python
import instructor
from openai import OpenAI

# Patch the client (works with OpenAI, Anthropic, LiteLLM)
client = instructor.from_litellm(completion) 

def get_structured_fix(prompt):
    return client.chat.completions.create(
        model="gpt-4o",
        response_model=AgentResponse, # <--- The Magic
        messages=[{"role": "user", "content": prompt}],
        max_retries=3
    )
```

-----

### Updated Task Plan (Additions)

To integrate these changes, add the following Phase 2/3 tasks to your document:

#### TASKCARD-023: Model Abstraction Layer (LiteLLM)

  * **Goal:** Replace `OllamaHandler` with `LLMProviderFactory`.
  * **Tech:** LiteLLM.
  * **Config:** Support `env` variable interpolation for API keys.
  * **Effort:** 3 hours.

#### TASKCARD-024: Strict Agent Contracts (Instructor)

  * **Goal:** Define Pydantic models for `FixProposal`, `DocGenOutput`, and `TestPlan`.
  * **Implementation:** Refactor `generate_fix` to return Objects, not strings.
  * **Effort:** 4 hours.

#### TASKCARD-025: Prompt Registry System

  * **Goal:** Move all prompts to `src/prompts/*.j2`.
  * **Tech:** Jinja2.
  * **Effort:** 2 hours.

#### TASKCARD-026: MCP Server Implementation

  * **Goal:** Expose `fix`, `validate`, and `undo` as MCP Tools.
  * **Tech:** `mcp-python-sdk`.
  * **Impact:** Enables immediate use in Kilo Code and Claude Desktop.
  * **Effort:** 5 hours.

### Summary of Enhancements

| Feature | Old Plan (v3.2) | New Plan (v4.0) | Benefit |
| :--- | :--- | :--- | :--- |
| **Integration** | Custom Watcher / Extension | **MCP Server** | Works with Kilo, Claude, Cursor, Windsurf. |
| **AI Model** | Ollama (Hard dependency) | **LiteLLM** | Works with OpenAI, Azure, Anthropic, or Ollama. |
| **Prompts** | Python Strings | **Jinja2 Templates** | Easier to edit, version, and share. |
| **Reliability** | Text Parsing | **Pydantic/Instructor** | Guaranteed JSON schema compliance. |

**Would you like me to rewrite the "Architecture Overview" section of your document to reflect these four specific changes?**