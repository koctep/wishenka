# Roadmap: WISHENKA-414

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-414/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_elcorteingles_support.py`
  - `tests/cassettes/marketplaces/elcorteingles_product.yaml`
  - `tests/cassettes/marketplaces/elcorteingles_antibot.yaml`
- [x] **STEP 4: Development**
  - [x] Implemented `ElCorteInglesRule` in `wishenka/items/marketplaces.py` (reusing `BaseMarketplaceRule` helpers `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params`, `_log_url_cleaned`, single-pass `_identify` -> `clean_url`/`product_identity`), registered in `_BUILTIN_RULES` and exported in `__all__`.
  - [x] Updated `tests/test_temu_support.py` (`_BUILTIN_RULES` list) and `tests/test_elcorteingles_support.py` (fallback `currency == DEFAULT_CURRENCY` per `service.py` `require_bound_offer=False`).
  - [x] Verified `make analyze` and 1005 marketplace tests passing.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-414/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-414/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-414/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-414/00-roadmap.md`
- `ai-tasks/WISHENKA-414/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-414/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-414/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-414/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-414/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
