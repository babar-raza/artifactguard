Short answer: you do not need a new plan, you just need one more “layer” on top of this plan: **integration + multi-LLM + prompts + contracts**. Below is how I would explicitly bolt those four concerns into the existing doc.

I’ll go gap by gap and phrase it in “what to add/change in the plan” terms so you can literally patch the markdown.

---

## 1) Company-wide use via Kilo Code, Claude Code, ChatGPT Codex (MCP layer)

Right now the plan stops at a **VS Code HTTP extension API (AD-8 + TASKCARD-019)**. 

What you want is: *“any coding tool that speaks MCP can talk to this system”*.

### What to add to the plan

**a. New architectural decision: `AD-11: MCP & IDE Integration`**

Add after AD-10:

> **AD-11: MCP & IDE Integration**
>
> **Problem:** Only VS Code extension over HTTP is defined. Kilo Code, Claude Code, ChatGPT Codex and future tools should be able to call the system without custom glue each time.
>
> **Decision:** Expose the auto-fix system as an **MCP server** with a small set of tools. IDEs and coding assistants will integrate through MCP, while HTTP and CLI remain as secondary interfaces.

Then define a small tool surface, for example:

* `autofix.list_violations`

  * Input: `{ file_path?: string, status?: "pending"|"applied"|"failed", limit?: int }`
  * Output: array of violation objects (file, severity, message, created_at).
* `autofix.run_fix`

  * Input: `{ file_path: string, violation_ids?: string[], dry_run?: bool }`
  * Output: `{ status: "queued"|"applied"|"rejected", job_id: string }`.
* `autofix.get_fix_result`

  * Input: `{ job_id: string }`
  * Output: `{ status, diff, confidence_score, tests_passed, telemetry_id }`.
* `autofix.review_fix`

  * Input: `{ job_id: string, decision: "approve"|"reject" }`
  * Output: `{ status }`.
* `autofix.settings`

  * Input: none
  * Output: **capabilities** (enabled severities, LLM providers, snapshot strategy, sandbox level, etc).

Important detail: these **reuse your existing contracts**:

* `FixEvent`, `FixOutcome`, confidence scores, severity classes, etc, are already defined in code snippets. 
* MCP server just exposes them as JSON tools.

**b. New taskcard for MCP server**

Add to Phase 2 table as something like:

> **TASKCARD-AUTOFIX-023: MCP Server & IDE Integration (4h)**
>
> * Implement an MCP server process that wraps the core watcher / queue / router.
> * Expose tools: `autofix.list_violations`, `autofix.run_fix`, `autofix.get_fix_result`, `autofix.review_fix`, `autofix.settings`.
> * Wire it against the same SQLite queue, telemetry JSONL, and config that the CLI uses.

Acceptance criteria you can copy into the doc:

* From Kilo Code or Claude Code (via MCP), you can:

  * list pending fixes for the current file
  * trigger an auto-fix for current file
  * inspect diff and confidence
  * approve or reject the fix
* No MCP-specific logic inside the core pipeline. If MCP is off, CLI and watcher still work.

**c. Integrate AD-8 and AD-11**

You already have AD-8 for HTTP. 
Update it to say:

* HTTP and MCP are **adapters** over the same internal commands.
* VS Code extension may use HTTP, but Kilo Code / Claude Code / Codex will use MCP.

That keeps your architecture diagram clean: Core service in the middle, adapters around it.

---

## 2) Multi-LLM: work for Ollama, OpenAI, Claude, OSS 5.1, small context

Right now your **SmartRouter** assumes:

* handler is `"direct" | "ollama" | "claude"`
* models are mostly Ollama names plus a hard-coded Claude model. 

You want: **“any dev can point the system to whatever model(s) they have”**.

### What to add to the plan

**a. New architectural decision: `AD-12: LLM Provider Abstraction`**

Add after AD-11:

> **AD-12: LLM Provider Abstraction**
>
> **Problem:** Current router is tightly coupled to Ollama and one Claude model. Some developers have no GPU and only cloud APIs or a company OSS model with smaller context.
>
> **Decision:** Introduce a **provider-agnostic LLM interface**. Each model is defined by a provider + model name + limits. Router selects `(provider, model)`; fixing pipeline calls a generic `LLMClient` that knows how to talk to that provider.

Then give a small interface sketch:

```python
# src/llm/base.py
from typing import List, Dict, Protocol

class LLMClient(Protocol):
    name: str
    max_context_tokens: int

    def complete(self, prompt: str, *, max_tokens: int) -> str:
        ...

# src/llm/providers.py
class OllamaClient:
    ...

class OpenAIClient:
    ...

class AnthropicClient:
    ...

class OSS51Client:
    ...
```

**b. Extend `global.yaml` model config**

Right now you have `models` dict that assumes Ollama names. 

Change to something like:

```yaml
# ~/.autofix/global.yaml

providers:
  ollama:
    type: "ollama"
    base_url: "http://localhost:11434"
  openai:
    type: "openai"
    api_key_env: "OPENAI_API_KEY"
    base_url: "https://api.openai.com/v1"
  anthropic:
    type: "anthropic"
    api_key_env: "ANTHROPIC_API_KEY"
  oss51:
    type: "http"
    base_url: "http://company-oss51.internal/api"
    max_context_tokens: 128000

models:
  docstrings:
    provider: "ollama"
    name: "qwen2.5-coder:7b"
  tests:
    provider: "oss51"
    name: "oss51-code-medium"
  logic:
    provider: "openai"
    name: "gpt-4.1-mini"
```

Then update `SmartRouter`:

* Instead of returning `handler="ollama", model="qwen2.5-..."`, return:

  * `provider: str`
  * `model: str`

The pipeline constructs the correct `LLMClient` and enforces the provider’s **context limit**.

**c. Add a `ContextAdapter` to handle small context models**

For the colleagues limited to a smaller context window, document a helper:

```python
class ContextAdapter:
    def __init__(self, max_tokens: int):
        self.max_tokens = max_tokens

    def build_prompt(self, template: str, variables: Dict) -> str:
        raw = template.format(**variables)
        # If needed: summarize or trim context sections before sending
        return self._trim_to_context(raw)

    def _trim_to_context(self, prompt: str) -> str:
        # Simple heuristic: drop oldest context sections first
        ...
```

Add acceptance criteria:

* If `provider.max_context_tokens` is small, prompts are automatically trimmed or summarized, but the **contract shape** stays the same.
* System works with:

  * only Ollama
  * only OpenAI/Claude
  * only OSS 5.1 HTTP
  * any mix of the above

---

## 3) Prompt management: separate storage + known library

Your plan already has a **PromptTemplateManager** and specialized test prompts, but the templates live inside Python strings.  

You want:

* prompts **outside** the code
* generated/rendered by a **well-known library**.

### What to add to the plan

**a. New architectural decision: `AD-13: Prompt Management Strategy`**

> **AD-13: Prompt Management & Storage**
>
> **Problem:** Prompt text is embedded in Python code, making it hard to version, review, translate or share across systems.
>
> **Decision:** Move all prompts to a `prompts/` directory and render them with **Jinja2** (or similar). Code only refers to prompt IDs; the bandit / learning logic stays the same.

**b. Folder and file structure**

Document a simple structure in the plan:

```text
code-quality-autofix/
  prompts/
    general/
      fix_direct.md.j2
      fix_contextual.md.j2
      fix_cot.md.j2
    tests/
      generate_test.md.j2
    docgen/
      docgen_marker.md.j2
```

Each template uses Jinja2 placeholders:

````jinja2
Fix the following {{ violation_type }} violation in this Python file.

File: {{ file_path }}
Violation: {{ violation_description }}

```python
{{ code }}
````

Return ONLY the fixed code, no explanations.

````

**c. Update `PromptTemplateManager`**

Replace the inline strings with template loading:

```python
# src/prompt_templates.py
from jinja2 import Environment, FileSystemLoader

class PromptTemplateManager:
    def __init__(self, fix_tracker, template_root: Path):
        self.fix_tracker = fix_tracker
        self.env = Environment(loader=FileSystemLoader(str(template_root)))

        self.templates = {
            "direct": "general/fix_direct.md.j2",
            "contextual": "general/fix_contextual.md.j2",
            "chain_of_thought": "general/fix_cot.md.j2",
        }
        # alpha / beta and Thompson sampling logic unchanged
````

Generation:

```python
def render(self, template_name: str, variables: Dict) -> str:
    tpl_path = self.templates[template_name]
    template = self.env.get_template(tpl_path)
    return template.render(**variables)
```

**d. Link this to your “Fix Success Learning” task**

You already have **TASKCARD-AUTOFIX-014: Fix Success Learning & Prompt Evolution** which tracks success per template. 

Update it:

* explicitly mention that templates live in `prompts/`
* acceptance criteria: “No prompts hard-coded in Python. All prompt text comes from files in `prompts/`.”

---

## 4) Contracts between agents and surfaces

You already have some contracts:

* Validation contract in AD-2 (`exit_codes`, JSON output schema) 
* Fix outcome schema in `FixOutcome` and telemetry JSONL.  

But nothing explicitly says: “these are the **agent contracts** between components and external tools”.

### What to add to the plan

**a. New architectural decision: `AD-14: Agent Contracts & Interop`**

> **AD-14: Agent Contracts**
>
> **Problem:** The system is composed of several logical agents (Watcher, Validator, Router, FixGenerator, PatchGuard, TestRunner, Telemetry) but their request/response contracts are implicit.
>
> **Decision:** Define explicit, versioned contracts in a shared `contracts.py` and JSON Schema files. MCP tools, CLI, HTTP and internal modules must all use these contracts.

List the agents you care about:

* `WatcherAgent` – emits `FixEvent`
* `ValidationAgent` – consumes `FixEvent`, emits `ValidationResult`
* `RoutingAgent` – consumes `ValidationResult`, emits `RoutingDecision` (you have this) 
* `FixGeneratorAgent` – consumes `RoutingDecision` + context, emits `ProposedFix`
* `PatchGuardAgent` – consumes `ProposedFix`, emits `PatchGuardResult`
* `TestRunnerAgent` – consumes patch, emits `TestResult`
* `TelemetryAgent` – records `FixOutcome`

**b. Centralise the data models**

Add a short code sketch in the plan:

```python
# src/contracts.py
from pydantic import BaseModel
from typing import List, Optional, Dict

class FixEvent(BaseModel):
    id: str
    file_path: str
    violation_type: str
    severity: int
    context: Dict

class ProposedFix(BaseModel):
    event_id: str
    file_path: str
    diff: str
    model: str
    provider: str
    prompt_template: str

class FixResult(BaseModel):
    event_id: str
    status: str  # "applied"|"rejected"|"failed"
    confidence_score: float
    tests_passed: bool
    rollback_reason: Optional[str]
```

Then:

* **MCP tools input/output** must be JSON encodings of these models.
* CLI commands (`autofix run`, `autofix review`) also use them.
* Internal modules like `router.py`, `ollama_fixer.py`, `claude_fixer.py` only accept and return these models, not ad-hoc dicts.

**c. Agent contracts for LLM prompts**

Tie this back to your desire for reliable LLM communication:

* Every LLM-facing agent should have a clear mapping:

  * input contract → prompt template → expected output contract.
* For example, for FixGenerator:

  * Input: `FixEvent + FileContext`
  * Prompt: Jinja template `general/fix_contextual.md.j2`
  * Expected output: full file code or scoped patch; validated and parsed into `ProposedFix`.

Document this pattern once and reuse it for test generation, DOCGEN markers, etc.

**d. Acceptance criteria**

Add a short checklist to AD-14 or a new small taskcard:

* All cross-module calls use data models from `contracts.py`.
* MCP tool schemas match these models.
* At least one golden JSON example per contract stored in `contracts/examples/`.

This lines up with your rule: with clear contracts, you get 99% predictable behaviour between agents.

---

## How I’d summarise the changes in your plan

If you want a one-paragraph meta-summary you can paste at the top of v3.3:

> v3.3 adds a dedicated integration layer (MCP server, AD-11), a provider-agnostic LLM abstraction (AD-12), externalised prompt templates backed by Jinja2 and Thompson sampling (AD-13), and explicit agent contracts reused by CLI/HTTP/MCP (AD-14). Together these make the auto-fix system company-wide, tool-agnostic, model-agnostic, and much easier to evolve safely.

If you’d like, next step I can draft the exact AD-11..14 blocks and one or two new TASKCARDs in your existing markdown style so you can drop them straight into the file.
