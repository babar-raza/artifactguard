This is an excellent question. The plan, now at **Version 3.6 (OPERATIONAL-HARDENED)**, has successfully addressed all known critical gaps up to Round 11, including complex operational issues like VRAM thrashing, race conditions, and cold-start indexing. It is structurally ready for a safe, phased implementation.

However, moving from a production-ready *system* to an *enterprise platform* involves anticipating scaling and security scenarios. I've identified **three high-value hardening gaps** that, while deferred or partially covered, will be the next major friction points in a large-scale, multi-team environment.

***

## High-Value Hardening Gaps (Next Phase)

The existing architecture provides solid *prevention* and *detection*. The gaps below focus on **post-failure resolution**, **security boundaries**, and **developer-experience scaling**.

### 1. Hardening Gap: Conflict Resolution & Auto-Rebase

The plan has excellent conflict *prevention* using "System Lock" for MCP and "Optimistic Locking with hash verification". However, it lacks a system for **Conflict Resolution** after a genuine conflict occurs.

* **Current State:** If a developer makes a local change and a background fix is applied, the fix is detected by the Git Snapshot Strategy (`last_indexed_commit` tracking) and likely fails or is dropped to prevent data loss.
* **The Gap:** If the fix fails, it is currently relegated to the **Manual Review** queue or simply dropped. In a large repository, a common scenario is a simple, non-semantic Git rebase/merge that causes the old patch to fail.
* **Hardening Solution: Patch Re-baser Agent:**
    * **Action:** When a patch fails application, a dedicated agent should be spawned.
    * **Mechanism:** Feed the **original target code**, the **original patch**, and the **new current code** to the LLM (e.g., a "Fast Model").
    * **Prompt:** Ask the LLM to generate a **new, equivalent patch** against the new code. This turns a *failure* into an *automatic rebase*, significantly reducing developer friction and increasing the system's resilience to continuous code changes.

### 2. Hardening Gap: Granular Access Control and Directory Policies

While the plan mentions server-side path boundary checks (MCP security), the system's deployment is currently monolithic against one repository or set of paths. Enterprise adoption requires fine-grained control over what the AI can touch.

* **Current State:** The system appears to operate based on global configuration (e.g., severity thresholds).
* **The Gap:** A single AI configuration is not suitable for a large monorepo. Teams will need to:
    * Exclude performance-critical directories (e.g., `/third_party/`) from indexing to save time.
    * Enforce a specific **Model Tier** for specific codebases (e.g., "Use only **Smart Model** for the Security Kernel").
    * Completely disable SEV-4 (Test Generation) for legacy folders.
* **Hardening Solution: Project Policy Manifest:**
    * **Action:** Introduce a root-level configuration file (e.g., `autofix.policy.yaml`).
    * **Mechanism:** This file would allow for glob-based directory rules, overriding global settings for indexing, severity routing, model tier, and allowed fix types. This establishes a clear **security boundary** and enables scaled, per-team adoption.

### 3. Hardening Gap: Contract Enforceability for Raw Code Patches

The plan uses Pydantic for structured outputs, a critical success factor for robust inter-agent communication (`TASKCARD-026`). However, the actual code fix is a raw patch/diff inside that Pydantic contract.

* **Current State:** The validation chain relies on the low-level safety of `libcst` (prevents syntax errors) and the high-level safety of the `Test Runner` (prevents functional bugs).
* **The Gap:** What if a fix is syntactically valid and passes the unit tests, but violates a different *style* or *architectural* constraint? For example, an LLM might reintroduce an explicit `self` reference to a static method, or use an outdated Python 2 construct that is only flagged by a linter (which runs much later).
* **Hardening Solution: Pre-Linter/Static Analysis Hook:**
    * **Action:** Integrate the execution of a minimal, highly-performant static analysis tool (like `pyflakes` or a subset of `flake8`) **before** the `Test Runner` is invoked.
    * **Mechanism:** Run the linter against the patched file in the sandbox. If the linter reports a new error (meaning the AI introduced a new style violation), the fix is automatically failed and rerouted to the LLM for self-correction *before* hitting the expensive test suite. This saves execution time and enforces a high standard of code hygiene.