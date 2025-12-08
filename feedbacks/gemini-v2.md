The v3.3 plan is a huge leap forward in terms of "mechanism" (how to fix a single file), but it still treats the repository as a collection of isolated files rather than an interconnected system.

Your concern is valid: **When a codebase scales to hundreds of files, context becomes the enemy.** Even 128k context windows will choke if you try to feed in raw file content for every dependency.

**The Gap:** The plan currently lacks a "Map" of the codebase. It relies on `grep` and file watching, which scales linearly and poorly.
**The Solution:** We must move from "File Watching" to **"Semantic Orchestration"** using a Graph-RAG approach.

Here is the **v3.4 Upgrade Plan** to make this "bulletproof" for large, complex projects.

-----

### Critical Additions for Scale & Complexity

We need three new components to handle the "Huge Project" scenario:

1.  **Code Graph Indexer (The Map):** A lightweight graph that knows `User` class is defined in `models.py` and used in 50 other files. This replaces `grep`.
2.  **Semantic RAG Store (The Context):** A local vector DB (ChromaDB) that stores *chunks* of code (docstrings, signatures). When fixing `test_user.py`, we retrieve only the *signature* of `User` class, not the whole file.
3.  **Skeletonizer (The Compression):** A utility that strips function bodies from context files, leaving only signatures and docstrings. This reduces context usage by \~90%.

-----

### Architectural Upgrade: The "Semantic Orchestrator"

**New Workflow for Complex Changes:**

1.  **Trigger:** `utils.py` changes (function signature updated).
2.  **Graph Lookup:** System queries `CodeGraph`: "Who imports `utils.py`?" -\> Returns 200 files.
3.  **Impact Analysis:** System filters those 200 files. "Which ones actually use the *changed function*?" -\> Reduces to 15 files.
4.  **Batching:** Instead of 15 individual events, create one `BatchFixJob`.
5.  **Skeleton Context:** When fixing File \#1, the LLM receives `utils.py` as a **Skeleton** (signatures only), not raw text. This fits easily in small context windows.

-----

### New Taskcards (Phase 3 - Scalability Layer)

#### TASKCARD-027: Code Graph & Dependency Indexer (4h)

**Goal:** Build an in-memory graph of the codebase to replace fragile `grep` searches.
**Technology:** `networkx` + Python `ast`.

**Implementation Strategy:**

```python
# src/graph/indexer.py
import ast
import networkx as nx

class CodeGraph:
    def __init__(self):
        self.graph = nx.DiGraph()

    def build_index(self, root_dir: Path):
        """Walks repo and builds import graph."""
        for file in root_dir.glob('**/*.py'):
            tree = ast.parse(file.read_text())
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    # Add edge: file -> imported_module
                    self.graph.add_edge(str(file), self._resolve_import(node))

    def get_impacted_files(self, changed_file: str) -> List[str]:
        """Find all files that depend on the changed file."""
        return list(self.graph.predecessors(str(changed_file)))
```

#### TASKCARD-028: Semantic RAG with ChromaDB (4h)

**Goal:** Index docstrings and signatures so the LLM can "look up" how to use a function without reading its source code.
**Technology:** `chromadb` (local, no API cost).

**Implementation Strategy:**

  - **Indexing:** On file save, parse AST -\> extract functions -\> generate embedding -\> store in Chroma.
  - **Retrieval:** When fixing a file, query Chroma: "Show me the signature for `process_data`."
  - **Benefit:** Allows fixing a file that depends on 50 other modules without loading 50 files into context.

#### TASKCARD-029: Context Skeletonizer (3h)

**Goal:** Drastically reduce token usage for context files.
**Concept:** When `File A` is context for fixing `File B`, we don't need `File A`'s implementation details.

**Implementation:**

```python
# src/context/skeletonizer.py
class Skeletonizer:
    def make_skeleton(self, code: str) -> str:
        """Removes function bodies, keeps signatures + docstrings."""
        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Replace body with '...'
                node.body = [ast.Expr(value=ast.Constant(value=...))]
        return ast.unparse(tree)
```

**Impact:** A 500-line file becomes \~50 tokens of context.

-----

### Updated "Global Configuration" for Scale

Add these settings to `global.yaml` to control this new behavior:

```yaml
scale:
  # Enable graph analysis for projects > 50 files
  use_graph_index: true
  
  # Use RAG for context retrieval instead of full file loading
  use_rag_context: true
  
  # When sending context files, strip function bodies?
  skeletonize_context: true
  
  # Maximum files to fix in parallel (batch size)
  max_parallel_fixes: 5
```

### Recommendation

**Accept the plan with the addition of Taskcards 027, 028, and 029.** These three tasks specifically address your "huge project" concern by changing the fundamental approach from **"Read Everything"** (which fails at scale) to **"Map and Retrieve"** (which scales indefinitely).

Would you like me to integrate these specific Taskcards into the document as "Phase 3: Hyperscale & Complexity"?