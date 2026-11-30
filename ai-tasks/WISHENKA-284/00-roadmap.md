# Roadmap: WISHENKA-284

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] Created `ai-tasks/WISHENKA-284/00-roadmap.md`
  - [x] Documented business requirements, scope, acceptance criteria, and Q&A in `ai-tasks/WISHENKA-284/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - [x] Researched HTTPX `AsyncBaseTransport` and `httpcore.AsyncConnectionPool(network_backend=...)` public APIs and documented architecture, failing-repro plan, and compatibility matrix in `ai-tasks/WISHENKA-284/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [x] Added red test `tests/test_ssrf_supported_integration.py`
- [x] **STEP 4: Development**
  - [x] Refactored `SSRFSafeTransport` in `wishenka/items/ssrf.py` to subclass `httpx.AsyncBaseTransport` and compose `httpcore.AsyncConnectionPool(network_backend=SSRFSafeNetworkBackend(...))` via public APIs, with `_map_httpcore_exceptions`, `_AsyncResponseStream`, `inner_backend` injection, `network_backend` property, fail-closed `proxy`/`uds` rejection, and `aclose()`
  - [x] Added explicit `httpcore>=1.0.0,<2.0.0` constraint in `pyproject.toml` and automated compatibility-matrix test in `tests/test_ssrf_supported_integration.py`
  - [x] Updated coupled tests in `tests/test_ssrf_dns_rebinding.py`, `tests/test_ssrf_configurable_settings.py`, and `tests/test_preview_resource_reuse.py` to use public `httpcore.AsyncConnectionPool` / `httpcore.AnyIOBackend` / `transport.network_backend` interfaces
- [x] **STEP 5: Code Cleanup**
  - [x] Ran `make analyze` (Ruff lint, Ruff format check, Mypy across 323 files) and verified targeted pytest suite (164 passed) and timeout markers
  - [x] Created `ai-tasks/WISHENKA-284/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - [x] Added structured `WARNING`/`DEBUG` logging for `SSRFSafeTransport` fail-closed `proxy`/`uds` rejection (`ssrf_transport_rejected`), `_map_httpcore_exceptions` (`ssrf_httpcore_exception_mapped`), and `aclose()` (`ssrf_transport_closed`) in `wishenka/items/ssrf.py`
  - [x] Added `caplog` observability tests in `tests/test_ssrf_supported_integration.py` and verified `make analyze` and targeted pytest (`166 passed`)
  - [x] Created `ai-tasks/WISHENKA-284/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - [x] Analyzed WISHENKA-284 diff and created `ai-tasks/WISHENKA-284/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - [x] Updated `doc/dev/items.md` with supported `SSRFSafeTransport` (`httpx.AsyncBaseTransport` + `httpcore.AsyncConnectionPool(network_backend=...)`) integration, `httpx`/`httpcore` dependency matrix (`httpx>=0.28.0,<0.29`, `httpcore>=1.0.0,<2.0.0`), pre-deployment verification guidance, and new observability events (`ssrf_transport_rejected`, `ssrf_httpcore_exception_mapped`, `ssrf_transport_closed`)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-284/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-284/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-284/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-284/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-284/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
