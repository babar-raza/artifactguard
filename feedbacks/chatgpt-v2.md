Short answer: your v3.3 plan is *very* close. MCP, multi-LLM, prompt mgmt, and contracts are all nailed. The only real gaps now are about **explicit large-repo strategy** and **how docs/tests discovery works without ever blowing context**.

I’ll break it into:

* ✅ What’s already covered
* ⚠️ Gaps specifically for “huge project + hundreds of docs/tests + small context”
* 💡 Concrete additions you can make to the plan (new ADs / taskcards)
* 🧪 How this looks end-to-end on a big repo in practice

---

## 1. What you’ve already fixed in v3.3

From the top section of the new plan you now have:

* **AD-11: MCP Integration** – proper MCP server with tools like `validate_file`, `fix_file`, `preview_fix`, etc., usable from Claude Code, Kilo Code, ChatGPT Codex, Cursor without custom extensions. 
* **AD-12: LLM Provider Abstraction (LiteLLM)** – single `LLMProviderManager` with provider configs (`ollama`, `openai`, `anthropic`, `company_oss`) and `ContextAdapter` for smart truncation based on `context_limit`. 
* **AD-13: Prompt Management & Versioning** – external YAML templates, template registry, Thompson Sampling for A/B testing. 
* **AD-14: Agent Communication Contracts** – Pydantic + Instructor enforcing structured outputs and 99% “expected results” behaviour. 

Plus earlier rounds already gave you:

* Python-first plugin architecture and validators contract (AD-1, AD-2). 
* Persistent queue in SQLite with crash recovery (AD-4). 
* Performance caps & rate limiting (AD-10). 
* ReferenceValidator, TestValidator, DOCGENValidator + DOCGENHandler for markers. 

So 1–4 from your earlier message (MCP, multi-LLM, prompts external, contracts) are **actually done** in the plan.

The missing piece is: **“OK, but how does this behave on a 5k-file repo with 400 tests and 200 docs when I only have 128K context?”**

---

## 2. Remaining gaps for huge repos + small context

### Gap A – Project-wide docs/tests *discovery* is implicit, not a first-class design

Right now:

* You rely on **project-specific validation command** (from `.auto-fix.yaml`) and a set of validators (SignatureDiff, DocstringValidator, DOCGENValidator, TestValidator). 
* You also have **reverse dependency search / `get_dependents()`** for cross-file fixes. 

That’s *good*, but for a huge repo with “hundreds of docs and tests” there is still no **explicit repository index** answering:

* “Which functions/classes exist?”
* “Which tests reference them?”
* “Which docs / DOCGEN markers cover them?”
* “What’s already in sync vs missing?”

Without an index, each validator run tends to rediscover this information from scratch, which becomes expensive and fuzzy.

> **Missing:** a persistent **Repo Coverage Index** (symbols, tests, docs) that validators and fixers can query instead of re-scanning the entire tree every time.

---

### Gap B – Markdown docs story is fuzzy

The plan clearly covers:

* **Docstrings**
* **DOCGEN markers**
* API docs generated “from code + docstrings” via DOCGEN, not direct `.md` rewriting. 

But you now explicitly worry about “hundreds of docs”. If those are **Markdown/Hugo/docs repo files**, the current plan does not:

* Define how they are discovered and mapped to code symbols.
* Define how a given code change leads to a specific `.md` section being updated.
* State whether Phase 1 will *ignore* free-form docs and only keep DOCGEN-based docs in sync.

Right now the reader has to infer that “DOCGEN → separate docgen pipeline → docs”, which is fine, but not spelled out.

> **Missing:** either
>
> * “Phase 1 scope: only docstrings + DOCGEN, external `.md` docs are handled by your existing docgen pipeline”, **or**
> * A small “DocSync” story: how you map functions → specific `.md` files/sections.

---

### Gap C – Small-context strategy is generic, not doc/test-specific

AD-12’s `ContextAdapter` already does **smart truncation** (preserve `function_signature`, `imports`, `violations` sections; truncate `code_body` intelligently). 

However, for docs/tests you really want to be *extra* explicit:

* Never send full 2k-line test files.
* Never send entire multi-page docs sections.
* Use **hierarchical context**: symbol-level → file-level summary → project-level micro-summary.

> **Missing:** a specialised **ContextBuilder for tests/docs** that guarantees:
>
> * Only the *relevant* test block(s) or doc section go into the prompt.
> * Large files are automatically sliced into sections and processed per section.
> * All of this still flows through the existing `ContextAdapter`/LiteLLM path.

---

### Gap D – Large-repo scheduling / modes aren’t explicit

You have **performance guardrails** (max runtime, max fixes per day, max queue depth). 

But for “hundreds of docs/tests” there’s still a *process* question:

* When do you do a **full repository scan** vs incremental?
* How do you keep the coverage index fresh without re-running an expensive global validator on every save?
* How do you avoid the queue exploding the first time you run it on a legacy repo?

> **Missing:** a clear split between:
>
> * **Incremental mode (on save)** – only inspect changed code + its dependents.
> * **Full scan / discovery mode** – run manually or nightly, populating the index, but *not* in the hot path.

---

### Gap E – No “big project + 128K context” acceptance test

You *do* have canonical acceptance tests and performance constraints, but there isn’t a:

> “Spin up a synthetic large repo, constrain model context, and prove that the system still behaves.”

Something like:

* 2–3k Python files
* 300+ tests
* 100–200 DOCGEN markers
* Force `context_limit` down (e.g., 32k or 64k) in `global.yaml` for `company_oss` in test mode and assert:

  * No prompts exceed the limit.
  * Fix queue progresses.
  * Coverage index correctly drives discovery.

That’s not in the plan yet.

---

## 3. How I’d update the plan (concrete patches)

You don’t need to rewrite everything – just add **two new ADs** + **one small taskcard** and a short **“Large Repo Behaviour”** section.

### AD-15: Repository Coverage Index (Docs + Tests)

**Problem:** Large projects with hundreds of tests/docs need a reliable way to know *what exists* and *what’s missing* without re-scanning everything or using the LLM as a search engine.

**Decision:** Introduce a **SQLite-backed repository index** that tracks symbols, tests, and docs; all validators and fixers query this index.

**Sketch:**

* **Schema:**

  * `symbols(symbol_id, file_path, name, kind, signature_hash, last_seen_commit)`
  * `tests(id, file_path, target_symbol, kind, last_seen_commit)`
  * `docs(id, file_path, target_symbol, anchor, source)`
    (`source = "DOCGEN" | "manual" | "mixed"`)

* **Indexer CLI:**

  * `autofix index`

    * Parses Python AST for symbols.
    * Scans tests (imports + simple heuristics to map to symbols).
    * Scans DOCGEN markers and (optionally) `.md` files to map sections to symbols.
  * `autofix index --incremental`

    * Uses `git diff` or file mtimes to update only changed files.

* **Usage:**

  * `ReferenceValidator` and `TestValidator` use the index to:

    * Decide which tests should exist for a changed symbol.
    * Detect “missing tests/docs” as explicit violations with SEV-4 / SEV-3.
  * DOCGEN pipeline can use it to know which docs to regenerate.

**Acceptance criteria (you can add bullets):**

* [ ] `autofix index` runs in O(n) over files and is bounded by sane runtime on your largest repo.
* [ ] Validators never walk the entire filesystem; they use the index + `git diff`.
* [ ] You can query “coverage” for a symbol (has tests? has docs?) from the CLI.

---

### AD-16: Hierarchical Context Builder for Docs & Tests

**Problem:** Tests and docs can be huge. Even with 128K context you can’t safely stuff “whole test file + whole doc + whole module” into a prompt.

**Decision:** Introduce a **ContextBuilder** layer that constructs minimal, hierarchical context for each fix (symbol → local neighborhood → summaries), then hands that to `ContextAdapter`.

**Responsibilities:**

* For **tests**:

  * Parse test file into logical blocks (one function or class at a time).
  * For a given symbol, include:

    * Target function’s source code.
    * Only the *related* test block(s) (matching name or mapping from index).
    * A short, precomputed project-level summary (e.g., from DOCGEN marker).
  * Never include more than N test blocks per call (configurable).

* For **docs**:

  * Parse Markdown into sections (H2/H3 anchors).
  * For a symbol, include:

    * That specific section (or create a new one).
    * The function signature + DOCGEN marker as ground truth.
  * If doc is very large, summarise the “context above” and “context below” and send just the section + 2 short summaries.

* For **small context models (OSS 5.1)**:

  * Use `ContextAdapter`’s `preserve_sections` for:

    * `function_signature`
    * `docgen_marker`
    * `violations`
    * `target_section` / `target_test_block`
  * Truncate everything else aggressively.

**What to add to plan:**

* A short AD-16 section under Architectural Decisions.
* Note that `ContextBuilder` is used by all test/doc prompt templates (docstring, test generation, docgen prompts in AD-13). 

---

### TASKCARD-027: Repo Index + Large-Repo Acceptance Test

One small combined taskcard is enough:

1. Implement `RepoIndex` (SQLite + scan script).
2. Wire validators to use the index.
3. Create a **synthetic large repo** fixture for tests; override `context_limit` for provider to something small (e.g., 32k) and assert:

   * No `LLMProviderManager.generate()` call is rejected because of context overflow (thanks to `ContextAdapter`). 
   * Fix queue drains successfully under load. 

You can hang this off Phase 2 / Option B/C so it doesn’t block MVP, but it answers your “bullet proof for huge repos” concern.

---

### “Large Repo Behaviour” section (one short paragraph in the doc)

Add a small subsection under Workflow Integration / Performance:

> **Large Repositories (Docs + Tests)**
>
> * Discovery and staleness detection are done via **RepoIndex + validators**, not LLMs.
> * On save: we only:
>
>   * Use `git diff` to find changed symbols.
>   * Query RepoIndex to find related tests/docs.
>   * Enqueue *targeted* fix events (one symbol/section at a time).
> * Full repo scans (`autofix index`, `autofix full-scan`) are **manual/nightly**, not in the hot path.
> * All LLM calls use `ContextBuilder + ContextAdapter` to keep prompts within each provider’s `context_limit`, with OSS 5.1 explicitly supported.

That single paragraph, plus AD-15/16, makes the plan explicitly safe for “huge project + small context”.

---

## 4. How this actually works on a huge repo (intuitive picture)

Imagine `site-data-warehouse` with:

* 2,000+ Python files
* 300+ test files
* 150 DOCGEN markers and docs

### Bootstrap

1. You run:

   ```bash
   autofix index
   ```

   * RepoIndex scans code, tests, DOCGEN markers, maybe docs.
   * It builds a mapping: symbol → tests → docs.

2. You run the canonical acceptance test suite once to ensure everything is wired. 

### Normal workflow (on save, tiny context model)

1. You or Claude Code change `src/agents/content_validator.py`.

2. Watcher sees change → runs project validator command. 

3. Validators:

   * Use `git diff` to find changed functions.
   * Use RepoIndex to find affected tests/docs.
   * Emit JSON violations (e.g., “SEV-4: test coverage missing for X”, “SEV-3: DOCGEN marker incomplete for X”). 

4. Each violation becomes a **small FixEvent** in SQLite queue (1 symbol + a few test/doc blocks). 

5. The MCP-exposed worker picks events and asks `LLMProviderManager.generate()`:

   * Provider manager chooses `oss-5.1` (128K) or some other API model based on `task_severity`. 
   * `ContextBuilder` builds minimal prompt (function, relevant tests/docs).
   * `ContextAdapter` truncates if needed but always preserves signature + violations + target section.

6. Patch Guard applies targeted patch (only the function, test block, or doc section). 

7. Test Runner runs only affected tests (or your configured subset) and gatekeeps the change. 

At no point are you pushing entire repos or 200-line docs into a single call, and small-context models are protected by both **prompt slicing** and **ContextAdapter**.

---

If you want, next step I can:

* Draft **AD-15/AD-16** and **TASKCARD-027** in your exact document style so you can paste them straight into `auto_fix_code.md`.
