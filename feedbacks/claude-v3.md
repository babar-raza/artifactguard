Your analysis is spot-on. You've correctly identified that no single tool solves your exact problem. However, the real question isn't "build vs. buy" — it's **"which layers to build vs. which to borrow."**

Let me give you a strategic breakdown:

---

## The Layered Approach: Build the Orchestration, Borrow the Components

Your system has distinct layers. Some are commoditized (don't reinvent), others are your unique value (must build).

```
┌─────────────────────────────────────────────────────────────────┐
│                    YOUR UNIQUE VALUE (BUILD)                     │
│  • DOCGEN marker contract & handler                              │
│  • Severity classification logic (SEV-1 to SEV-6)               │
│  • Test-vs-Code truth detection (WF-1)                          │
│  • Autonomous fix orchestration loop                            │
│  • Thompson Sampling prompt evolution                           │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                 LEVERAGE EXISTING LIBRARIES                      │
│  • AST parsing → tree-sitter or libcst                          │
│  • File watching → watchdog                                     │
│  • LLM abstraction → LiteLLM (already in plan)                  │
│  • Structured outputs → Instructor (already in plan)            │
│  • Dependency graph → pydeps or importlab                       │
│  • Code modification → libcst (preserves formatting!)           │
│  • Project indexing → Consider Sourcegraph SCIP or Jedi         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              CONSIDER EXTENDING (NOT BUILDING FROM SCRATCH)      │
│  • Aider's watch loop and edit format                           │
│  • Continue.dev's IDE integration                               │
│  • OpenHands agent framework                                    │
└─────────────────────────────────────────────────────────────────┘
```

---

## Specific Libraries to Use (Don't Reinvent These)

### 1. **libcst** (Instagram) — Replace Your AST Code

Your current plan uses Python's `ast` module. The problem: `ast` throws away formatting, comments, and whitespace. When you regenerate code, it looks different.

**libcst** is a Concrete Syntax Tree that preserves everything:

```python
# Instead of your current approach
import ast
tree = ast.parse(code)  # Loses formatting

# Use libcst
import libcst as cst

class DocstringUpdater(cst.CSTTransformer):
    """Update docstrings while preserving ALL formatting."""
    
    def leave_FunctionDef(self, original, updated):
        # Modify only the docstring, everything else stays identical
        new_docstring = generate_docstring(updated)
        return updated.with_changes(body=updated.body.with_changes(
            body=[cst.SimpleStatementLine([cst.Expr(cst.SimpleString(new_docstring))])] 
                 + list(updated.body.body[1:])
        ))

# Apply transformation
modified = code_tree.visit(DocstringUpdater())
```

**Why this matters**: Your Patch Guard checks for "significant changes." With `ast`, even unchanged code looks different after round-tripping. With `libcst`, unchanged sections stay byte-identical.

**Effort saved**: ~3-4 hours of edge case handling in TASKCARD-008

---

### 2. **pydeps** or **importlab** — Replace Your Dependency Scanner

Your WF-3 reverse dependency search does `glob('**/*.py')` + regex. This is slow and error-prone (misses dynamic imports, aliased imports).

```python
# Instead of your current approach
for py_file in project_root.glob('**/*.py'):
    content = py_file.read_text()
    if re.search(rf'from {module_name} import', content):  # Misses edge cases
        ...

# Use importlab (Google's tool)
from importlab import environment
from importlab import graph

env = environment.Environment(python_version=(3, 11))
import_graph = graph.ImportGraph.create(env, [str(project_root)])

# Get reverse dependencies instantly
reverse_deps = import_graph.reverse_deps('src.utils')  # O(1) lookup!
```

**Or use pydeps for visualization + analysis:**

```python
from pydeps.py2depgraph import py2dep

# Build complete dependency graph
deps = py2dep(
    target='src',
    exclude=['tests', 'docs'],
)

# Query it
callers = deps.get_importers('src.utils')  # Who imports this?
```

**Effort saved**: ~2-3 hours in TASKCARD-027, plus more accurate results

---

### 3. **Jedi** — Replace Symbol Lookup

Your `ProjectIndexer` builds a custom SQLite symbol database. Jedi already does this better:

```python
import jedi

# Instead of building your own symbol index
script = jedi.Script(source_code, path='src/utils.py')

# Find all references to a function (across entire project!)
references = script.get_references(line=42, column=8)
for ref in references:
    print(f"{ref.module_path}:{ref.line} - {ref.description}")

# Find definition
definitions = script.goto(line=42, column=8)

# Get function signature
signatures = script.get_signatures(line=42, column=15)
```

**Why Jedi over custom index**: Jedi handles edge cases you won't think of (star imports, `__all__`, re-exports, type stubs). It's used by every major Python IDE.

**Effort saved**: ~4-5 hours in TASKCARD-027

---

### 4. **tree-sitter** — Future Language Support

If you ever want to support JS/TS/.NET, don't build separate parsers. tree-sitter gives you one API for all languages:

```python
from tree_sitter import Language, Parser
import tree_sitter_python
import tree_sitter_typescript

# Same API for any language
parser = Parser()
parser.set_language(Language(tree_sitter_python.language()))

tree = parser.parse(bytes(code, "utf8"))

# Query functions in ANY language with same pattern
query = Language(tree_sitter_python.language()).query("""
(function_definition
  name: (identifier) @function.name
  parameters: (parameters) @function.params)
""")

captures = query.captures(tree.root_node)
```

**When to add**: Keep in plan for AD-1 (Language Plugin Architecture), but don't implement until Phase 3.

---

## Projects Worth Extending (Fork Candidates)

### Option A: Extend **Aider** (Most Aligned)

Aider already has:
- ✅ Watch mode (`--watch-files`)
- ✅ Local Ollama support
- ✅ Git integration (commits, rollback)
- ✅ Multi-file editing
- ✅ Repo map (similar to your Project Intelligence)

What you'd add:
- Your DOCGEN marker system
- Severity classification
- Autonomous trigger (vs. comment-triggered)
- Test validation gate
- Thompson Sampling

**Fork strategy**:
```bash
git clone https://github.com/paul-gauthier/aider
# Add your modules in aider/coders/autofix_coder.py
# Reuse: RepoMap, EditBlockCoder, GitRepo classes
# Build: SeverityClassifier, DOCGENHandler, TestRunner
```

**Pros**: 6+ months of edge case handling, active community
**Cons**: Tied to Aider's architecture, may diverge over time

---

### Option B: Build on **OpenHands** (Most Flexible)

OpenHands (formerly OpenDevin) is a framework for autonomous coding agents:

```python
from openhands.runtime import DockerRuntime
from openhands.agent import CodeActAgent

class AutoFixAgent(CodeActAgent):
    """Your custom autonomous fixer."""
    
    async def step(self, observation):
        if observation.type == 'file_changed':
            # Your severity classification
            severity = self.classify(observation.file)
            
            # Your fix logic
            if severity <= 3:
                return self.auto_fix(observation)
            else:
                return self.request_review(observation)
```

**Pros**: Designed for autonomous agents, sandboxed execution built-in
**Cons**: Heavier infrastructure (Docker-based), less mature than Aider

---

### Option C: Use **Continue.dev** for IDE Integration Only

Continue.dev is open-source and has excellent VSCode/JetBrains integration. Use it ONLY for TASKCARD-019 (IDE Extension):

```typescript
// In Continue's custom commands
export const autoFixCommand = {
  name: "autofix",
  description: "Trigger auto-fix for current file",
  run: async (context) => {
    // Call your MCP server (TASKCARD-023)
    const result = await context.mcp.call("autofix", "fix_file", {
      file_path: context.currentFile
    });
    
    context.showDiff(result.diff);
  }
};
```

**Pros**: Polished IDE experience, handles all VSCode edge cases
**Cons**: Only solves IDE integration, not the core engine

---

## My Recommendation: Hybrid Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│                     RECOMMENDED APPROACH                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  1. BUILD YOUR OWN ORCHESTRATOR (src/autofix/)                   │
│     - Severity classification (your unique logic)                │
│     - DOCGEN handler (your unique contract)                      │
│     - Fix pipeline coordination                                  │
│     - Thompson Sampling prompt selection                         │
│                                                                   │
│  2. USE THESE LIBRARIES (don't reinvent):                        │
│     ┌─────────────────────────────────────────────────────────┐ │
│     │ Component          │ Library        │ Effort Saved      │ │
│     ├────────────────────┼────────────────┼───────────────────┤ │
│     │ AST/Code Transform │ libcst         │ 3-4h              │ │
│     │ Dependency Graph   │ pydeps/importlab│ 2-3h             │ │
│     │ Symbol Lookup      │ jedi           │ 4-5h              │ │
│     │ LLM Abstraction    │ LiteLLM ✓      │ (already planned) │ │
│     │ Structured Output  │ Instructor ✓   │ (already planned) │ │
│     │ File Watching      │ watchdog ✓     │ (already planned) │ │
│     └─────────────────────────────────────────────────────────┘ │
│                                                                   │
│  3. BORROW PATTERNS FROM AIDER (don't fork):                     │
│     - Study their RepoMap implementation                         │
│     - Study their EditBlock format (for LLM output parsing)     │
│     - Study their git integration                               │
│     - Implement YOUR version with YOUR contracts                │
│                                                                   │
│  4. USE CONTINUE.DEV FOR IDE (fork/extend):                      │
│     - Fork their VSCode extension                                │
│     - Add your MCP server integration                           │
│     - Leverage their UI components                              │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## Updated Effort Estimate with Libraries

| Original Taskcard | Original Effort | With Libraries | Savings |
|-------------------|-----------------|----------------|---------|
| TASKCARD-005 (Context Extraction) | 3h | 1.5h (use Jedi) | 1.5h |
| TASKCARD-008 (Ollama + Code Mod) | 2h | 1h (use libcst) | 1h |
| TASKCARD-027 (Project Intelligence) | 8h | 4h (use pydeps + Jedi) | 4h |
| TASKCARD-019 (VSCode Extension) | 4h | 2h (fork Continue) | 2h |

**Total Savings**: ~8.5 hours

**New Recommended Total**: 71.5h - 8.5h = **~63 hours** for Option B

---

## Final Answer to Your Question

> Would it be good to use any of the open source products?

**Yes, but strategically:**

1. **Don't fork a full system** (Aider, Mentat) — their architecture serves different goals
2. **Do use battle-tested libraries** (libcst, Jedi, pydeps) — they handle edge cases you won't anticipate
3. **Do study existing implementations** (Aider's RepoMap, Continue's UI) — borrow patterns, not code
4. **Do build your unique value** — DOCGEN, severity routing, autonomous loop

Your plan is **valid and novel**. The market gap you identified is real. The right approach is to be a **smart assembler of existing components** rather than a from-scratch builder OR a pure extender of someone else's vision.

Would you like me to update your plan document with specific library integrations for the affected taskcards?