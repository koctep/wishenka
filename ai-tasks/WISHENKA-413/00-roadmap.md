# Roadmap: WISHENKA-413

## Task Metadata

- **Implementation language**: Python (existing `wishenka.items` subsystem)

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-413/00-roadmap.md`
  - `ai-tasks/WISHENKA-413/10-requirements.md`
  - Scope revised to permit an unspecified currency and manual entry; independent review PASS.
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-413/20-architecture.md`
  - [x] Research: current-state assumptions verified (no Miravia in `KNOWN_STORES`/registry; generic clean keeps `spm`/`scm`/`pvid`; out-of-scope host literals measured)
  - [x] Decisions D-1..D-9 (denylist, user path/host/scheme kept, unverified `-i<id>-s<sku>.html` shape with safe degradation, no new anti-bot signatures) and accepted risks 1-11 for Step 7
  - [x] Step 3 failing-repro design (`tests/test_miravia_support.py`, 29 numbered assertions, cassette plan 16 -> 18)
  - [x] Review corrections: scoped ambiguous price handling and SKU-aware path identity;
    documented remaining uncertainty about variant selection in query parameters
  - [x] Acceptance gate (review)
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_miravia_support.py` — offline failing repro and safety guards
  - `tests/cassettes/marketplaces/miravia_product.yaml`, `miravia_antibot.yaml` — synthetic fixtures
  - `tests/test_miravia_currency_repro.py` — persistence, API, web and bot currency regressions
  - Targeted run: 129 failed, 52 passed; missing Miravia behavior and guards; independent review PASS.
  - Additional isolated run: 19 failed, 27 passed (`-k test_arch_`).
  - Architecture assertions measured: 1 red; 2 partly green; 3 green; 4–5 red early; 6 partly red (host case), 7 green, 8 partly red (identity); 9–10 partly red; 11 red early; 12 red; 13–16 partly red; 17 red, 18 partly red (ambiguous values), 19 partly red (store name); 20–22 partly red; 23 green (loopback); 24 partly red; 25 red; 26 red; 27 partly green; 28 green; 29 partly red (manual price without currency green); 30 green (three stores, six formats); 31–32 partly red; 33 green at 200/16 and red at 201/17 (extractor and service); 34 partly red. Early failures hide subsequent assertions.
- [x] **STEP 4: Development**
  - [x] Added scoped Miravia URL recognition, identity and conservative offer parsing.
  - [x] Added nullable currency propagation and guarded SQLite migration.
  - [x] Added explicit empty currency handling for preview, web, API and bot.
  - [x] Validation: full suite 4067 passed, 2 skipped; focused final Miravia suite 228 passed;
    migration safety checks 5 passed; `make analyze` passed.
  - [x] Independent review.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-413/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-413/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-413/60-tech-debt.md`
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

- `ai-tasks/WISHENKA-413/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-413/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-413/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-413/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-413/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
