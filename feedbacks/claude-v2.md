Let me review your updated plan thoroughly, with special attention to the large project scalability concerns.Let me look at the new enterprise integration sections and see how large projects are currently handled:Now I have a comprehensive view of your updated plan. I can see the enterprise integration additions (AD-11 through AD-14, TASKCARD-023 through TASKCARD-026) are well thought out. However, you've identified the **critical gap** that remains: **scalability for large projects with hundreds of files and limited context models**.

Let me provide a thorough analysis of this gap and a bulletproof solution.

---

## Critical Gap Analysis: Large Project Scalability

### What the Current Plan Has

| Component | Current State | Problem for Large Projects |
|-----------|--------------|---------------------------|
| **Reverse Dependency Search** (WF-3) | `glob('**/*.py')` + regex scan | O(n) scan of entire codebase on EVERY change |
| **Context Extraction** | Extracts functions, classes, imports | No prioritization—dumps everything into prompt |
| **Test File Discovery** | Tries 4 hardcoded patterns | Won't find `tests/unit/api/test_user_auth.py` |
| **Related Files** | Not implemented | Can't discover `docs/api/users.md` needs update |
| **Context Truncation** (AD-12) | "Smart truncation" mentioned | No actual algorithm for WHAT to keep |

### What Happens with 500+ Files

```
Developer modifies: src/core/auth/user_manager.py

Current system attempts:
1. Scan 500 .py files with regex → 15-30 seconds
2. Find 47 files that import user_manager
3. Extract context from user_manager.py (2000 lines)
4. Send to 128K context model → OVERFLOW
5. Context truncation kicks in → loses critical information
6. LLM generates broken fix
```

**Result**: Slow, inaccurate, and frustrating.

---

## Recommended Solution: Project Intelligence Layer

I recommend adding a new architectural decision and taskcard specifically for this:

### AD-15: Project Intelligence & Indexing System

**Problem**: Current system performs O(n) scans for every file change and has no intelligent context selection for limited-context models.

**Decision**: Implement a **persistent project index** with:
1. Pre-computed dependency graph (updated incrementally)
2. Symbol-level mapping (function → file, class → file)
3. Semantic chunking for large files
4. Priority-based context assembly for limited models

---

### Architecture: Project Intelligence Layer

```
┌─────────────────────────────────────────────────────────────────┐
│                    Project Intelligence Layer                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌─────────────────┐    ┌──────────────────┐    ┌─────────────┐ │
│  │  Project Index  │───▶│ Dependency Graph │───▶│ Symbol Map  │ │
│  │  (SQLite/JSON)  │    │   (NetworkX)     │    │  (AST-based)│ │
│  └────────┬────────┘    └────────┬─────────┘    └──────┬──────┘ │
│           │                      │                      │        │
│           ▼                      ▼                      ▼        │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                   Context Assembler                          ││
│  │  • Priority scoring for each context piece                  ││
│  │  • Token budget management                                  ││
│  │  • Semantic chunking for large files                        ││
│  │  • Guaranteed inclusion of critical sections                ││
│  └─────────────────────────────────────────────────────────────┘│
│                              │                                    │
│                              ▼                                    │
│           ┌────────────────────────────────────┐                 │
│           │     Optimized Prompt (within budget)│                 │
│           └────────────────────────────────────┘                 │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

### TASKCARD-027: Project Intelligence & Scalable Context (8h)

**Priority**: 🔴 CRITICAL (Required for large project support)  
**Estimated Effort**: 8 hours  
**Impact**: Enables system to work efficiently with 100s of files and limited context models

---

#### Task 27.1: Project Indexer (3h)

**File**: `src/intelligence/project_indexer.py`

```python
"""Project indexing for fast dependency lookup and context discovery."""

import ast
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Set, Optional
from dataclasses import dataclass, asdict
from datetime import datetime

@dataclass
class FileIndex:
    """Index entry for a single file."""
    path: str
    hash: str  # Content hash for change detection
    last_indexed: float
    
    # Symbols defined in this file
    functions: List[str]
    classes: List[str]
    exports: List[str]  # __all__ or public names
    
    # Dependencies
    imports_from: List[str]  # Modules this file imports
    imported_by: List[str]  # Modules that import this file (reverse deps)
    
    # Test mapping
    test_files: List[str]  # Known test files for this module
    
    # Documentation mapping
    doc_files: List[str]  # Related doc files (discovered by naming convention)

@dataclass 
class SymbolIndex:
    """Maps symbols to their locations."""
    name: str
    type: str  # 'function' | 'class' | 'constant'
    file: str
    line_start: int
    line_end: int
    signature: Optional[str]  # For functions: the signature string
    docstring: Optional[str]

class ProjectIndexer:
    """Builds and maintains project index for fast lookups."""
    
    def __init__(self, project_root: Path, config: Dict):
        self.project_root = project_root
        self.config = config
        self.db_path = project_root / '.autofix' / 'index.db'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self._init_db()
        
    def _init_db(self):
        """Initialize SQLite schema for project index."""
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS files (
                path TEXT PRIMARY KEY,
                hash TEXT,
                last_indexed REAL,
                functions TEXT,  -- JSON array
                classes TEXT,    -- JSON array
                exports TEXT,    -- JSON array
                imports_from TEXT,  -- JSON array
                imported_by TEXT,   -- JSON array (updated during graph build)
                test_files TEXT,    -- JSON array
                doc_files TEXT      -- JSON array
            );
            
            CREATE TABLE IF NOT EXISTS symbols (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                type TEXT,
                file TEXT,
                line_start INTEGER,
                line_end INTEGER,
                signature TEXT,
                docstring TEXT,
                FOREIGN KEY (file) REFERENCES files(path)
            );
            
            CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);
            CREATE INDEX IF NOT EXISTS idx_symbols_file ON symbols(file);
            CREATE INDEX IF NOT EXISTS idx_files_imports ON files(imports_from);
        """)
        conn.close()
    
    def build_full_index(self) -> Dict[str, int]:
        """Build complete project index. Run on first use or manually."""
        stats = {'files': 0, 'symbols': 0, 'skipped': 0}
        
        python_files = list(self.project_root.glob('**/*.py'))
        python_files = [f for f in python_files if not self._should_skip(f)]
        
        conn = sqlite3.connect(self.db_path)
        
        for file_path in python_files:
            try:
                self._index_file(file_path, conn)
                stats['files'] += 1
            except Exception as e:
                logger.warning(f"Failed to index {file_path}: {e}")
                stats['skipped'] += 1
        
        # Build reverse dependency graph
        self._build_reverse_deps(conn)
        
        # Discover test file mappings
        self._discover_test_mappings(conn)
        
        # Discover doc file mappings
        self._discover_doc_mappings(conn)
        
        conn.commit()
        conn.close()
        
        return stats
    
    def update_incremental(self, changed_files: List[Path]) -> None:
        """Incrementally update index for changed files only."""
        conn = sqlite3.connect(self.db_path)
        
        for file_path in changed_files:
            if not file_path.exists():
                # File deleted
                self._remove_from_index(file_path, conn)
            else:
                # File modified
                current_hash = self._hash_file(file_path)
                stored_hash = self._get_stored_hash(file_path, conn)
                
                if current_hash != stored_hash:
                    self._index_file(file_path, conn)
                    # Update reverse deps for affected files
                    self._update_reverse_deps_for_file(file_path, conn)
        
        conn.commit()
        conn.close()
    
    def _index_file(self, file_path: Path, conn: sqlite3.Connection) -> None:
        """Index a single Python file."""
        content = file_path.read_text()
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return  # Skip files with syntax errors
        
        # Extract symbols
        functions = []
        classes = []
        symbols = []
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                functions.append(node.name)
                symbols.append(SymbolIndex(
                    name=node.name,
                    type='function',
                    file=str(file_path.relative_to(self.project_root)),
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    signature=self._extract_signature(node),
                    docstring=ast.get_docstring(node)
                ))
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
                symbols.append(SymbolIndex(
                    name=node.name,
                    type='class',
                    file=str(file_path.relative_to(self.project_root)),
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    signature=None,
                    docstring=ast.get_docstring(node)
                ))
        
        # Extract imports
        imports_from = self._extract_imports(tree)
        
        # Store in database
        rel_path = str(file_path.relative_to(self.project_root))
        
        conn.execute("""
            INSERT OR REPLACE INTO files 
            (path, hash, last_indexed, functions, classes, exports, imports_from, imported_by, test_files, doc_files)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            rel_path,
            content_hash,
            datetime.now().timestamp(),
            json.dumps(functions),
            json.dumps(classes),
            json.dumps([]),  # exports - TODO: parse __all__
            json.dumps(imports_from),
            json.dumps([]),  # Will be filled by reverse dep build
            json.dumps([]),
            json.dumps([])
        ))
        
        # Store symbols
        conn.execute("DELETE FROM symbols WHERE file = ?", (rel_path,))
        for symbol in symbols:
            conn.execute("""
                INSERT INTO symbols (name, type, file, line_start, line_end, signature, docstring)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (symbol.name, symbol.type, symbol.file, symbol.line_start, 
                  symbol.line_end, symbol.signature, symbol.docstring))
    
    def get_reverse_deps(self, file_path: Path) -> List[Path]:
        """Get files that import this file (cached, O(1) lookup)."""
        conn = sqlite3.connect(self.db_path)
        rel_path = str(file_path.relative_to(self.project_root))
        
        result = conn.execute(
            "SELECT imported_by FROM files WHERE path = ?", 
            (rel_path,)
        ).fetchone()
        
        conn.close()
        
        if result and result[0]:
            return [self.project_root / p for p in json.loads(result[0])]
        return []
    
    def get_test_files(self, file_path: Path) -> List[Path]:
        """Get test files for this source file (cached lookup)."""
        conn = sqlite3.connect(self.db_path)
        rel_path = str(file_path.relative_to(self.project_root))
        
        result = conn.execute(
            "SELECT test_files FROM files WHERE path = ?",
            (rel_path,)
        ).fetchone()
        
        conn.close()
        
        if result and result[0]:
            return [self.project_root / p for p in json.loads(result[0])]
        return []
    
    def find_symbol(self, symbol_name: str) -> List[SymbolIndex]:
        """Find all locations where a symbol is defined."""
        conn = sqlite3.connect(self.db_path)
        
        results = conn.execute("""
            SELECT name, type, file, line_start, line_end, signature, docstring
            FROM symbols WHERE name = ?
        """, (symbol_name,)).fetchall()
        
        conn.close()
        
        return [SymbolIndex(*r) for r in results]
    
    def get_symbol_at_location(self, file_path: Path, line: int) -> Optional[SymbolIndex]:
        """Get the symbol definition at a specific line."""
        conn = sqlite3.connect(self.db_path)
        rel_path = str(file_path.relative_to(self.project_root))
        
        result = conn.execute("""
            SELECT name, type, file, line_start, line_end, signature, docstring
            FROM symbols 
            WHERE file = ? AND line_start <= ? AND line_end >= ?
            ORDER BY (line_end - line_start) ASC
            LIMIT 1
        """, (rel_path, line, line)).fetchone()
        
        conn.close()
        
        return SymbolIndex(*result) if result else None
    
    def _discover_test_mappings(self, conn: sqlite3.Connection):
        """Discover test files for each source file."""
        # Get all source files (not in tests/)
        source_files = conn.execute(
            "SELECT path FROM files WHERE path NOT LIKE 'tests/%'"
        ).fetchall()
        
        # Get all test files
        test_files = conn.execute(
            "SELECT path FROM files WHERE path LIKE 'tests/%' OR path LIKE '%test_%.py'"
        ).fetchall()
        test_paths = [t[0] for t in test_files]
        
        for (source_path,) in source_files:
            # Extract module name
            module_name = Path(source_path).stem
            
            # Find matching test files by multiple patterns
            matching_tests = []
            for test_path in test_paths:
                test_name = Path(test_path).stem
                if (test_name == f"test_{module_name}" or 
                    test_name.startswith(f"test_{module_name}_") or
                    module_name in test_path):
                    matching_tests.append(test_path)
            
            # Also check imports - test files that import this module
            source_module = source_path.replace('/', '.').replace('.py', '')
            for test_path in test_paths:
                test_imports = conn.execute(
                    "SELECT imports_from FROM files WHERE path = ?",
                    (test_path,)
                ).fetchone()
                if test_imports and source_module in test_imports[0]:
                    if test_path not in matching_tests:
                        matching_tests.append(test_path)
            
            conn.execute(
                "UPDATE files SET test_files = ? WHERE path = ?",
                (json.dumps(matching_tests), source_path)
            )
```

---

#### Task 27.2: Smart Context Assembler (3h)

**File**: `src/intelligence/context_assembler.py`

```python
"""Assembles optimal context for LLM within token budget."""

from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
from pathlib import Path
import tiktoken

@dataclass
class ContextPiece:
    """A piece of context with priority scoring."""
    content: str
    source: str  # File path or description
    priority: float  # 0.0 - 1.0 (higher = more important)
    category: str  # 'target_function', 'signature', 'imports', 'tests', 'docs', 'dependents'
    tokens: int
    
    # For display/debugging
    reason: str  # Why this was included

class ContextAssembler:
    """Assembles context for LLM prompts within token budgets."""
    
    # Priority weights by category
    CATEGORY_PRIORITIES = {
        'violations': 1.0,           # Always include
        'target_function': 0.95,     # The function being fixed
        'signature': 0.90,           # Signatures of related functions
        'imports': 0.85,             # Required imports
        'docgen_marker': 0.80,       # DOCGEN context
        'existing_tests': 0.75,      # Current tests (for test generation)
        'direct_callers': 0.70,      # Files that directly call this function
        'related_tests': 0.65,       # Other test files for context
        'docstrings': 0.60,          # Docstrings of related functions
        'class_context': 0.55,       # Parent class if method
        'project_conventions': 0.50, # Project-level conventions
        'indirect_deps': 0.30,       # Indirect dependencies
    }
    
    def __init__(self, config: Dict, indexer: 'ProjectIndexer'):
        self.config = config
        self.indexer = indexer
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        # Context strategy from config
        self.preserve_sections = config.get('context_strategy', {}).get(
            'preserve_sections', 
            ['violations', 'target_function', 'signature', 'imports']
        )
    
    def assemble_context(
        self, 
        file_path: Path,
        violation: Dict,
        token_budget: int,
        task_type: str  # 'docstring', 'test', 'import', 'logic'
    ) -> Tuple[str, Dict]:
        """
        Assemble optimal context within token budget.
        
        Returns:
            Tuple of (assembled_context_string, metadata_dict)
        """
        # Collect all possible context pieces
        pieces = self._gather_all_context(file_path, violation, task_type)
        
        # Sort by priority
        pieces.sort(key=lambda p: p.priority, reverse=True)
        
        # Calculate guaranteed includes
        guaranteed = [p for p in pieces if p.category in self.preserve_sections]
        guaranteed_tokens = sum(p.tokens for p in guaranteed)
        
        if guaranteed_tokens > token_budget:
            # Even guaranteed content exceeds budget - need to chunk
            return self._assemble_chunked(guaranteed, token_budget, violation)
        
        # Fill remaining budget with lower-priority context
        remaining_budget = token_budget - guaranteed_tokens
        selected = list(guaranteed)
        
        for piece in pieces:
            if piece in selected:
                continue
            if piece.tokens <= remaining_budget:
                selected.append(piece)
                remaining_budget -= piece.tokens
        
        # Assemble into final context string
        context_str = self._format_context(selected, violation)
        
        metadata = {
            'total_tokens': token_budget - remaining_budget,
            'pieces_included': len(selected),
            'pieces_available': len(pieces),
            'categories': list(set(p.category for p in selected))
        }
        
        return context_str, metadata
    
    def _gather_all_context(
        self, 
        file_path: Path, 
        violation: Dict,
        task_type: str
    ) -> List[ContextPiece]:
        """Gather all possible context pieces from various sources."""
        pieces = []
        
        # 1. The target function/class being fixed
        target_symbol = self._get_target_symbol(file_path, violation)
        if target_symbol:
            pieces.append(ContextPiece(
                content=self._extract_symbol_code(file_path, target_symbol),
                source=str(file_path),
                priority=self.CATEGORY_PRIORITIES['target_function'],
                category='target_function',
                tokens=self._count_tokens(target_symbol.signature or ''),
                reason="Function being fixed"
            ))
        
        # 2. Violation description (always highest priority)
        pieces.append(ContextPiece(
            content=violation.get('message', ''),
            source='violation',
            priority=self.CATEGORY_PRIORITIES['violations'],
            category='violations',
            tokens=self._count_tokens(violation.get('message', '')),
            reason="The violation to fix"
        ))
        
        # 3. Imports from target file
        imports_code = self._extract_imports(file_path)
        pieces.append(ContextPiece(
            content=imports_code,
            source=str(file_path),
            priority=self.CATEGORY_PRIORITIES['imports'],
            category='imports',
            tokens=self._count_tokens(imports_code),
            reason="Required imports"
        ))
        
        # 4. DOCGEN marker if exists
        docgen = self._extract_docgen_marker(file_path, target_symbol)
        if docgen:
            pieces.append(ContextPiece(
                content=docgen,
                source=str(file_path),
                priority=self.CATEGORY_PRIORITIES['docgen_marker'],
                category='docgen_marker',
                tokens=self._count_tokens(docgen),
                reason="DOCGEN context marker"
            ))
        
        # 5. Test-specific context
        if task_type == 'test':
            # Existing tests for this module
            for test_file in self.indexer.get_test_files(file_path):
                if test_file.exists():
                    test_content = self._extract_relevant_tests(test_file, target_symbol)
                    if test_content:
                        pieces.append(ContextPiece(
                            content=test_content,
                            source=str(test_file),
                            priority=self.CATEGORY_PRIORITIES['existing_tests'],
                            category='existing_tests',
                            tokens=self._count_tokens(test_content),
                            reason="Existing tests for context"
                        ))
        
        # 6. Direct callers (reverse dependencies)
        for caller_file in self.indexer.get_reverse_deps(file_path)[:5]:  # Limit to top 5
            caller_context = self._extract_caller_context(caller_file, target_symbol)
            if caller_context:
                pieces.append(ContextPiece(
                    content=caller_context,
                    source=str(caller_file),
                    priority=self.CATEGORY_PRIORITIES['direct_callers'],
                    category='direct_callers',
                    tokens=self._count_tokens(caller_context),
                    reason=f"Calls {target_symbol.name if target_symbol else 'this module'}"
                ))
        
        # 7. Class context (if target is a method)
        if target_symbol and '.' in str(target_symbol.name):
            class_context = self._extract_class_context(file_path, target_symbol)
            if class_context:
                pieces.append(ContextPiece(
                    content=class_context,
                    source=str(file_path),
                    priority=self.CATEGORY_PRIORITIES['class_context'],
                    category='class_context',
                    tokens=self._count_tokens(class_context),
                    reason="Parent class context"
                ))
        
        return pieces
    
    def _assemble_chunked(
        self, 
        pieces: List[ContextPiece], 
        token_budget: int,
        violation: Dict
    ) -> Tuple[str, Dict]:
        """
        Handle case where even guaranteed content exceeds budget.
        Uses semantic chunking to include most relevant parts.
        """
        # Strategy: For large files, include only the target function + violation
        target_piece = next((p for p in pieces if p.category == 'target_function'), None)
        violation_piece = next((p for p in pieces if p.category == 'violations'), None)
        
        if target_piece and target_piece.tokens > token_budget * 0.8:
            # Target function itself is too large - chunk it
            chunked_content = self._chunk_function(
                target_piece.content, 
                int(token_budget * 0.7),  # Leave room for violation and instructions
                violation
            )
            target_piece.content = chunked_content
            target_piece.tokens = self._count_tokens(chunked_content)
        
        selected = [p for p in [violation_piece, target_piece] if p]
        
        context_str = self._format_context(selected, violation)
        
        return context_str, {
            'chunked': True,
            'total_tokens': sum(p.tokens for p in selected),
            'warning': 'Context was chunked due to size constraints'
        }
    
    def _chunk_function(
        self, 
        function_code: str, 
        max_tokens: int,
        violation: Dict
    ) -> str:
        """
        Intelligently chunk a large function to fit budget.
        Preserves: signature, docstring, and relevant section.
        """
        lines = function_code.split('\n')
        
        # Always keep signature (first line with 'def')
        signature_lines = []
        body_start = 0
        for i, line in enumerate(lines):
            signature_lines.append(line)
            if ':' in line and not line.strip().startswith('#'):
                body_start = i + 1
                break
        
        # Keep docstring if present
        docstring_lines = []
        if body_start < len(lines):
            in_docstring = False
            for i, line in enumerate(lines[body_start:], body_start):
                stripped = line.strip()
                if stripped.startswith('"""') or stripped.startswith("'''"):
                    in_docstring = not in_docstring
                    docstring_lines.append(line)
                    if not in_docstring:
                        body_start = i + 1
                        break
                elif in_docstring:
                    docstring_lines.append(line)
        
        # Calculate remaining budget
        header = '\n'.join(signature_lines + docstring_lines)
        header_tokens = self._count_tokens(header)
        remaining_tokens = max_tokens - header_tokens - 50  # Buffer for ellipsis
        
        # If violation has line number, prioritize that section
        target_line = violation.get('line', 0)
        if target_line and target_line > body_start:
            # Extract window around target line
            window_start = max(body_start, target_line - 10)
            window_end = min(len(lines), target_line + 10)
            
            relevant_section = lines[window_start:window_end]
            section_tokens = self._count_tokens('\n'.join(relevant_section))
            
            if section_tokens <= remaining_tokens:
                # Can fit the relevant section
                if window_start > body_start:
                    header += f"\n    # ... ({window_start - body_start} lines omitted) ...\n"
                header += '\n'.join(relevant_section)
                if window_end < len(lines):
                    header += f"\n    # ... ({len(lines) - window_end} lines omitted) ..."
                return header
        
        # Fallback: take what fits from the start
        body_lines = lines[body_start:]
        included_lines = []
        current_tokens = 0
        
        for line in body_lines:
            line_tokens = self._count_tokens(line)
            if current_tokens + line_tokens > remaining_tokens:
                break
            included_lines.append(line)
            current_tokens += line_tokens
        
        result = header + '\n'.join(included_lines)
        if len(included_lines) < len(body_lines):
            result += f"\n    # ... ({len(body_lines) - len(included_lines)} lines omitted) ..."
        
        return result
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens using tiktoken."""
        return len(self.tokenizer.encode(text))
    
    def _format_context(self, pieces: List[ContextPiece], violation: Dict) -> str:
        """Format selected context pieces into final prompt section."""
        sections = []
        
        # Group by category for cleaner output
        by_category = {}
        for piece in pieces:
            if piece.category not in by_category:
                by_category[piece.category] = []
            by_category[piece.category].append(piece)
        
        # Format each category
        category_order = ['violations', 'target_function', 'imports', 'docgen_marker', 
                         'existing_tests', 'direct_callers', 'class_context']
        
        for category in category_order:
            if category in by_category:
                for piece in by_category[category]:
                    section_title = category.replace('_', ' ').title()
                    sections.append(f"## {section_title}\n{piece.content}")
        
        return '\n\n'.join(sections)
```

---

#### Task 27.3: Index-Aware Watcher Integration (1h)

```python
# Modified src/watcher.py

class FileWatcher:
    def __init__(self, config: Dict, project_root: Path):
        self.config = config
        self.project_root = project_root
        self.indexer = ProjectIndexer(project_root, config)
        self.context_assembler = ContextAssembler(config, self.indexer)
        
        # Build initial index on startup (async, non-blocking)
        self._init_index_async()
    
    def _init_index_async(self):
        """Build or verify index on startup."""
        import threading
        
        def build_index():
            index_age = self._get_index_age()
            if index_age is None or index_age > 3600:  # Rebuild if >1 hour old
                logger.info("Building project index (first run or stale)...")
                stats = self.indexer.build_full_index()
                logger.info(f"Index built: {stats['files']} files, {stats['symbols']} symbols")
            else:
                logger.info(f"Using existing index (age: {index_age:.0f}s)")
        
        thread = threading.Thread(target=build_index, daemon=True)
        thread.start()
    
    def on_file_change(self, file_path: Path):
        # Update index incrementally
        self.indexer.update_incremental([file_path])
        
        # Get reverse deps from index (O(1) lookup now!)
        reverse_deps = self.indexer.get_reverse_deps(file_path)
        
        # ... rest of event handling
```

---

#### Task 27.4: Context-Aware LLM Integration (1h)

```python
# Modified src/llm/provider_manager.py

class LLMProviderManager:
    def __init__(self, config: Dict, context_assembler: ContextAssembler):
        self.config = config
        self.context_assembler = context_assembler
        # ... existing init
    
    def generate_fix(
        self, 
        file_path: Path,
        violation: Dict,
        task_type: str
    ) -> LLMResponse:
        """Generate fix with intelligent context assembly."""
        
        # Determine token budget for this provider
        provider = self._get_current_provider()
        total_context = provider['context_limit']
        output_reserve = 4096  # Reserve for output
        prompt_template_overhead = 500  # Approximate
        
        context_budget = int(
            (total_context - output_reserve - prompt_template_overhead) 
            * self.config.get('context_strategy', {}).get('max_context_ratio', 0.7)
        )
        
        # Assemble optimal context
        context_str, metadata = self.context_assembler.assemble_context(
            file_path=file_path,
            violation=violation,
            token_budget=context_budget,
            task_type=task_type
        )
        
        logger.info(
            f"Context assembled: {metadata['total_tokens']} tokens, "
            f"{metadata['pieces_included']}/{metadata['pieces_available']} pieces"
        )
        
        # Get prompt template and render with context
        prompt = self.prompt_manager.get_prompt(
            task_type=f"{task_type}_fix",
            context={'assembled_context': context_str, 'violation': violation}
        )
        
        # Generate with provider
        return self._generate_with_fallback(prompt)
```

---

### Updated Configuration

```yaml
# global.yaml additions

# Project Intelligence (NEW)
intelligence:
  enabled: true
  index_path: ".autofix/index.db"
  
  # Index rebuild triggers
  rebuild_on_startup: true
  rebuild_interval_hours: 24  # Full rebuild nightly
  incremental_on_change: true  # Update on each file change
  
  # Discovery patterns for test files
  test_patterns:
    - "tests/test_{module}.py"
    - "tests/unit/test_{module}.py"
    - "tests/unit/{path}/test_{module}.py"
    - "tests/integration/test_{module}.py"
    - "{path}/test_{module}.py"
  
  # Discovery patterns for doc files
  doc_patterns:
    - "docs/{module}.md"
    - "docs/api/{module}.md"
    - "docs/reference/{module}.rst"

# Enhanced context strategy
context_strategy:
  # Sections to always include (even when chunking)
  preserve_sections:
    - "violations"
    - "target_function"
    - "signature"
    - "imports"
  
  # Maximum context ratio (rest reserved for output)
  max_context_ratio: 0.7
  
  # Chunking behavior for large files
  chunking:
    enabled: true
    target_window_lines: 20  # Lines around violation to keep
    include_signature: true
    include_docstring: true
  
  # Context piece limits
  max_pieces_per_category:
    direct_callers: 5
    related_tests: 3
    indirect_deps: 2
```

---

### Summary: Closing the Large Project Gap

| Problem | Solution | Implementation |
|---------|----------|----------------|
| **O(n) dependency scans** | Pre-computed dependency graph in SQLite | `ProjectIndexer.build_full_index()` |
| **Slow reverse dep lookup** | Indexed lookup O(1) | `ProjectIndexer.get_reverse_deps()` |
| **Finding test files** | Multi-pattern discovery + import analysis | `_discover_test_mappings()` |
| **Context overflow** | Token-budgeted assembly with priorities | `ContextAssembler.assemble_context()` |
| **Large function handling** | Semantic chunking preserving key parts | `_chunk_function()` |
| **Limited context models (128K)** | Guaranteed sections + priority fill | `preserve_sections` config |
| **Stale index** | Incremental updates on file changes | `update_incremental()` |

---

### Updated Effort Estimate

| Taskcard | Effort | Purpose |
|----------|--------|---------|
| TASKCARD-027: Project Intelligence | **8h** | Indexing, context assembly, chunking |

**New Total**: 72h + 8h = **80 hours**

**Option B (Recommended)**: 63.5h + 8h = **71.5 hours**

---

### Other Minor Gaps Identified

1. **No health check for index staleness**: Add `autofix index status` CLI command
2. **Missing index rebuild trigger**: Add `autofix index rebuild` command
3. **No context assembly metrics in telemetry**: Add Prometheus metrics for context assembly
4. **Parallel indexing for initial build**: Could speed up first-run by 3-4x

Would you like me to expand any of these sections or create the full TASKCARD-027 in your document's format?