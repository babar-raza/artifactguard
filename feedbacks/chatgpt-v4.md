Short answer: this version is *very* strong. You’ve basically closed all the big gaps we talked about (MCP, provider abstraction, large-repo indexing, context budgeting, contracts). The remaining gaps are now mostly around deployment/ops, a few edge cases for really big or weird repos, and some “how will this behave in a team of mixed machines” questions.

I’ll focus only on things that still look underspecified or fragile, not what’s already good.

---

## 1. Team-wide adoption & low-resource machines

You’ve nailed MCP integration and multi-provider LLM support: anyone with Claude Code / Kilo Code / Codex can *call* the system now.  And LiteLLM means they don’t need a GPU if they’re happy to use OpenAI/Claude or the company OSS 5.1 model. 

**What’s still missing:**

* The document implicitly assumes **each developer runs the full engine locally**:

  * File watcher
  * SQLite queue
  * Repo index
  * LLM calls (local or remote)

* There’s **no explicit “remote engine” / multi-user mode**, where:

  * The auto-fix engine runs on *your* big machine or a dev server.
  * Other developers’ IDEs talk to it over MCP/HTTP.
  * Their local machines don’t have to run watchers, indexes, or models at all.

For colleagues with weak laptops or no Docker/WSL, “local engine + remote LLM” might still be heavy. You probably want an explicit **AD-18: Deployment Modes** that defines at least:

1. **Local Dev Mode (current default)**

   * Watcher + index + queue + LLM run on the developer machine.
2. **Shared Dev Server Mode**

   * Engine runs next to the repo on a beefy box.
   * IDEs connect via MCP over SSH / TCP.
   * File paths are server-side, not local disk.
3. **CI-Only Mode**

   * No watcher.
   * Only `autofix validate` / `autofix fix` invoked from CI jobs.

And some acceptance criteria like:

* “Teammate with only VSCode + Claude Code, no WSL/Docker, can still use `validate_file` and `fix_file` via MCP pointing at remote server.”

---

## 2. Windows / WSL / sandbox reality

AD-5 defines sandbox levels using **firejail** and Docker-in-Docker.  That’s great for Linux, but:

* Firejail does not exist on Windows.
* Docker-in-Docker is messy even on Linux, and basically non-standard on Docker Desktop for Windows.
* Colleagues may never install WSL.

Right now the plan doesn’t specify:

* What happens when `sandbox_level: medium` is configured on Windows.
* Whether Windows users are expected to run under WSL2 only.
* Whether there’s an automatic fallback to `light` (AST-only) sandbox when firejail/Docker aren’t available.

**Suggestion**

Add explicit cross-platform behaviour:

* Detect OS + tool availability at startup:

  * If firejail missing → downgrade `medium` to `light` with a clear log.
  * If Docker unavailable → disable `heavy`.
* Document a **“Windows profile”**:

  * `sandbox_level: light`
  * `secrets_detection: true`
  * No firejail/DIND, but still AST validation + secrets scans on patches. 
* Decide whether **WSL is required** for full features and state that plainly.

Right now a Windows dev following the config examples literally will get cryptic process-level errors rather than a graceful downgrade.

---

## 3. Non-git repos, HEAD edge cases, and branch switches

You’ve thought about non-git projects for **snapshots** (fallback to `.autofix/snapshots` copies).  But a lot of the more advanced logic **assumes Git exists and HEAD is meaningful**, e.g.:

* `DiffAnalyzer` uses `git diff HEAD <file>` to build structured changes. 
* Snapshot strategies use `git stash`, `git commit`, branches, and tags. 

Gaps:

1. **Non-git project + DiffAnalyzer = failure**

   * `git diff HEAD` will just fail in a non-git directory or before the first commit.
   * Plan doesn’t define fallback (e.g., diff vs a cached “last seen” version).

2. **Branch switching / large rebases**

   * Index & DiffAnalyzer assume the baseline is HEAD of current branch.
   * If a dev does `git switch` or `git pull` touching hundreds of files, your:

     * Index
     * Queue
     * Snapshots
       can all be out of sync in weird ways.

**Suggestion**

Extend the git assumptions explicitly:

* Add a **non-git diff mode**:

  * If `git rev-parse` fails, DiffAnalyzer falls back to `difflib` against the last snapshot (from your snapshot manager) instead of HEAD.
* Store in your index metadata:

  * `last_indexed_commit` hash.
  * On startup or before first fix:

    * If commit changed *and* more than N files differ from index → trigger `autofix index --rebuild`.
* Decide what happens on **branch change while queue has pending jobs**:

  * Simplest: on detecting commit hash change, fail / drain all pending jobs with a clear message: “Repo changed (new commit), re-run validation.”

---

## 4. Repository index correctness on big structural changes

AD-15’s repository index is one of the best parts of this update. It solves the O(n) reverse-dependency problem and gives you O(1) lookups for reverse deps, tests, tags, etc. 

But a few edge cases aren’t covered:

1. **Bulk operations**

   * `git mv src/core src/core_v2`
   * `git rm` of large trees
   * Large `git pull` that renames or deletes files

The current pseudocode for `update_incremental` and `get_reverse_deps` only deals with files you explicitly pass as “changed”.  There’s no story for:

* Deleted files lingering in the index.
* Renamed files (index still keyed by old path).
* Tag metadata referencing files that no longer exist.

2. **Index freshness vs working tree**

You mention “index automatically rebuilds if stale (>24h old)” in acceptance criteria, but the mechanism isn’t defined from what we see. 

**Suggestions**

* Add an **index integrity check**:

  * Store `last_indexed_commit` and `file_count` in a small metadata table.
  * On startup:

    * If commit changed and the number of modified/renamed/deleted files > threshold → full rebuild.
* Ensure `update_incremental` handles:

  * `deleted` → remove rows from `files` and `symbols`.
  * `renamed` → treat as delete+add or use `git status --porcelain` to get rename info.
* Add explicit acceptance criteria like:

  > “After `git mv src/core src/core_v2` and `autofix index --rebuild`, reverse deps and tags reflect new paths; no rows reference old paths.”

Without that, big structural changes in large repos could leave the index misleading, which directly undermines your “bulletproof on huge projects” requirement.

---

## 5. Docs / non-Python artifacts are still underspecified

The core problem statement included **API docs and docs examples** as artifacts that go stale when code changes.  The new plan is excellent for:

* Tests
* Docstrings
* Type hints
* DOCGEN markers

But for *external docs* (Markdown, Sphinx, etc.):

* The index schema has `doc_files` but there’s **no algorithm defined** for:

  * Discovering which docs map to which code symbols/files. 
  * Surfacing doc-out-of-sync violations.
  * Selecting appropriate docs into context for fixes.

Given your real world (lots of KB + docs), this is important.

**Suggestions**

Add a small sub-design for documentation:

* Doc discovery:

  * Scan `docs/`, `docs/api/`, `*.md` and `*.rst`.
  * Heuristics:

    * Filename match (`utils.md` ↔ `utils.py`).
    * Explicit `DOCGEN:` markers inside docs.
    * Sphinx cross-refs (`:func:`, `:mod:`).
* Store mappings in `doc_files` and maybe a separate `docs` table.
* Extend violation types:

  * `outdated_example`, `missing_doc_for_public_api`, etc.
* Integrate with context builder:

  * For doc-related violations, include short annotated summaries of the relevant docs rather than full text.

Right now, tests and code are covered to a high degree, but docs are only mentioned conceptually.

---

## 6. MCP / HTTP security & path isolation

AD-11 and the VSCode HTTP API define useful endpoints but treat everything as **implicitly trusted and local**.  

That’s fine while:

* Everything runs on localhost.
* Only you run the engine.

But as soon as you:

* Run the HTTP API on a shared dev box, or
* Expose the MCP server to remote tools over SSH port forwarding,

you want a few hard guarantees:

1. **Path safety**

   * Right now `file_path` comes straight from the MCP tool or HTTP call.
   * There’s no explicit requirement that it must be inside the configured repo root.
   * A malicious or buggy tool could ask you to edit `/home/user/.ssh/authorized_keys`.

2. **Authentication / multi-user isolation**

   * The HTTP API has no auth or multi-user scoping.
   * The plan doesn’t constrain how multiple users on the same machine share or isolate:

     * Queues
     * Index
     * Snapshot directories

**Suggestions**

Add a minimal security contract:

* Config: `allowed_roots` (list of directories).
* On every API/MCP entry point:

  * Normalize & resolve `file_path`.
  * Reject if it’s not under one of the allowed roots.
* For non-localhost usage:

  * Optionally require a bearer token or shared secret for HTTP endpoints.
* For multi-user dev server:

  * Each user’s config points to a separate workspace path & state directory
    (e.g., `~/.autofix/{project}`), or
  * The engine runs one container per user.

It doesn’t need to be complicated, but the **path boundary** should be explicit in the doc.

---

## 7. Watcher vs MCP vs CLI – arbitration

You have:

* A **file watcher** feeding events into a queue with a global lock (“one fix at a time”). 
* MCP tools `fix_file`, `preview_fix`, `undo_fix`. 
* CLI flows (`autofix review`, `autofix index`, etc.). 

Gaps:

* The document doesn’t describe what happens if:

  * Watcher has queued a fix for `utils.py`, and
  * MCP `fix_file("utils.py")` is called at the same time.
* You have an **origin flag** idea for avoiding infinite loops (`user` vs `system`),  but no similar concept for:

  * “this event came from MCP vs watcher vs CLI”.

**Suggestions**

Document a simple arbitration strategy:

* All front-ends (watcher, MCP, CLI) push into the **same persistent queue** with:

  * `origin` field: `watcher | mcp | cli`.
* Rule of thumb:

  * Only one fix per file at a time (file-level lock, not just global).
  * If a file has a queued fix and MCP issues `fix_file`:

    * Either:

      * Return “busy, already fixing this file; check status”; or
      * Coalesce events into a single fix job.
* Clarify that **MCP/CLI should never bypass the queue** – they should just enqueue jobs with different origins.

That keeps behaviour deterministic and debuggable.

---

## 8. Test strategy for the engine itself

Your plan is very explicit about:

* Running `pytest` on the *project under auto-fix*. 
* Validation contracts, structured responses, confidence scoring, etc.

What’s not spelled out is **how you will test the auto-fix engine**:

* Unit tests for:

  * Severity classifier (including the SEV-4-SAFE vs SEV-5-REVIEW split). 
  * DiffAnalyzer (changed function detection).
  * ProjectIndexer (reverse deps, tags, priority scores).
  * ContextBudget constraints.
* Integration tests on small synthetic repos:

  * Tiny repo with TDD scenario (tests are truth).
  * Large repo with 200+ files and many dependents.
* End-to-end tests:

  * Start watcher + engine.
  * Simulate edits.
  * Assert:

    * Correct fixes are applied.
    * Wrong ones are rejected/queued for review.
    * No infinite loops.

Given your “bulletproof on complex projects” goal, I’d add a small **“Testing & Verification” section** that defines:

* A repo matrix (small / medium / large).
* A scenario matrix (TDD vs code-truth, heavy tests vs minimal tests).
* CI goals (e.g., engine’s own tests must pass before enabling auto-apply mode in that repo).

Right now the *project* gets tested, but the *engine* doesn’t have an explicit test plan in this doc.

---

## 9. Safe defaults vs “experiments” (prompts & providers)

Prompt management + Thompson Sampling is awesome, but it introduces **nondeterminism**. 
Combined with LiteLLM provider fallback, the same violation could be fixed by different:

* Prompt variants
* Models
* Providers

That’s powerful, but for first adoption inside the company you probably want:

* **Deterministic defaults** until you trust the system.
* A clear “experiments enabled” switch.

**Suggestion**

Add config like:

```yaml
experiments:
  prompts_enabled: false   # default
  providers_enabled: false # default (no random provider picks)
```

And make it explicit that:

* In “safe mode”:

  * You always use `v1` or a configured “stable” prompt.
  * You always use a specific model/provider (e.g., OSS-5.1 or qwen-7b).
* Only when you flip these flags to `true` do you let Thompson Sampling & provider fallbacks kick in.

This will make debugging and team trust much easier.

---

## 10. Overall: does it now address “huge projects + small context”?

On your specific worry:

> “how the system will work with complex and huge projects… with small context size”

You’ve added exactly the right primitives:

* **Repository Coverage Index** for O(1) reverse deps, test/doc links, and tagging. 
* **Smart priority scoring + tag overrides** so critical files always get context first.  
* **Hierarchical Context Builder** with multi-level summaries and strict token budget.  
* **ContextBudget** that hard-caps tokens and reserves output space. 
* **Context-aware provider choice** (LiteLLM) so big contexts go to bigger models, with smart truncation.  

Conceptually, that answers the “how will this ever fit?” question.

The remaining gaps are mostly:

* Keeping the **index correct** under messy real-world git usage.
* Handling **remote / multi-user deployment** cleanly.
* Tightening **security and arbitration** when the system is called from many tools.

If you plug those, you’re very close to something you can actually roll out to your team without nasty surprises.
