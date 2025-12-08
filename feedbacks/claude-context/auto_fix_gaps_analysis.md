# Auto-Fix Code Plan - Critical Gap Analysis
## Focus: Large Project Scalability & Context Management

**Document Version:** 1.0  
**Date:** 2025-12-05  
**Review Status:** 🔴 CRITICAL GAPS IDENTIFIED  
**Reviewed Plan Version:** 3.3 (72 hours estimated)

---

## Executive Summary

Your plan is **architecturally sound** for small-to-medium projects (10-50 files), but has **critical scalability gaps** for large projects with hundreds of files and limited context windows. The system will struggle or fail in realistic enterprise scenarios.

### The Core Problem You Need to Solve

**Scenario:** Project with 300 Python files, 450 test files  
**Trigger:** Modify `core/auth.py` - change function signature  
**Current Plan Behavior:**
1. ContextExtractor loads `auth.py` AST (~2K tokens)
2. Finds 3 related imports (~6K tokens total)
3. WF-3 triggers reverse dependency search across ALL 750 files (expensive!)
4. Finds 47 files that import `auth.py`
5. **FAILS:** Cannot fit 47 files + full context in 32K context window
6. **NO STRATEGY** for selecting which of the 47 files are most critical

**Result:** System either crashes, produces incomplete fixes, or makes random selections leading to broken code.

---

## 🔴 Critical Gap #1: No Project-Wide Index

### What's Missing

The plan relies on **runtime AST parsing** every time a file changes. For large projects:

**Problem:**
```python
# Current approach in ContextExtractor
def extract_python_context(self, file_path: Path) -> FileContext:
    content = file_path.read_text()  # Read full file
    tree = ast.parse(content)        # Parse every time
    # Extract imports, classes, functions...
```

**Scaling Issues:**
- 300 files × 300 lines average = 90K lines to parse on EVERY change
- No caching of AST results
- No pre-computed project structure
- Reverse dependency search is O(n) - grep through ALL files every time

### What's Needed: Persistent Project Index

**Build a lightweight index once, update incrementally:**

```python
# .autofix/project_index.json (generated once, updated on changes)
{
  "version": "1.0",
  "last_updated": "2025-12-05T10:30:00Z",
  "files": {
    "src/core/auth.py": {
      "size_lines": 245,
      "functions": ["authenticate", "verify_token", "refresh_session"],
      "classes": ["AuthHandler", "TokenManager"],
      "imports": ["jwt", "hashlib", "src.core.base"],
      "exported": ["AuthHandler", "authenticate"],
      "signature_hash": "a4f3d2c1...",  # Detect signature changes
      "test_files": ["tests/test_auth.py", "tests/integration/test_auth_flow.py"],
      "imported_by": [  # REVERSE DEPENDENCIES - pre-computed!
        "src/api/routes.py",
        "src/middleware/auth_middleware.py",
        "tests/test_auth.py"
      ],
      "last_modified": "2025-12-05T09:15:00Z"
    },
    "src/api/routes.py": {
      "size_lines": 450,
      "functions": ["get_user", "create_user", "login"],
      "imports": ["src.core.auth", "src.db.models"],
      "imported_by": ["src/main.py", "tests/test_routes.py"],
      // ... more metadata
    }
  },
  "dependency_graph": {
    "src.core.auth": {
      "imports": ["jwt", "src.core.base"],
      "imported_by": ["src.api.routes", "src.middleware.auth_middleware"],
      "distance_from_root": 2  # For prioritization
    }
  }
}
```

**Benefits:**
- Reverse dependency lookup: O(1) instead of O(n)
- Fast file selection based on pre-computed importance
- No repeated AST parsing
- Can track signature changes via hash comparison

**Implementation:**
```python
class ProjectIndex:
    def __init__(self, project_root: Path):
        self.index_path = project_root / '.autofix' / 'project_index.json'
        self.index = self._load_or_build_index()
    
    def get_reverse_deps(self, file_path: Path) -> List[Path]:
        """O(1) lookup instead of O(n) grep."""
        module_key = str(file_path)
        return self.index['files'][module_key]['imported_by']
    
    def get_priority_score(self, file_path: Path) -> float:
        """Calculate importance for context selection."""
        metadata = self.index['files'][str(file_path)]
        return (
            len(metadata['imported_by']) * 2 +  # More reverse deps = more important
            (1.0 / metadata['distance_from_root']) +  # Closer to root = more central
            len(metadata['functions']) * 0.1  # Complexity indicator
        )
    
    def update_file(self, file_path: Path):
        """Incremental update - only reparse changed file."""
        # Parse just this file
        # Update reverse deps for its imports
        # Save index
```

**Effort:** +6 hours (TASKCARD-027: Project Indexer)

---

## 🔴 Critical Gap #2: No Intelligent File Selection Strategy

### What's Missing

When context is limited and 47 files import `auth.py`, **which files should be included in the LLM context?**

**Current Plan:** No strategy specified. The system will either:
1. Try to load all 47 files → context overflow → crash
2. Load first N files arbitrarily → miss critical files → broken code
3. Fail with generic "context too large" error

### What's Needed: Smart File Selection Algorithm

**Hierarchical Context Loading Strategy:**

```python
class ContextBudget:
    """Manage context window allocation."""
    
    def __init__(self, max_tokens: int = 32000):
        self.max_tokens = max_tokens
        self.reserved_for_output = 4096
        self.available = max_tokens - self.reserved_for_output
        self.allocated = 0
    
    def can_afford(self, tokens: int) -> bool:
        return (self.allocated + tokens) < self.available

class SmartFileSelector:
    """Select most important files for limited context."""
    
    def select_files_for_fix(
        self,
        primary_file: Path,
        violation_type: str,
        context_budget: ContextBudget,
        index: ProjectIndex
    ) -> Dict[str, List[Path]]:
        """
        Progressive file selection strategy:
        
        Priority Tiers:
        1. PRIMARY: The file being fixed (always included)
        2. CRITICAL: Direct dependencies (imports)
        3. HIGH: Reverse dependencies (files that import this)
        4. MEDIUM: Test files for primary file
        5. LOW: Transitive dependencies
        
        For each tier, select by priority score until budget exhausted.
        """
        
        selected = {
            'primary': [primary_file],  # Always include
            'direct_deps': [],
            'reverse_deps': [],
            'tests': [],
            'transitive': []
        }
        
        # Load primary file (full content)
        primary_tokens = self._estimate_file_tokens(primary_file, detail='full')
        context_budget.allocated += primary_tokens
        
        # Tier 2: Direct dependencies (summaries first)
        direct_deps = index.get_direct_dependencies(primary_file)
        for dep in self._sort_by_priority(direct_deps, index):
            # Load summary (signatures only, no implementations)
            summary_tokens = self._estimate_file_tokens(dep, detail='summary')
            
            if context_budget.can_afford(summary_tokens):
                selected['direct_deps'].append(dep)
                context_budget.allocated += summary_tokens
            else:
                break
        
        # Tier 3: Reverse dependencies (CRITICAL for signature changes)
        if violation_type in ['signature_change', 'function_removed']:
            reverse_deps = index.get_reverse_deps(primary_file)
            
            # Sort by priority: files with most usage of changed function
            prioritized = self._prioritize_by_usage(
                reverse_deps, 
                primary_file,
                violation_type
            )
            
            for rdep in prioritized[:10]:  # Top 10 max
                summary_tokens = self._estimate_file_tokens(rdep, detail='summary')
                
                if context_budget.can_afford(summary_tokens):
                    selected['reverse_deps'].append(rdep)
                    context_budget.allocated += summary_tokens
                else:
                    break
        
        # Tier 4: Test files (summaries)
        test_files = index.get_test_files(primary_file)
        for test in test_files[:3]:  # Top 3 test files
            summary_tokens = self._estimate_file_tokens(test, detail='summary')
            
            if context_budget.can_afford(summary_tokens):
                selected['tests'].append(test)
                context_budget.allocated += summary_tokens
            else:
                break
        
        return selected
    
    def _estimate_file_tokens(self, file_path: Path, detail: str) -> int:
        """Estimate tokens for file at given detail level."""
        metadata = self.index.get_file_metadata(file_path)
        
        if detail == 'full':
            return metadata['size_lines'] * 5  # Rough estimate
        elif detail == 'summary':
            # Just signatures, no implementations
            num_functions = len(metadata['functions'])
            num_classes = len(metadata['classes'])
            return (num_functions * 10) + (num_classes * 20) + 50
        else:  # 'minimal'
            return 20  # Just file name and purpose
    
    def _prioritize_by_usage(
        self,
        files: List[Path],
        changed_file: Path,
        change_type: str
    ) -> List[Path]:
        """
        Prioritize files by how heavily they use the changed file.
        
        For signature changes, prioritize files that:
        1. Call the changed function multiple times
        2. Are in critical paths (main.py, api routes)
        3. Are themselves heavily imported (high centrality)
        """
        scores = {}
        changed_functions = self.index.get_functions(changed_file)
        
        for file in files:
            score = 0
            content = file.read_text()
            
            # Count usage of changed functions
            for func in changed_functions:
                score += content.count(f"{func}(")
            
            # Boost for critical files
            if 'main.py' in str(file) or 'api/' in str(file):
                score *= 2
            
            # Boost for highly imported files
            score += len(self.index.get_reverse_deps(file)) * 0.5
            
            scores[file] = score
        
        return sorted(files, key=lambda f: scores[f], reverse=True)
```

**Benefits:**
- Never exceeds context budget
- Prioritizes most critical files
- Loads files at appropriate detail level (full vs summary)
- Transparent why files were included/excluded

**Effort:** +8 hours (TASKCARD-028: Smart File Selector)

---

## 🔴 Critical Gap #3: No File Summary Mechanism

### What's Missing

Current `ContextExtractor` has only two modes:
1. **Full file** - entire content (~2000+ tokens for 300-line file)
2. **Skip file** - not included

No middle ground for large projects.

### What's Needed: Multi-Level File Summaries

**Generate lightweight summaries offline:**

```python
class FileSummaryGenerator:
    """Generate compact summaries of files for context inclusion."""
    
    def generate_summary(self, file_path: Path, level: str) -> str:
        """
        Generate summary at specified detail level.
        
        Levels:
        - 'minimal': File purpose (1 line, ~20 tokens)
        - 'signatures': Function/class signatures only (~100-200 tokens)
        - 'annotated': Signatures + docstrings (~300-500 tokens)
        - 'full': Complete implementation (full file size)
        """
        
        if level == 'minimal':
            return self._generate_minimal(file_path)
        elif level == 'signatures':
            return self._generate_signatures(file_path)
        elif level == 'annotated':
            return self._generate_annotated(file_path)
        else:
            return file_path.read_text()
    
    def _generate_signatures(self, file_path: Path) -> str:
        """Extract just function/class signatures."""
        tree = ast.parse(file_path.read_text())
        
        signatures = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                args = ', '.join(self._format_arg(arg) for arg in node.args.args)
                return_type = self._get_return_type(node)
                signatures.append(f"def {node.name}({args}) -> {return_type}")
            
            elif isinstance(node, ast.ClassDef):
                methods = []
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        args = ', '.join(self._format_arg(arg) for arg in item.args.args)
                        methods.append(f"    def {item.name}({args})")
                
                signatures.append(f"class {node.name}:")
                signatures.extend(methods)
        
        return '\n'.join(signatures)
    
    def _generate_minimal(self, file_path: Path) -> str:
        """One-line summary of file purpose."""
        # Extract from module docstring or DOCGEN marker
        tree = ast.parse(file_path.read_text())
        docstring = ast.get_docstring(tree)
        
        if docstring:
            # Take first line only
            return f"{file_path.name}: {docstring.split('\n')[0]}"
        
        # Fallback: list main exports
        exports = self._get_exports(tree)
        return f"{file_path.name}: Defines {', '.join(exports[:3])}"
```

**Example Output:**

**Minimal (~20 tokens):**
```
auth.py: Authentication and session management utilities
```

**Signatures (~150 tokens):**
```python
# auth.py
def authenticate(username: str, password: str) -> TokenPair
def verify_token(token: str) -> bool
def refresh_session(refresh_token: str) -> TokenPair

class AuthHandler:
    def __init__(self, config: Config)
    def login(self, credentials: Credentials) -> Session
    def logout(self, session_id: str) -> None
```

**Annotated (~400 tokens):**
```python
# auth.py
def authenticate(username: str, password: str) -> TokenPair:
    """Authenticate user and return access + refresh tokens."""

def verify_token(token: str) -> bool:
    """Verify JWT token signature and expiration."""

def refresh_session(refresh_token: str) -> TokenPair:
    """Exchange refresh token for new access token pair."""

class AuthHandler:
    """Main authentication handler with session management."""
    def login(self, credentials: Credentials) -> Session:
        """Authenticate and create new session."""
    def logout(self, session_id: str) -> None:
        """Terminate active session."""
```

**Benefits:**
- Can include 20-30 files as signatures vs 3-5 full files
- LLM still understands project structure
- Drill down to full content only for critical files
- Massive token savings

**Effort:** +4 hours (TASKCARD-029: File Summary Generator)

---

## 🔴 Critical Gap #4: No Progressive Context Loading

### What's Missing

Current approach is **all-or-nothing**:
1. Load all context at once
2. Generate fix
3. Done

**Problem:** For complex changes requiring 30+ files, this fails.

### What's Needed: Multi-Pass Context Assembly

**Agent-based progressive refinement:**

```python
class ProgressiveContextAssembler:
    """Build context across multiple passes."""
    
    def assemble_context_for_fix(
        self,
        primary_file: Path,
        violation: Dict,
        max_passes: int = 3
    ) -> FixContext:
        """
        Pass 1: Discovery (10-15% budget)
        - Load project index
        - Identify affected files
        - Load minimal summaries
        
        Pass 2: Analysis (30-40% budget)
        - Load full primary file
        - Load signature-level deps
        - Identify modification points
        
        Pass 3: Implementation (remaining budget)
        - Load full content of files to modify
        - Keep signatures of related files
        - Generate fixes
        """
        
        context = FixContext(max_tokens=32000)
        
        # Pass 1: Discovery
        context.add_minimal_summary(primary_file)
        affected_files = self.index.find_affected_files(
            primary_file, 
            violation['type']
        )
        for f in affected_files[:20]:  # Cap at 20
            context.add_minimal_summary(f)
        
        # Analyze what was discovered
        modification_candidates = self._analyze_summaries(context)
        
        # Pass 2: Detailed Analysis
        context.upgrade_to_signatures(primary_file)  # Replace minimal with signatures
        for f in modification_candidates[:5]:  # Top 5 most critical
            context.upgrade_to_signatures(f)
        
        # Identify exact modification points
        exact_modifications = self._identify_exact_changes(context, violation)
        
        # Pass 3: Full Content for Implementation
        context.upgrade_to_full(primary_file)  # Replace signatures with full content
        for f in exact_modifications:
            context.upgrade_to_full(f)
        
        return context
    
    def _analyze_summaries(self, context: FixContext) -> List[Path]:
        """Lightweight LLM call to analyze summaries and identify critical files."""
        prompt = f"""
        Given these file summaries, which files are most critical for fixing this violation?
        
        Primary file: {context.primary_file}
        Violation: {context.violation}
        
        File summaries:
        {context.render_summaries()}
        
        Return top 5 files that need detailed analysis, ranked by importance.
        """
        
        # Use fast, cheap model for analysis (Ollama qwen2.5-coder:7b)
        response = self.llm.generate(prompt, model='fast')
        return self._parse_file_list(response)
```

**Benefits:**
- Works with 100+ file projects
- Spends tokens wisely on most critical files
- Can handle fixes spanning 10+ files
- Gracefully degrades with context limits

**Effort:** +10 hours (TASKCARD-030: Progressive Context Assembly)

---

## 🔴 Critical Gap #5: No Caching Strategy

### What's Missing

Every file change triggers:
1. Re-parse ALL related files
2. Re-extract context
3. Re-format for LLM

**For a 300-file project, this is 10-30 seconds PER CHANGE.**

### What's Needed: Multi-Layer Caching

```python
class ContextCache:
    """Cache parsed AST and formatted context."""
    
    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir / '.autofix' / 'cache'
        self.cache_dir.mkdir(exist_ok=True)
    
    def get_cached_ast(self, file_path: Path) -> Optional[ast.AST]:
        """Get cached AST if file hasn't changed."""
        cache_key = self._get_cache_key(file_path)
        cache_file = self.cache_dir / f"{cache_key}.ast.pkl"
        
        if not cache_file.exists():
            return None
        
        # Check if source file modified after cache
        if file_path.stat().st_mtime > cache_file.stat().st_mtime:
            return None
        
        with open(cache_file, 'rb') as f:
            return pickle.load(f)
    
    def cache_ast(self, file_path: Path, tree: ast.AST):
        """Cache parsed AST."""
        cache_key = self._get_cache_key(file_path)
        cache_file = self.cache_dir / f"{cache_key}.ast.pkl"
        
        with open(cache_file, 'wb') as f:
            pickle.dump(tree, f)
    
    def get_cached_summary(self, file_path: Path, level: str) -> Optional[str]:
        """Get cached summary at specified detail level."""
        cache_key = self._get_cache_key(file_path)
        cache_file = self.cache_dir / f"{cache_key}.{level}.txt"
        
        if not cache_file.exists():
            return None
        
        if file_path.stat().st_mtime > cache_file.stat().st_mtime:
            return None
        
        return cache_file.read_text()
```

**Cache Hierarchy:**
```
.autofix/cache/
├── project_index.json          # Persistent project structure
├── auth_a4f3d2c1.ast.pkl      # Cached AST for auth.py
├── auth_a4f3d2c1.minimal.txt  # Minimal summary
├── auth_a4f3d2c1.sigs.txt     # Signature-level summary
├── routes_b5e2c4d3.ast.pkl    # Cached AST for routes.py
└── ...
```

**Benefits:**
- File watcher latency: 30s → 2s
- Only re-parse changed files
- Summaries generated once
- Index updated incrementally

**Effort:** +3 hours (TASKCARD-031: Context Caching)

---

## 🟡 Medium Gap #6: No Batching Strategy for Large Fixes

### What's Missing

When 47 files need updating (signature change), current plan will:
1. Queue 47 separate fix events
2. Process sequentially
3. Each fix generates without knowledge of others
4. Risk: Inconsistent fixes across files

### What's Needed: Batch Fix Coordinator

```python
class BatchFixCoordinator:
    """Coordinate related fixes across multiple files."""
    
    def plan_multi_file_fix(
        self,
        trigger_file: Path,
        affected_files: List[Path],
        change_summary: str
    ) -> BatchFixPlan:
        """
        Plan fixes for all affected files as one operation.
        
        Benefits:
        - Consistent fixes (all files use same new signature)
        - Can split across multiple LLM calls if needed
        - Atomic rollback if any fail
        """
        
        # Group files by context budget
        batches = self._split_into_context_batches(affected_files)
        
        plan = BatchFixPlan(
            trigger_file=trigger_file,
            change_summary=change_summary,
            batches=[]
        )
        
        for batch in batches:
            plan.batches.append(
                FixBatch(
                    files=batch,
                    context_budget=32000,
                    shared_context={
                        'trigger_file': trigger_file,
                        'change_summary': change_summary,
                        'new_signature': self._extract_new_signature(trigger_file)
                    }
                )
            )
        
        return plan
    
    def execute_batch_plan(self, plan: BatchFixPlan) -> BatchFixResult:
        """Execute all batches, rollback if any fail."""
        snapshot_ids = []
        
        for batch in plan.batches:
            # Create snapshots for all files in batch
            for file in batch.files:
                snapshot_ids.append(self.git.create_snapshot(file))
            
            # Generate fixes for entire batch in one LLM call
            fixes = self._generate_batch_fixes(batch)
            
            # Validate all fixes
            if not self._validate_batch(fixes):
                # Rollback all
                for snapshot_id in snapshot_ids:
                    self.git.rollback_snapshot(snapshot_id)
                return BatchFixResult(success=False, reason="Validation failed")
            
            # Apply all fixes in batch
            for fix in fixes:
                self._apply_fix(fix)
        
        return BatchFixResult(success=True)
```

**Effort:** +6 hours (TASKCARD-032: Batch Fix Coordinator)

---

## 🟡 Medium Gap #7: No Test-Specific Context

### What's Missing

When fixing tests, context includes the full source file being tested. For large modules (500+ lines), this exceeds context budget.

### What's Needed: Targeted Test Context

```python
class TestContextExtractor:
    """Extract only relevant portions of source for test fixes."""
    
    def extract_test_context(self, test_file: Path) -> TestContext:
        """
        For test_auth.py:
        1. Parse test file to find tested functions (test_authenticate, test_verify_token)
        2. Extract ONLY those functions from source (not entire auth.py)
        3. Include their dependencies
        """
        
        tested_functions = self._find_tested_functions(test_file)
        source_file = self._find_source_file(test_file)
        
        context = TestContext()
        
        # Load only tested portions of source
        for func_name in tested_functions:
            func_ast = self._extract_function(source_file, func_name)
            context.add_source_function(func_ast)
        
        # Load full test file
        context.add_test_file(test_file)
        
        return context
```

**Benefits:**
- Can fix tests for 1000-line source files
- Focused context = better fixes
- Much cheaper token-wise

**Effort:** +4 hours (TASKCARD-033: Test Context Extractor)

---

## Summary Table: Critical Gaps vs Current Plan

| Gap # | Issue | Current Plan | Impact | Fix Effort | Priority |
|-------|-------|--------------|---------|------------|----------|
| **#1** | No project index | Runtime AST parsing every time | O(n) operations, slow for 100+ files | +6h (TASKCARD-027) | 🔴 CRITICAL |
| **#2** | No file selection | Arbitrary or crash when too many files | Broken fixes or system failure | +8h (TASKCARD-028) | 🔴 CRITICAL |
| **#3** | No file summaries | Only full-file or nothing | 5-10x worse context utilization | +4h (TASKCARD-029) | 🔴 CRITICAL |
| **#4** | No progressive loading | All-or-nothing context | Can't handle complex multi-file changes | +10h (TASKCARD-030) | 🔴 CRITICAL |
| **#5** | No caching | Re-parse everything on every change | 10-30s latency for large projects | +3h (TASKCARD-031) | 🔴 CRITICAL |
| **#6** | No batch coordination | Sequential uncoordinated fixes | Inconsistent fixes across related files | +6h (TASKCARD-032) | 🟡 MEDIUM |
| **#7** | No test-specific context | Full source in context for tests | Can't fix tests for large modules | +4h (TASKCARD-033) | 🟡 MEDIUM |

**Additional Implementation Effort:** **41 hours** (31h critical + 10h medium)

**Revised Total:** 72h (current) + 41h (gaps) = **113 hours ideal-case**  
**Real-world estimate:** 113h × 1.5-2 = **170-226 hours**

---

## Recommended Architecture Updates

### Phase 1 Addition: Project Indexer (REQUIRED)

Before any auto-fixing can work at scale:

```python
# Run once on project setup
autofix init

# This builds:
# - .autofix/project_index.json (persistent structure)
# - .autofix/cache/ directory (AST and summary cache)
# - Dependency graph (forward and reverse)
```

**Without this, the system cannot handle projects >50 files reliably.**

### Modify TASKCARD-005: Context Extraction

**Current:**
```python
class ContextExtractor:
    def extract_python_context(self, file_path: Path) -> FileContext:
        # Parse file
        # Extract AST
        # Find related files via imports
```

**Should Be:**
```python
class ContextExtractor:
    def __init__(self, project_index: ProjectIndex, cache: ContextCache):
        self.index = project_index  # Pre-built index
        self.cache = cache  # AST/summary cache
    
    def extract_context_for_fix(
        self,
        file_path: Path,
        violation: Dict,
        context_budget: ContextBudget
    ) -> SmartContext:
        """
        1. Load file metadata from index (instant, O(1))
        2. Check cache for AST (skip parsing if available)
        3. Use SmartFileSelector to choose related files
        4. Load files at appropriate detail level
        5. Return context that fits in budget
        """
```

### New Core Component: Context Intelligence Layer

```
┌─────────────────────────────────────────────────────┐
│            Context Intelligence Layer                │
├─────────────────────────────────────────────────────┤
│                                                       │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────┐│
│  │   Project    │  │    Smart     │  │  Summary   ││
│  │   Indexer    │◄─┤   Selector   │◄─┤ Generator  ││
│  │              │  │              │  │            ││
│  └──────┬───────┘  └──────┬───────┘  └─────┬──────┘│
│         │                 │                  │       │
│         └─────────────────┼──────────────────┘       │
│                           │                          │
│                    ┌──────▼──────┐                   │
│                    │   Context   │                   │
│                    │   Cache     │                   │
│                    └─────────────┘                   │
│                                                       │
└───────────────────────────────────────────────────────┘
                        │
                        ▼
            ┌───────────────────────┐
            │   Existing Pipeline   │
            │  (File Watcher,       │
            │   Validator,          │
            │   Fix Generator)      │
            └───────────────────────┘
```

**This layer must exist BEFORE the rest of the system can scale.**

---

## Proof-of-Concept Test Scenarios

To validate the architecture handles large projects:

### Test 1: 300-File Project Initialization
```bash
# Clone large open-source project
git clone https://github.com/psf/requests  # 100+ files
cd requests

# Initialize auto-fix
autofix init

# Verify:
# - Index built in <10 seconds
# - Reverse deps computed correctly
# - Cache directory created
```

### Test 2: Signature Change Cascade
```bash
# Modify a core utility function
# Example: Change requests.sessions.Session.__init__ signature

# Expected behavior:
# 1. Index identifies 47 files that import Session
# 2. SmartSelector prioritizes top 10 by usage
# 3. Generates fixes for top 10
# 4. Warns about remaining 37 files
# 5. Provides list for manual review
```

### Test 3: Context Budget Stress Test
```bash
# Trigger fix that needs 20 files of context
# With 32K context limit

# Verify:
# - Primary file loaded at full detail
# - 15 files loaded as signatures
# - 4 files loaded as minimal summaries
# - Total <28K tokens
# - Fix is correct despite reduced context
```

### Test 4: Cache Performance
```bash
# Make 10 consecutive small changes

# First change: Cold cache, 10-15s latency
# Changes 2-10: Warm cache, <2s latency

# Verify cache hit rate >90%
```

---

## Decision Point: What to Do Next

You have **three options**:

### Option A: Build MVP Without Scale (NOT RECOMMENDED)

**Keep current plan, test only on small projects (<50 files)**

❌ **Cons:**
- Won't work for your real use case (hundreds of files)
- Will need complete rewrite when you scale
- Risk wasting 72 hours on non-scalable architecture

✅ **Pros:**
- Faster initial implementation
- Proves core concepts

### Option B: Add Critical Scaling Features (RECOMMENDED)

**Add TASKCARDs 027-031 (+31h critical) to current plan**

✅ **Pros:**
- Works for projects of any size
- Future-proof architecture
- Still achievable in reasonable time (103h ideal, 155-206h real)
- Addresses your core concern

❌ **Cons:**
- Longer implementation time
- More complex initial architecture

**Recommended Path:**
1. Phase 1A: Project Infrastructure (18h)
   - TASKCARD-027: Project Indexer (6h)
   - TASKCARD-028: Smart File Selector (8h)
   - TASKCARD-031: Context Caching (3h)

2. Phase 1B: Original MVP (26.5h)
   - All current TASKCARDs 000-010

3. Phase 2: Enhanced Context (14h)
   - TASKCARD-029: File Summary Generator (4h)
   - TASKCARD-030: Progressive Context Assembly (10h)

4. Phase 3: Production Features (as in current plan)

### Option C: Prototype First, Then Rebuild

**Build current MVP, test on real projects, rebuild based on learnings**

⚠️ **Cons:**
- Will definitely need rebuild (predicted failure modes are clear)
- Risk of abandoned project if rebuild seems too large
- Longer total time (72h + 41h + debugging/refactoring)

✅ **Pros:**
- Learn by doing
- May discover issues not predicted here
- Validations can be built incrementally

---

## Conclusion

Your v3.3 plan is **architecturally strong** for the features it covers, but **fundamentally misses the scalability requirements** you're concerned about. 

**The system WILL fail on projects with hundreds of files** without:
1. Project-wide indexing
2. Smart file selection
3. Multi-level summaries
4. Progressive context loading
5. Aggressive caching

**My Recommendation:** Add the 5 critical TASKCARDs (+31h) BEFORE starting implementation. This adds 43% more time but makes the difference between a system that works only on toy projects vs one that scales to enterprise codebases.

**Alternative:** Build a **spike/prototype** in 1 week to validate the approach on a real 200-file project, then commit to full implementation with scaling features.

The gaps are **fixable** with additional design work, but they're **not optional** if you want to handle large projects reliably.
