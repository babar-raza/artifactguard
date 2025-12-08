# ArtifactGuard: Autonomous Code Quality Auto-Fix System (Living Document)

Automates detection, classification, and safe remediation of code-quality issues with strong safeguards (git snapshots, patch validation, and test gating). Built to run locally or in containers with optional GPU acceleration.

This README is a living document: it tracks the project intent, current state, roadmap, and where to find plans, docs, tests, and reports.

## Problem & Goal

- Manual cleanup of style, imports, docstrings, tests, and small logic issues slows teams and makes quality inconsistent.
- CI failures from formatting or missing documentation waste developer time.
- AI-generated fixes can be risky without guardrails.

ArtifactGuard solves this by pairing severity-based routing (direct tools, AI, or human review) with strong safety layers (git snapshots, patch guard, tests, telemetry) to deliver fast, observable, and reversible code-quality fixes.

## What "Done" Looks Like (Target Behavior)

- Watches a repo, queues events, and classifies violations into SEV-1..SEV-6.
- Routes SEV-1/2 to direct tools (Black/isort), SEV-3/4 to AI (Ollama), SEV-5/6 to human review.
- Validates every patch (size limits, syntax/AST, import preservation, docstring/DOCGEN enforcement) and snapshots git state for rollback.
- Runs targeted tests, exports telemetry, and reports outcomes via dashboard/notifications.

## Current Status (MVP COMPLETE — TASKCARD 000-010)

- [x] Project setup, Docker/Docker Compose, GPU-ready images (`Dockerfile`, `Dockerfile.prepull`, `docker-compose.yml`).
- [x] Event queue + watcher with throttling (`src/event_queue.py`, `src/watcher.py`).
- [x] Git snapshot/rollback (`src/git_manager.py`), patch guard (`src/patch_guard.py`).
- [x] Severity classifier + smart router (`src/severity_classifier.py`, `src/smart_router.py`, `src/direct_fixes.py`).
- [x] LLM fixer (Ollama) and context extraction (`src/llm_fixer.py`, `src/context_extractor.py`, prompts in `src/prompts/`).
- [x] Fix applicator + test runner + telemetry (`src/fix_applicator.py`, `src/test_runner.py`, `src/telemetry.py`, `src/dashboard.py`).
- [x] End-to-end pipeline + CLI/MCP integration (`src/fix_pipeline.py`, `src/cli.py`, `mcp_server.py`).
- [x] Comprehensive unit/integration tests in `tests/` and validation scripts in `scripts/`.

Roadmap highlights (Phase 2+): AI confidence scoring, richer notifications, config validator, IDE/CI integration, analytics dashboard. Full backlog: `reports/` and `plans/auto_fix.md`.

## Repository Map

- Core pipeline: `src/fix_pipeline.py`, `src/watcher.py`, `src/event_queue.py`, `src/smart_router.py`
- Safety and control: `src/patch_guard.py`, `src/git_manager.py`, `src/sandbox.py`, `src/fix_applicator.py`, `src/test_runner.py`
- LLM and prompts: `src/llm_fixer.py`, `src/prompt_templates.py`, `src/prompts/`
- Observability: `src/telemetry.py`, `src/dashboard.py`, `src/notifications.py`, `src/prometheus_exporter.py`
- Utilities: `src/context_extractor.py`, `src/direct_fixes.py`, `src/severity_classifier.py`, `src/utils/`
- Interfaces: `src/cli.py`, `mcp_server.py`, `vscode-extension/`
- Documentation and plans: `plans/auto_fix.md` (living plan), `reports/` (TASKCARD reports, final summary), `global.yaml.example`
- Tests: `tests/` (unit/integration), `tests/llm/` (LLM-facing fixtures), helpers in `tests/helpers.py`
- Tooling/validation: `scripts/validate_docgen_markers.py`, `scripts/validate_docstrings.py`, `scripts/pre_commit_check.py`

## Quick Start

```bash
# 1) Dependencies
pip install -r requirements.txt

# 2) Global config (shared across projects)
mkdir -p ~/.autofix
cp global.yaml.example ~/.autofix/global.yaml

# 3) Run locally
python -m src.fix_pipeline --watch /path/to/project --dry-run   # observe only
# or
python -m src.fix_pipeline --watch /path/to/project             # apply fixes
```

### Docker / GPU

```bash
# Slim (lazy model pull, ~2GB)
docker build -t artifactguard:slim .

# Pre-pull specific models (~10-20GB)
docker build -t artifactguard:prepull \
  --build-arg PRELOAD_MODELS="qwen2.5-coder:7b" \
  -f Dockerfile.prepull .

# Pre-pull multiple models (~42GB)
docker build -t artifactguard:full \
  --build-arg PRELOAD_MODELS="qwen2.5-coder:7b qwen2.5-coder:14b deepseek-coder-v2:16b" \
  -f Dockerfile.prepull .

# Compose with GPU passthrough
export PROJECT_PATH=/path/to/project
docker-compose up -d
docker-compose logs -f
docker-compose down
```

NVIDIA GPU recommended for AI fixes (tested on CUDA-capable cards). Verify with `nvidia-smi` locally or inside a CUDA base image.

## Configuration (living, override via `.autofix.yaml`)

Global defaults live in `global.yaml.example`; copy to `~/.autofix/global.yaml` and adjust:

```yaml
logging:
  level: INFO        # text | json
safety:
  max_patch_size_percent: 30
  require_test_validation: true
  require_git_snapshot: true
severity_routing:
  SEV-1: direct_black
  SEV-2: direct_isort
  SEV-3: ollama_small
  SEV-4: ollama_medium
  SEV-5: human_review
  SEV-6: human_review
ollama:
  lazy_load: true
  preload_models: []
gpu:
  enabled: true
  device: cuda
```

Project-level overrides: add `.autofix.yaml` at repo root (for example, stricter patch limits, different models, verbose logging).

## Validation and Tests

```bash
# Self-documentation gates
python scripts/validate_docgen_markers.py src/
python scripts/validate_docstrings.py src/

# Full check suite
python scripts/pre_commit_check.py

# Run tests
pytest            # unit + integration
pytest tests/test_e2e_taskcard010.py  # end-to-end MVP flow
```

Artifacts:
- Reports: `reports/` (TASKCARD-000..010, FINAL-IMPLEMENTATION-SUMMARY.md)
- Plans: `plans/auto_fix.md` (versioned, living)
- Metrics/logs: emitted by `telemetry.py` (JSONL, Prometheus exporter)

## Architecture (snapshot)

```
src/
  __init__.py
  watcher.py                  # File watcher
  event_queue.py              # Throttling/debouncing
  fix_pipeline.py             # Orchestrator
  severity_classifier.py      # SEV-1..SEV-6 classification
  smart_router.py             # Routing to tools/AI/human
  direct_fixes.py             # Black/isort integrations
  llm_fixer.py                # Ollama-powered fixes
  context_extractor.py        # Context building for AI
  patch_guard.py              # Safety validation
  git_manager.py              # Snapshot/rollback
  fix_applicator.py           # Atomic apply
  test_runner.py              # pytest integration
  telemetry.py                # JSONL logging/metrics
  dashboard.py                # Dashboard surface
  prompts/                    # Prompt templates
  utils/                      # Helpers (diff, GPU detect, etc.)
```

## GPU Requirements

- NVIDIA CUDA-capable GPU (tested on RTX 4090).
- NVIDIA driver 525+ for CUDA 12.1.
- `nvidia-docker` for GPU passthrough in containers.

Verification:

```bash
nvidia-smi
docker run --gpus all nvidia/cuda:12.1.0-base-ubuntu22.04 nvidia-smi
```

## Troubleshooting

GPU not detected:

```bash
nvidia-smi
docker run --gpus all nvidia/cuda:12.1.0-base-ubuntu22.04 nvidia-smi
docker-compose config
```

Model download fails:

```bash
docker-compose exec auto-fix bash
ollama pull qwen2.5-coder:7b
curl http://localhost:11434/api/tags
```

High memory usage:

```yaml
gpu:
  memory_fraction: 0.3
```

## Development Rules (self-documenting)

1. All functions must have docstrings (>=10 characters).
2. All functions must have DOCGEN markers with Purpose, Usage, Context, Dependencies, Returns.
3. Validation gates before merge:

```bash
python scripts/validate_docgen_markers.py src/
python scripts/validate_docstrings.py src/
pytest --cov=src --cov-report=term-missing
mypy src/ --strict
flake8 src/ --max-line-length=120
```

## License

MIT License - see `LICENSE`.

## Contributing

- Uphold self-documentation rules (docstrings plus DOCGEN markers) and type hints for all functions.
- Add and maintain tests alongside features; keep coverage healthy.
- Run validation scripts and relevant pytest suites before PRs.
- Record meaningful updates in `plans/auto_fix.md` or `reports/` to keep this README a living source of truth.

## Support and Pointers

- Implementation plan: `plans/auto_fix.md`
- Implementation reports: `reports/`
- Tests: `tests/`
- Scripts/tooling: `scripts/`
- Issues/questions: open a PR/issue or add to `feedbacks/`
