🔍 Gap Analysis: Auto-Fix System v3.5
The document is comprehensive and production-ready, but I've identified 11 gaps that could cause issues during implementation or operation at scale. These are organized by severity.

🔴 CRITICAL (3 gaps) — Could cause system failures
Gap 1: No Graceful Degradation for Phase 3 Components
Problem: If the SQLite index becomes corrupted, or Jedi/pydeps fails, the entire system could fail. There's no fallback to the "dumb" Phase 1 behavior.
Risk Scenario:
1. Index file corrupted (disk issue, concurrent writes)
2. ProjectIndexer.get_reverse_deps() throws exception
3. Entire fix pipeline fails
4. User sees: "Error: database is locked" or "Error: index not found"
Solution: Add fallback mode in TASKCARD-027:
pythonclass ProjectIndexer:
    def get_reverse_deps(self, file_path: Path) -> List[Path]:
        """Get reverse dependencies with fallback to glob scan."""
        try:
            return self._get_from_index(file_path)
        except (sqlite3.Error, FileNotFoundError) as e:
            logger.warning(f"Index unavailable, falling back to glob scan: {e}")
            return self._fallback_glob_scan(file_path)  # O(n) but works
    
    def _fallback_glob_scan(self, file_path: Path) -> List[Path]:
        """Emergency fallback: scan all files."""
        # Original WF-3 implementation
        module_name = file_path.stem
        return [f for f in self.project_root.glob('**/*.py') 
                if module_name in f.read_text()]
Add to config:
yamlintelligence:
  fallback_on_index_failure: true  # Default: graceful degradation
Effort: +0.5h to TASKCARD-027

Gap 2: Missing Telemetry for Phase 3 Components
Problem: The Prometheus metrics schema (AD-7, TASKCARD-009) was defined before Phase 3. New components have no observability.
Missing Metrics:

autofix_index_build_seconds — Time to build/rebuild index
autofix_index_files_total — Files in index
autofix_cache_hits_total / autofix_cache_misses_total — Cache effectiveness
autofix_context_budget_used_ratio — How full is context budget?
autofix_context_files_included / autofix_context_files_skipped — Selection quality
autofix_summary_generation_seconds — Per-level summary time

Solution: Update TASKCARD-009 to include Phase 3 metrics:
python# Add to src/telemetry/metrics.py

# Index metrics
INDEX_BUILD_TIME = Histogram('autofix_index_build_seconds', 'Index build duration')
INDEX_FILES = Gauge('autofix_index_files_total', 'Files in project index')

# Cache metrics  
CACHE_HITS = Counter('autofix_cache_hits_total', 'Cache hits', ['cache_type'])
CACHE_MISSES = Counter('autofix_cache_misses_total', 'Cache misses', ['cache_type'])

# Context metrics
CONTEXT_BUDGET_USED = Histogram('autofix_context_budget_used_ratio', 'Context budget utilization')
CONTEXT_FILES_INCLUDED = Histogram('autofix_context_files_included', 'Files included in context')
CONTEXT_FILES_SKIPPED = Counter('autofix_context_files_skipped_total', 'Files skipped', ['reason'])
```

**Effort:** +1h to TASKCARD-009 or new TASKCARD-032

---

#### Gap 3: Concurrent Access to SQLite Index Not Thread-Safe

**Problem:** If multiple autofix processes run (e.g., two terminals, or MCP server + file watcher), SQLite index could corrupt.

**Risk Scenario:**
```
Terminal 1: autofix index --rebuild
Terminal 2: File watcher triggers incremental update
→ "database is locked" or corruption
Solution: Add to TASKCARD-027:
pythonclass ProjectIndexer:
    def __init__(self, project_root: Path, config: Dict):
        self.db_path = project_root / '.autofix' / 'index.db'
        self._lock_path = self.db_path.with_suffix('.lock')
    
    @contextmanager
    def _db_lock(self):
        """File-based lock for cross-process safety."""
        import fcntl
        lock_file = open(self._lock_path, 'w')
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            lock_file.close()
    
    def update_incremental(self, changed_files: List[Path]):
        with self._db_lock():
            # Safe to update
            ...
Also: Use SQLite WAL mode for better concurrency:
pythonconn = sqlite3.connect(self.db_path)
conn.execute('PRAGMA journal_mode=WAL')
Effort: +0.5h to TASKCARD-027

🟡 HIGH (4 gaps) — Could cause operational issues
Gap 4: No Configuration Validation for Phase 3 Settings
Problem: TASKCARD-013 defines JSON Schema validation, but the schema doesn't include new sections from v3.4/v3.5:

intelligence section (index_path, rebuild_interval_hours, test_patterns, doc_patterns)
context_strategy section (preserve_sections, max_context_ratio, chunking)
tag_definitions in .autofix/tags.yaml

Solution: Update JSON Schema in TASKCARD-013:
json{
  "intelligence": {
    "type": "object",
    "properties": {
      "enabled": {"type": "boolean", "default": true},
      "index_path": {"type": "string", "default": ".autofix/index.db"},
      "rebuild_on_startup": {"type": "boolean", "default": true},
      "rebuild_interval_hours": {"type": "integer", "minimum": 1, "default": 24},
      "fallback_on_index_failure": {"type": "boolean", "default": true}
    }
  },
  "context_strategy": {
    "type": "object",
    "properties": {
      "max_context_ratio": {"type": "number", "minimum": 0.1, "maximum": 0.9, "default": 0.7},
      "preserve_sections": {
        "type": "array",
        "items": {"type": "string"},
        "default": ["violations", "target_function", "signature", "imports"]
      }
    }
  }
}
```

**Effort:** +0.5h to TASKCARD-013

---

#### Gap 5: No Memory/Disk Limits for Caching

**Problem:** TASKCARD-031 caches AST and summaries indefinitely. On large projects or long-running systems, cache could grow unbounded.

**Risk Scenario:**
```
Project: 2000 files, developed for 6 months
Cache: 2000 AST pickles + 8000 summaries (4 levels each)
Disk usage: 500MB+ of cache files
Solution: Add to TASKCARD-031:
yaml# global.yaml
caching:
  max_cache_size_mb: 100  # Default: 100MB
  eviction_policy: "lru"  # Least recently used
  max_age_days: 7         # Evict entries older than 7 days
pythonclass ContextCache:
    def __init__(self, cache_dir: Path, config: Dict):
        self.max_size = config.get('caching', {}).get('max_cache_size_mb', 100) * 1024 * 1024
        self.max_age = timedelta(days=config.get('caching', {}).get('max_age_days', 7))
    
    def _maybe_evict(self):
        """Evict old/excess entries."""
        total_size = sum(f.stat().st_size for f in self.cache_dir.glob('*'))
        if total_size > self.max_size:
            # Sort by access time, delete oldest
            files = sorted(self.cache_dir.glob('*'), key=lambda f: f.stat().st_atime)
            for f in files:
                f.unlink()
                total_size -= f.stat().st_size
                if total_size < self.max_size * 0.8:  # Evict to 80%
                    break
```

**Effort:** +0.5h to TASKCARD-031

---

#### Gap 6: Missing "File Deleted" Event Handling

**Problem:** The file watcher handles `file_change` events, but what happens when a file is deleted? The index becomes stale.

**Risk Scenario:**
```
1. Developer deletes src/utils.py
2. Index still thinks utils.py exists
3. get_reverse_deps() returns stale data
4. Fixes fail with "FileNotFoundError"
Solution: Add to TASKCARD-001 (Event Queue) and TASKCARD-027:
python# In watcher.py
class FileWatcher:
    def on_deleted(self, event):
        """Handle file deletion."""
        file_path = Path(event.src_path)
        if file_path.suffix == '.py':
            # Remove from index
            self.indexer.remove_file(file_path)
            # Clear caches
            self.cache.clear_cache(file_path)
            logger.info(f"Removed deleted file from index: {file_path}")

# In project_indexer.py
class ProjectIndexer:
    def remove_file(self, file_path: Path):
        """Remove file from index."""
        with self._db_lock():
            conn = sqlite3.connect(self.db_path)
            conn.execute('DELETE FROM files WHERE path = ?', (str(file_path),))
            conn.execute('DELETE FROM symbols WHERE file = ?', (str(file_path),))
            conn.commit()
```

**Effort:** +0.5h split across TASKCARD-001 and TASKCARD-027

---

#### Gap 7: No Bootstrap Mode for Large Existing Projects

**Problem:** First-time indexing of 1000+ files could take 30+ seconds. No progress indicator, no background mode.

**Risk Scenario:**
```
$ autofix start
Building index... (user waits 45 seconds with no feedback)
Solution: Add to TASKCARD-027:
pythondef build_full_index(self, progress_callback=None):
    """Build full index with progress reporting."""
    all_files = list(self.project_root.glob('**/*.py'))
    total = len(all_files)
    
    for i, file_path in enumerate(all_files):
        self._index_file(file_path)
        if progress_callback:
            progress_callback(i + 1, total)

# CLI with progress bar
@index.command()
def build():
    """Build project index."""
    from tqdm import tqdm
    
    with tqdm(total=100, desc="Indexing") as pbar:
        def update(current, total):
            pbar.n = int(current / total * 100)
            pbar.refresh()
        
        indexer.build_full_index(progress_callback=update)
Also: Add --background flag for async indexing:
bashautofix start --index-in-background  # Start immediately, index async
Effort: +0.5h to TASKCARD-027

🟢 MEDIUM (4 gaps) — Minor issues / edge cases
Gap 8: Circular Dependency Handling Not Documented
Problem: What if file_a.py imports file_b.py and vice versa? Does pydeps handle this? The document doesn't address it.
Solution: Add documentation note in AD-17:
markdown**Circular Dependencies:**
pydeps handles circular imports correctly by building a full dependency graph 
before computing reverse dependencies. Circular imports are represented as 
bidirectional edges in the graph.

Example: If A imports B and B imports A:
- get_reverse_deps(A) returns [B]
- get_reverse_deps(B) returns [A]

This is correct behavior - changes to A should check B, and vice versa.
Effort: +0h (documentation only)

Gap 9: Thompson Sampling + Variable Context Interaction Unclear
Problem: Thompson Sampling learns prompt performance, but context size varies with progressive assembly. Does a prompt that works with 80K tokens also work with 30K?
Solution: Add to AD-13 (Prompt Management):
markdown**Context-Aware Prompt Selection:**
Thompson Sampling tracks prompt performance separately for different context 
size buckets:
- Small (< 20K tokens)
- Medium (20K - 60K tokens)  
- Large (> 60K tokens)

This prevents selecting a prompt optimized for large contexts when only 
small context is available.
Implementation addition to TASKCARD-025:
pythondef record_outcome(self, task_type: str, variant: str, success: bool, context_tokens: int):
    """Record outcome bucketed by context size."""
    bucket = self._get_context_bucket(context_tokens)
    key = f"{task_type}:{variant}:{bucket}"
    # Track separately
Effort: +0.5h to TASKCARD-025

Gap 10: No End-to-End Tests for Phase 3 Integration
Problem: TASKCARD-010 acceptance tests predate Phase 3. No tests verify:

Index → Context Assembly → LLM → Fix pipeline
Cache invalidation during live editing
Tag priority affecting fix quality

Solution: Add to TASKCARD-010 (Task 10.3):
python# tests/e2e/test_phase3_integration.py

def test_indexed_fix_pipeline():
    """Test full pipeline with project index."""
    # Setup: Create 50-file project
    # Action: Modify signature in central file
    # Assert: Reverse deps detected via index (not glob)
    # Assert: Context includes prioritized files
    # Assert: Fix applied correctly

def test_cache_invalidation_on_edit():
    """Test cache updates when files change."""
    # Setup: Build index, generate summaries
    # Action: Modify file
    # Assert: Cache invalidated for that file
    # Assert: Summary regenerated on next access

def test_tag_priority_affects_context():
    """Test that tagged files get priority."""
    # Setup: Tag important_file.py as "critical"
    # Action: Trigger fix requiring context selection
    # Assert: important_file.py included even at budget limit
Effort: +1h to TASKCARD-010

Gap 11: Migration Path from Phase 1/2 to Phase 3 Not Documented
Problem: What happens when upgrading a running system? Does the index build automatically? Is there downtime?
Solution: Add "Upgrade Guide" section:
markdown## Upgrading to v3.4+ (Phase 3 Scale Features)

**Automatic Migration:**
On first start after upgrade, autofix will:
1. Detect missing index (`.autofix/index.db`)
2. Build index in background (no downtime)
3. Use fallback glob scan until index is ready

**Manual Migration (Recommended for 500+ file projects):**
```bash
# Build index before enabling (faster startup)
autofix index --rebuild

# Then start normally
autofix start
```

**Rollback:**
Phase 3 is backward-compatible. To disable:
```yaml
# global.yaml
intelligence:
  enabled: false  # Falls back to Phase 1/2 behavior
```
Effort: +0h (documentation only)

📊 Summary
SeverityCountEffort to Fix🔴 CRITICAL3+1.5h🟡 HIGH4+2h🟢 MEDIUM4+1.5hTotal11+5h
Recommendation: Address the 3 CRITICAL gaps before implementation. The HIGH gaps should be fixed before production deployment. MEDIUM gaps can be addressed post-launch.
Updated Effort: 99h → 104h (with all gaps closed)