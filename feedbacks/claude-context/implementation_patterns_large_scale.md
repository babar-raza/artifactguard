# Implementation Patterns for Large-Scale Auto-Fix
## Bulletproof Context Management for Hundreds of Files

**Companion to:** auto_fix_gaps_analysis.md  
**Focus:** Concrete implementation patterns and algorithms

---

## Pattern 1: Hierarchical Project Index

### Core Data Structure

```python
from dataclasses import dataclass, field
from typing import List, Dict, Set, Optional
from pathlib import Path
import hashlib
import json
from datetime import datetime

@dataclass
class FileMetadata:
    """Lightweight metadata for each file in project."""
    path: Path
    size_lines: int
    size_bytes: int
    
    # Structure
    functions: List[str] = field(default_factory=list)
    classes: List[str] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    exports: List[str] = field(default_factory=list)
    
    # Signatures (for staleness detection)
    function_signatures: Dict[str, str] = field(default_factory=dict)
    
    # Relationships
    imports_from: List[Path] = field(default_factory=list)  # Forward deps
    imported_by: List[Path] = field(default_factory=list)   # Reverse deps
    test_files: List[Path] = field(default_factory=list)
    tested_by: List[Path] = field(default_factory=list)
    
    # Metadata
    content_hash: str = ""
    last_modified: datetime = field(default_factory=datetime.now)
    
    # Graph metrics (computed)
    centrality_score: float = 0.0  # How central in dependency graph
    depth_from_root: int = 0       # Distance from project root
    num_dependents: int = 0        # Cache of len(imported_by)

@dataclass
class ProjectIndex:
    """Complete project structure index."""
    version: str = "1.0"
    project_root: Path = Path(".")
    files: Dict[str, FileMetadata] = field(default_factory=dict)
    
    # Pre-computed dependency graph
    dependency_graph: Dict[str, Set[str]] = field(default_factory=dict)
    
    # Quick lookups
    tests_to_source: Dict[str, str] = field(default_factory=dict)
    source_to_tests: Dict[str, List[str]] = field(default_factory=dict)
    
    last_updated: datetime = field(default_factory=datetime.now)
    
    def get_file(self, path: Path) -> Optional[FileMetadata]:
        """Get file metadata by path."""
        key = str(path.relative_to(self.project_root))
        return self.files.get(key)
    
    def get_reverse_deps(self, path: Path) -> List[Path]:
        """Get files that import this file (O(1) lookup)."""
        metadata = self.get_file(path)
        if not metadata:
            return []
        return metadata.imported_by
    
    def get_priority_score(self, path: Path) -> float:
        """
        Calculate importance score for file selection.
        
        Higher score = more critical to include in context.
        
        Factors:
        - Number of reverse dependencies (how many files import this)
        - Centrality in dependency graph
        - Proximity to project root
        - Complexity (number of functions/classes)
        """
        metadata = self.get_file(path)
        if not metadata:
            return 0.0
        
        score = 0.0
        
        # Reverse deps: Most important factor
        # Files with many importers are central to system
        score += len(metadata.imported_by) * 10
        
        # Centrality: Pre-computed PageRank-style score
        score += metadata.centrality_score * 5
        
        # Depth: Closer to root = more foundational
        max_depth = 10
        depth_score = max(0, max_depth - metadata.depth_from_root)
        score += depth_score * 2
        
        # Complexity: More functions/classes = more important
        complexity = len(metadata.functions) + len(metadata.classes) * 2
        score += complexity * 0.5
        
        return score
    
    def find_signature_changes(self, path: Path, new_content: str) -> List[str]:
        """
        Detect which function signatures changed.
        
        Returns list of function names with signature changes.
        """
        metadata = self.get_file(path)
        if not metadata:
            return []
        
        # Parse new content and extract signatures
        tree = ast.parse(new_content)
        new_signatures = self._extract_signatures(tree)
        
        changed = []
        for func_name, old_sig in metadata.function_signatures.items():
            new_sig = new_signatures.get(func_name)
            if new_sig and new_sig != old_sig:
                changed.append(func_name)
        
        # Also check for removed functions
        for func_name in metadata.function_signatures:
            if func_name not in new_signatures:
                changed.append(func_name)
        
        return changed
    
    def save(self, path: Path):
        """Save index to disk."""
        data = {
            'version': self.version,
            'project_root': str(self.project_root),
            'files': {
                key: self._serialize_metadata(meta)
                for key, meta in self.files.items()
            },
            'last_updated': self.last_updated.isoformat()
        }
        
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)
    
    @classmethod
    def load(cls, path: Path) -> 'ProjectIndex':
        """Load index from disk."""
        with open(path, 'r') as f:
            data = json.load(f)
        
        index = cls(
            version=data['version'],
            project_root=Path(data['project_root'])
        )
        
        for key, meta_dict in data['files'].items():
            index.files[key] = cls._deserialize_metadata(meta_dict)
        
        return index
```

### Index Builder

```python
class ProjectIndexBuilder:
    """Build project index from scratch or update incrementally."""
    
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.index = ProjectIndex(project_root=project_root)
    
    def build_full_index(self) -> ProjectIndex:
        """
        Build complete index from scratch.
        
        Process:
        1. Scan all Python files
        2. Extract metadata for each
        3. Build dependency graph
        4. Compute graph metrics
        5. Save to disk
        """
        print("🔍 Scanning project...")
        python_files = list(self.project_root.glob('**/*.py'))
        print(f"   Found {len(python_files)} Python files")
        
        # Phase 1: Extract metadata for all files
        print("📊 Extracting metadata...")
        for i, file_path in enumerate(python_files, 1):
            if i % 50 == 0:
                print(f"   Progress: {i}/{len(python_files)}")
            
            try:
                metadata = self._extract_file_metadata(file_path)
                key = str(file_path.relative_to(self.project_root))
                self.index.files[key] = metadata
            except Exception as e:
                print(f"   ⚠️  Failed to process {file_path}: {e}")
        
        # Phase 2: Build dependency relationships
        print("🔗 Building dependency graph...")
        self._build_relationships()
        
        # Phase 3: Compute graph metrics
        print("📈 Computing centrality scores...")
        self._compute_graph_metrics()
        
        print(f"✅ Index complete: {len(self.index.files)} files indexed")
        return self.index
    
    def update_file(self, file_path: Path) -> ProjectIndex:
        """
        Incremental update: only reprocess changed file.
        
        Much faster than full rebuild for development workflow.
        """
        print(f"🔄 Updating index for {file_path.name}...")
        
        # Extract new metadata
        metadata = self._extract_file_metadata(file_path)
        key = str(file_path.relative_to(self.project_root))
        old_metadata = self.index.files.get(key)
        
        # Update metadata
        self.index.files[key] = metadata
        
        # Update relationships if imports changed
        if old_metadata:
            old_imports = set(old_metadata.imports)
            new_imports = set(metadata.imports)
            
            if old_imports != new_imports:
                self._update_relationships_for_file(file_path)
        
        # Recompute metrics if significant change
        if self._is_significant_change(old_metadata, metadata):
            self._compute_graph_metrics()
        
        return self.index
    
    def _extract_file_metadata(self, file_path: Path) -> FileMetadata:
        """Extract all metadata from a single file."""
        content = file_path.read_text()
        
        # Basic info
        lines = content.splitlines()
        size_lines = len(lines)
        size_bytes = len(content.encode())
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        
        # Parse AST
        try:
            tree = ast.parse(content)
        except SyntaxError:
            # Return minimal metadata for unparseable files
            return FileMetadata(
                path=file_path,
                size_lines=size_lines,
                size_bytes=size_bytes,
                content_hash=content_hash
            )
        
        # Extract structure
        functions = []
        classes = []
        imports = []
        exports = []
        function_signatures = {}
        
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                functions.append(node.name)
                function_signatures[node.name] = self._get_function_signature(node)
                exports.append(node.name)
            
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
                exports.append(node.name)
                # Extract methods
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        functions.append(f"{node.name}.{item.name}")
            
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                imports.extend(self._extract_imports(node))
        
        # Find related files
        imports_from = self._resolve_imports_to_paths(imports)
        
        return FileMetadata(
            path=file_path,
            size_lines=size_lines,
            size_bytes=size_bytes,
            functions=functions,
            classes=classes,
            imports=imports,
            exports=exports,
            function_signatures=function_signatures,
            imports_from=imports_from,
            content_hash=content_hash,
            last_modified=datetime.fromtimestamp(file_path.stat().st_mtime)
        )
    
    def _build_relationships(self):
        """Build forward and reverse dependency relationships."""
        # First pass: Build forward dependencies (imports_from)
        for key, metadata in self.index.files.items():
            metadata.imports_from = self._resolve_imports_to_paths(
                metadata.imports
            )
        
        # Second pass: Build reverse dependencies (imported_by)
        for key, metadata in self.index.files.items():
            for imported_file in metadata.imports_from:
                imported_key = str(imported_file.relative_to(self.project_root))
                if imported_key in self.index.files:
                    imported_metadata = self.index.files[imported_key]
                    if metadata.path not in imported_metadata.imported_by:
                        imported_metadata.imported_by.append(metadata.path)
        
        # Build test relationships
        for key, metadata in self.index.files.items():
            if 'test' in metadata.path.stem or 'test_' in metadata.path.stem:
                # This is a test file, find what it tests
                source_file = self._find_tested_file(metadata.path)
                if source_file:
                    source_key = str(source_file.relative_to(self.project_root))
                    self.index.tests_to_source[key] = source_key
                    
                    if source_key not in self.index.source_to_tests:
                        self.index.source_to_tests[source_key] = []
                    self.index.source_to_tests[source_key].append(key)
    
    def _compute_graph_metrics(self):
        """
        Compute graph-based importance metrics.
        
        Uses simplified PageRank algorithm to find central files.
        """
        # Build adjacency matrix
        nodes = list(self.index.files.keys())
        n = len(nodes)
        
        # Initialize scores
        scores = {node: 1.0 / n for node in nodes}
        
        # PageRank iterations
        damping = 0.85
        for _ in range(20):  # 20 iterations usually sufficient
            new_scores = {}
            for node in nodes:
                metadata = self.index.files[node]
                
                # Score based on reverse dependencies
                incoming_score = 0.0
                for dep in metadata.imported_by:
                    dep_key = str(dep.relative_to(self.project_root))
                    if dep_key in scores:
                        dep_metadata = self.index.files[dep_key]
                        # Distribute score evenly among outgoing links
                        outgoing = len(dep_metadata.imports_from)
                        if outgoing > 0:
                            incoming_score += scores[dep_key] / outgoing
                
                new_scores[node] = (1 - damping) / n + damping * incoming_score
            
            scores = new_scores
        
        # Store scores
        for node, score in scores.items():
            self.index.files[node].centrality_score = score
        
        # Compute depth from root
        self._compute_depth_from_root()
        
        # Cache num_dependents
        for metadata in self.index.files.values():
            metadata.num_dependents = len(metadata.imported_by)
    
    def _compute_depth_from_root(self):
        """
        Compute distance from project root for each file.
        
        Files in src/core/ are depth 2, src/core/utils/ is depth 3, etc.
        """
        for key, metadata in self.index.files.items():
            parts = Path(key).parts
            # Depth is number of directory levels
            metadata.depth_from_root = len(parts) - 1
```

---

## Pattern 2: Smart File Selector with Context Budget

### Context Budget Manager

```python
@dataclass
class ContextBudget:
    """Manage limited context window tokens."""
    max_tokens: int = 32000
    reserved_for_output: int = 4096
    safety_margin: int = 1000
    
    allocated: int = 0
    allocations: Dict[str, int] = field(default_factory=dict)
    
    @property
    def available(self) -> int:
        """Tokens available for input."""
        return self.max_tokens - self.reserved_for_output - self.safety_margin
    
    @property
    def remaining(self) -> int:
        """Tokens still available."""
        return self.available - self.allocated
    
    def can_afford(self, tokens: int, label: str = "") -> bool:
        """Check if we can afford to add more tokens."""
        return (self.allocated + tokens) <= self.available
    
    def allocate(self, tokens: int, label: str):
        """Allocate tokens from budget."""
        if not self.can_afford(tokens):
            raise ValueError(
                f"Cannot allocate {tokens} tokens for {label}. "
                f"Only {self.remaining} tokens remaining."
            )
        
        self.allocated += tokens
        self.allocations[label] = self.allocations.get(label, 0) + tokens
    
    def get_report(self) -> str:
        """Generate budget allocation report."""
        lines = [
            f"Context Budget Report:",
            f"  Total: {self.max_tokens} tokens",
            f"  Reserved for output: {self.reserved_for_output}",
            f"  Safety margin: {self.safety_margin}",
            f"  Available for input: {self.available}",
            f"  Allocated: {self.allocated} ({self.allocated/self.available*100:.1f}%)",
            f"  Remaining: {self.remaining}",
            f"",
            f"Allocations by component:"
        ]
        
        for label, tokens in sorted(self.allocations.items(), key=lambda x: x[1], reverse=True):
            pct = tokens / self.available * 100
            lines.append(f"  - {label}: {tokens} tokens ({pct:.1f}%)")
        
        return "\n".join(lines)

class SmartFileSelector:
    """Select most important files within context budget."""
    
    def __init__(self, index: ProjectIndex, token_estimator: 'TokenEstimator'):
        self.index = index
        self.estimator = token_estimator
    
    def select_for_fix(
        self,
        primary_file: Path,
        violation_type: str,
        change_summary: str,
        budget: ContextBudget
    ) -> Dict[str, List[Tuple[Path, str]]]:
        """
        Select files to include in context.
        
        Returns dict with structure:
        {
            'primary': [(file, 'full')],
            'dependencies': [(file1, 'signatures'), (file2, 'minimal')],
            'reverse_deps': [(file3, 'signatures')],
            'tests': [(test1, 'full')]
        }
        
        The second element in tuple is detail level: full, signatures, or minimal.
        """
        
        selection = {
            'primary': [],
            'dependencies': [],
            'reverse_deps': [],
            'tests': [],
            'skipped': []
        }
        
        # TIER 1: Primary file (always full detail)
        primary_tokens = self.estimator.estimate_file(primary_file, detail='full')
        if budget.can_afford(primary_tokens, 'primary'):
            budget.allocate(primary_tokens, 'primary')
            selection['primary'].append((primary_file, 'full'))
        else:
            raise ValueError(f"Cannot fit primary file in context budget!")
        
        # TIER 2: Direct dependencies (signatures first, full if space)
        metadata = self.index.get_file(primary_file)
        if metadata:
            deps = metadata.imports_from
            prioritized_deps = self._prioritize_dependencies(
                deps, 
                primary_file,
                violation_type
            )
            
            for dep in prioritized_deps:
                # Try full content first
                full_tokens = self.estimator.estimate_file(dep, detail='full')
                if budget.can_afford(full_tokens, 'dependencies'):
                    budget.allocate(full_tokens, 'dependencies')
                    selection['dependencies'].append((dep, 'full'))
                else:
                    # Fall back to signatures
                    sig_tokens = self.estimator.estimate_file(dep, detail='signatures')
                    if budget.can_afford(sig_tokens, 'dependencies'):
                        budget.allocate(sig_tokens, 'dependencies')
                        selection['dependencies'].append((dep, 'signatures'))
                    else:
                        selection['skipped'].append(dep)
        
        # TIER 3: Reverse dependencies (critical for signature changes)
        if violation_type in ['signature_change', 'function_removed']:
            reverse_deps = self.index.get_reverse_deps(primary_file)
            
            # Prioritize by usage intensity
            prioritized_rdeps = self._prioritize_reverse_deps(
                reverse_deps,
                primary_file,
                change_summary
            )
            
            for rdep in prioritized_rdeps[:10]:  # Cap at top 10
                sig_tokens = self.estimator.estimate_file(rdep, detail='signatures')
                if budget.can_afford(sig_tokens, 'reverse_deps'):
                    budget.allocate(sig_tokens, 'reverse_deps')
                    selection['reverse_deps'].append((rdep, 'signatures'))
                else:
                    selection['skipped'].append(rdep)
        
        # TIER 4: Test files
        test_files = self._find_test_files(primary_file)
        for test_file in test_files[:2]:  # Top 2 tests
            test_tokens = self.estimator.estimate_file(test_file, detail='full')
            if budget.can_afford(test_tokens, 'tests'):
                budget.allocate(test_tokens, 'tests')
                selection['tests'].append((test_file, 'full'))
            else:
                selection['skipped'].append(test_file)
        
        return selection
    
    def _prioritize_dependencies(
        self,
        deps: List[Path],
        primary_file: Path,
        violation_type: str
    ) -> List[Path]:
        """
        Prioritize dependencies by importance.
        
        Factors:
        - Index priority score (centrality, reverse deps)
        - Relevance to violation type
        - Size (prefer smaller files for full content)
        """
        scored = []
        
        for dep in deps:
            score = 0.0
            
            # Base importance from index
            score += self.index.get_priority_score(dep)
            
            # Boost for small files (can load full content)
            metadata = self.index.get_file(dep)
            if metadata:
                if metadata.size_lines < 100:
                    score += 50  # Easy to include
                elif metadata.size_lines > 500:
                    score -= 20  # Large, prefer signatures only
            
            # Boost for relevant violations
            if violation_type in ['docstring_missing', 'docstring_incomplete']:
                # Dependencies less relevant for docstring fixes
                score *= 0.5
            
            scored.append((dep, score))
        
        return [dep for dep, _ in sorted(scored, key=lambda x: x[1], reverse=True)]
    
    def _prioritize_reverse_deps(
        self,
        rdeps: List[Path],
        changed_file: Path,
        change_summary: str
    ) -> List[Path]:
        """
        Prioritize reverse dependencies by impact.
        
        For signature changes, prioritize files that:
        1. Use the changed functions most frequently
        2. Are themselves critical (high centrality)
        3. Are in critical paths (main.py, api routes, etc.)
        """
        scored = []
        
        # Extract changed function names from summary
        changed_functions = self._extract_function_names(change_summary)
        
        for rdep in rdeps:
            score = 0.0
            
            # Count usage of changed functions
            try:
                content = rdep.read_text()
                for func in changed_functions:
                    score += content.count(f"{func}(") * 10
            except:
                pass
            
            # Boost for critical files
            if 'main.py' in str(rdep):
                score += 100
            if '/api/' in str(rdep) or '/routes/' in str(rdep):
                score += 50
            
            # Boost for highly central files
            score += self.index.get_priority_score(rdep)
            
            scored.append((rdep, score))
        
        return [rdep for rdep, _ in sorted(scored, key=lambda x: x[1], reverse=True)]
```

### Token Estimator

```python
class TokenEstimator:
    """Estimate token count for files at different detail levels."""
    
    def __init__(self, index: ProjectIndex, summary_generator: 'SummaryGenerator'):
        self.index = index
        self.summary_gen = summary_generator
    
    def estimate_file(self, file_path: Path, detail: str) -> int:
        """
        Estimate tokens for file at given detail level.
        
        Detail levels:
        - full: Complete file content
        - signatures: Function/class signatures only
        - minimal: One-line summary
        """
        if detail == 'full':
            return self._estimate_full(file_path)
        elif detail == 'signatures':
            return self._estimate_signatures(file_path)
        elif detail == 'minimal':
            return self._estimate_minimal(file_path)
        else:
            raise ValueError(f"Unknown detail level: {detail}")
    
    def _estimate_full(self, file_path: Path) -> int:
        """Estimate tokens for full file content."""
        metadata = self.index.get_file(file_path)
        if metadata:
            # Rough estimate: 5 tokens per line average
            return metadata.size_lines * 5
        else:
            # File not in index, read and estimate
            lines = file_path.read_text().splitlines()
            return len(lines) * 5
    
    def _estimate_signatures(self, file_path: Path) -> int:
        """Estimate tokens for signature-only summary."""
        metadata = self.index.get_file(file_path)
        if not metadata:
            return 100  # Default estimate
        
        # Signatures are much more compact
        num_items = len(metadata.functions) + len(metadata.classes)
        # ~10 tokens per function signature, ~20 per class
        return len(metadata.functions) * 10 + len(metadata.classes) * 20 + 50
    
    def _estimate_minimal(self, file_path: Path) -> int:
        """Estimate tokens for minimal one-line summary."""
        return 20  # Very compact
```

---

## Pattern 3: File Summary Generator

```python
class SummaryGenerator:
    """Generate multi-level summaries of Python files."""
    
    def __init__(self, index: ProjectIndex, cache_dir: Path):
        self.index = index
        self.cache_dir = cache_dir
    
    def generate(self, file_path: Path, level: str) -> str:
        """
        Generate summary at specified level.
        
        Levels:
        - minimal: One-line purpose statement
        - signatures: Function/class signatures with no implementation
        - annotated: Signatures with docstrings
        - full: Complete file content
        """
        # Check cache first
        cached = self._get_cached_summary(file_path, level)
        if cached:
            return cached
        
        if level == 'minimal':
            summary = self._generate_minimal(file_path)
        elif level == 'signatures':
            summary = self._generate_signatures(file_path)
        elif level == 'annotated':
            summary = self._generate_annotated(file_path)
        elif level == 'full':
            summary = file_path.read_text()
        else:
            raise ValueError(f"Unknown summary level: {level}")
        
        # Cache result
        self._cache_summary(file_path, level, summary)
        
        return summary
    
    def _generate_minimal(self, file_path: Path) -> str:
        """
        One-line summary of file purpose.
        
        Example:
        "auth.py: Authentication and session management utilities"
        """
        metadata = self.index.get_file(file_path)
        if not metadata:
            return f"{file_path.name}: Python module"
        
        # Try module docstring first
        try:
            tree = ast.parse(file_path.read_text())
            docstring = ast.get_docstring(tree)
            if docstring:
                first_line = docstring.split('\n')[0].strip()
                return f"{file_path.name}: {first_line}"
        except:
            pass
        
        # Fallback: describe exports
        if metadata.exports:
            exports = ', '.join(metadata.exports[:3])
            if len(metadata.exports) > 3:
                exports += f", +{len(metadata.exports) - 3} more"
            return f"{file_path.name}: Defines {exports}"
        
        return f"{file_path.name}: Python module with {len(metadata.functions)} functions"
    
    def _generate_signatures(self, file_path: Path) -> str:
        """
        Extract function and class signatures only.
        
        Example output:
        ```python
        # auth.py
        def authenticate(username: str, password: str) -> TokenPair
        def verify_token(token: str) -> bool
        
        class AuthHandler:
            def __init__(self, config: Config)
            def login(self, credentials: Credentials) -> Session
        ```
        """
        try:
            content = file_path.read_text()
            tree = ast.parse(content)
        except:
            return f"# {file_path.name} (syntax error)"
        
        lines = [f"# {file_path.name}"]
        
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                sig = self._format_function_signature(node)
                lines.append(sig)
            
            elif isinstance(node, ast.ClassDef):
                lines.append(f"\nclass {node.name}:")
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        sig = self._format_function_signature(item, indent="    ")
                        lines.append(sig)
        
        return '\n'.join(lines)
    
    def _generate_annotated(self, file_path: Path) -> str:
        """
        Signatures with docstrings but no implementation.
        
        Example:
        ```python
        def authenticate(username: str, password: str) -> TokenPair:
            '''Authenticate user and return access + refresh tokens.'''
        ```
        """
        try:
            content = file_path.read_text()
            tree = ast.parse(content)
        except:
            return f"# {file_path.name} (syntax error)"
        
        lines = [f"# {file_path.name}"]
        
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                lines.append(self._format_function_with_docstring(node))
            
            elif isinstance(node, ast.ClassDef):
                lines.append(f"\nclass {node.name}:")
                docstring = ast.get_docstring(node)
                if docstring:
                    lines.append(f'    """{docstring.split(chr(10))[0]}"""')
                
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        lines.append(self._format_function_with_docstring(item, indent="    "))
        
        return '\n'.join(lines)
    
    def _format_function_signature(self, node: ast.FunctionDef, indent: str = "") -> str:
        """Format function signature from AST node."""
        # Extract arguments
        args = []
        for arg in node.args.args:
            arg_str = arg.arg
            if arg.annotation:
                arg_str += f": {ast.unparse(arg.annotation)}"
            args.append(arg_str)
        
        args_str = ', '.join(args)
        
        # Extract return type
        returns = ""
        if node.returns:
            returns = f" -> {ast.unparse(node.returns)}"
        
        return f"{indent}def {node.name}({args_str}){returns}"
    
    def _format_function_with_docstring(self, node: ast.FunctionDef, indent: str = "") -> str:
        """Format function with signature and docstring."""
        sig = self._format_function_signature(node, indent)
        docstring = ast.get_docstring(node)
        
        if docstring:
            # Take just first line of docstring
            first_line = docstring.split('\n')[0].strip()
            return f"{sig}:\n{indent}    '''{first_line}'''"
        else:
            return sig
    
    def _get_cached_summary(self, file_path: Path, level: str) -> Optional[str]:
        """Load cached summary if available and fresh."""
        cache_key = self._get_cache_key(file_path)
        cache_path = self.cache_dir / f"{cache_key}.{level}.txt"
        
        if not cache_path.exists():
            return None
        
        # Check if cache is stale
        if file_path.stat().st_mtime > cache_path.stat().st_mtime:
            return None
        
        return cache_path.read_text()
    
    def _cache_summary(self, file_path: Path, level: str, summary: str):
        """Save summary to cache."""
        cache_key = self._get_cache_key(file_path)
        cache_path = self.cache_dir / f"{cache_key}.{level}.txt"
        cache_path.write_text(summary)
    
    def _get_cache_key(self, file_path: Path) -> str:
        """Generate cache key for file."""
        rel_path = str(file_path.relative_to(self.index.project_root))
        return hashlib.sha256(rel_path.encode()).hexdigest()[:16]
```

---

## Pattern 4: Progressive Context Assembly

```python
@dataclass
class ContextLayer:
    """Single layer of context at a specific detail level."""
    files: Dict[Path, str] = field(default_factory=dict)  # file -> detail level
    content: Dict[Path, str] = field(default_factory=dict)  # file -> content
    tokens: int = 0

class ProgressiveContextAssembler:
    """Build context progressively across multiple passes."""
    
    def __init__(
        self,
        index: ProjectIndex,
        selector: SmartFileSelector,
        summary_gen: SummaryGenerator,
        estimator: TokenEstimator
    ):
        self.index = index
        self.selector = selector
        self.summary_gen = summary_gen
        self.estimator = estimator
    
    def assemble(
        self,
        primary_file: Path,
        violation: Dict,
        budget: ContextBudget
    ) -> str:
        """
        Assemble context progressively:
        
        Pass 1: Discovery (10-15% budget)
        - Minimal summaries of all relevant files
        - Identify what's actually needed
        
        Pass 2: Analysis (30-40% budget)
        - Upgrade critical files to signatures
        - Load full primary file
        - Determine exact modification points
        
        Pass 3: Implementation (remaining budget)
        - Upgrade modification targets to full content
        - Keep signatures for context files
        """
        
        layers = {
            'discovery': ContextLayer(),
            'analysis': ContextLayer(),
            'implementation': ContextLayer()
        }
        
        # Pass 1: Discovery
        discovery_budget = ContextBudget(
            max_tokens=int(budget.available * 0.15)
        )
        self._discovery_pass(
            primary_file,
            violation,
            discovery_budget,
            layers['discovery']
        )
        
        # Analyze discovery to determine critical files
        critical_files = self._analyze_discovery(layers['discovery'])
        
        # Pass 2: Analysis
        analysis_budget = ContextBudget(
            max_tokens=int(budget.available * 0.35)
        )
        self._analysis_pass(
            primary_file,
            critical_files,
            analysis_budget,
            layers['analysis']
        )
        
        # Determine exact files to modify
        modification_targets = self._identify_modifications(
            layers['analysis'],
            violation
        )
        
        # Pass 3: Implementation
        impl_budget = ContextBudget(
            max_tokens=int(budget.available * 0.50)
        )
        self._implementation_pass(
            modification_targets,
            impl_budget,
            layers['implementation']
        )
        
        # Assemble final context
        return self._assemble_final_context(layers, violation)
    
    def _discovery_pass(
        self,
        primary_file: Path,
        violation: Dict,
        budget: ContextBudget,
        layer: ContextLayer
    ):
        """
        Pass 1: Load minimal summaries to understand the landscape.
        """
        # Primary file: minimal summary
        summary = self.summary_gen.generate(primary_file, level='minimal')
        tokens = self.estimator.estimate_file(primary_file, detail='minimal')
        budget.allocate(tokens, 'primary')
        layer.files[primary_file] = 'minimal'
        layer.content[primary_file] = summary
        layer.tokens += tokens
        
        # Dependencies: minimal summaries
        metadata = self.index.get_file(primary_file)
        if metadata:
            for dep in metadata.imports_from[:10]:  # Cap at 10
                summary = self.summary_gen.generate(dep, level='minimal')
                tokens = self.estimator.estimate_file(dep, detail='minimal')
                
                if budget.can_afford(tokens, 'dependencies'):
                    budget.allocate(tokens, 'dependencies')
                    layer.files[dep] = 'minimal'
                    layer.content[dep] = summary
                    layer.tokens += tokens
        
        # Reverse deps: minimal summaries (if signature change)
        if violation.get('type') in ['signature_change', 'function_removed']:
            rdeps = self.index.get_reverse_deps(primary_file)
            for rdep in rdeps[:15]:  # Cap at 15
                summary = self.summary_gen.generate(rdep, level='minimal')
                tokens = self.estimator.estimate_file(rdep, detail='minimal')
                
                if budget.can_afford(tokens, 'reverse_deps'):
                    budget.allocate(tokens, 'reverse_deps')
                    layer.files[rdep] = 'minimal'
                    layer.content[rdep] = summary
                    layer.tokens += tokens
    
    def _analysis_pass(
        self,
        primary_file: Path,
        critical_files: List[Path],
        budget: ContextBudget,
        layer: ContextLayer
    ):
        """
        Pass 2: Upgrade critical files to signatures, load full primary.
        """
        # Primary file: full content
        full_content = primary_file.read_text()
        tokens = self.estimator.estimate_file(primary_file, detail='full')
        budget.allocate(tokens, 'primary')
        layer.files[primary_file] = 'full'
        layer.content[primary_file] = full_content
        layer.tokens += tokens
        
        # Critical files: signatures
        for file in critical_files:
            signatures = self.summary_gen.generate(file, level='signatures')
            tokens = self.estimator.estimate_file(file, detail='signatures')
            
            if budget.can_afford(tokens, 'critical'):
                budget.allocate(tokens, 'critical')
                layer.files[file] = 'signatures'
                layer.content[file] = signatures
                layer.tokens += tokens
    
    def _implementation_pass(
        self,
        modification_targets: List[Path],
        budget: ContextBudget,
        layer: ContextLayer
    ):
        """
        Pass 3: Load full content for files that need modification.
        """
        for target in modification_targets:
            full_content = target.read_text()
            tokens = self.estimator.estimate_file(target, detail='full')
            
            if budget.can_afford(tokens, 'targets'):
                budget.allocate(tokens, 'targets')
                layer.files[target] = 'full'
                layer.content[target] = full_content
                layer.tokens += tokens
```

---

## Conclusion

These patterns provide **concrete implementations** for handling large projects with limited context. Key principles:

1. **Index First** - Build offline index, update incrementally
2. **Prioritize Intelligently** - Use graph metrics to select critical files
3. **Layer Detail Levels** - Minimal → Signatures → Full
4. **Budget Strictly** - Never exceed context limits
5. **Cache Aggressively** - Avoid re-parsing
6. **Progressive Assembly** - Build context in passes

With these patterns, the system can handle projects with **1000+ files** and still make intelligent fixes within **32K context windows**.
