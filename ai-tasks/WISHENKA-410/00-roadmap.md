# Roadmap: WISHENKA-410

## Task Metadata

- **Implementation language**: Python (existing `wishenka.items` subsystem; see `lsr-python`)

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-410/00-roadmap.md` (created from template)
  - `ai-tasks/WISHENKA-410/10-requirements.md` (goals, user stories, DoD, task description, Q&A)
  - Note: business goal derived from Jira description (autonomous run, no user Q&A); open questions recorded in Q&A for Step 2
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-410/20-architecture.md` (research verified against code, implementation plan with failing-repro design, architecture, Q&A)
  - Key findings: `service.py` uses generic `clean_url` (registry rules never invoked); `BaseMarketplaceRule.matches` matches subdomains; `DEFAULT_CURRENCY` is RUB; external rules file replaces built-in rules
  - Review fixes applied: th/psc kept independently, store-name override via rule marker attribute, complete Step 3 assertion list (11), desktop-selector limitation and `waf` residual risk recorded as Step 7 tech debt
- [x] **STEP 3: Failing Repro Test**
  - Test: `tests/test_amazon_es_support.py` (all 11 assertions of the architecture's repro design; offline, DNS stubbed, `pytest.mark.timeout(15)`)
  - Fixtures: `tests/cassettes/marketplaces/amazon_es_product.yaml`, `tests/cassettes/marketplaces/amazon_es_antibot.yaml` (synthetic, not recorded live; antibot cassette is the 503 variant so the existing `--verify` test stays green, the 200 OK `validateCaptcha` variant is inline in the test)
  - Run: `make test PYTEST_ARGS="tests/test_amazon_es_support.py"` (exit 1)
  - Observed: 30 failed, 12 passed. Failures are missing amazon.es support (store name `None`/`amazon.es`, no canonical URL, `Amazon.es:` title prefix kept, no captcha detection -> `http_error`/no fallback, price `None`, currency `RUB`, `og:site_name` wins). Guards green today: out-of-scope hosts, ambiguous price -> None, non-Amazon currency/og:site_name, canonical `/dp/ASIN` clean.
  - Neighbours green: `tests/test_marketplace_cassettes.py`, `tests/test_international_currency_parsing.py`, `tests/test_preview_supported_routes.py` (512 passed)
- [x] **STEP 4: Development**
  - [x] Iteration 1: `AmazonEsRule` (exact host match, allowlist `th`/`psc` canonicalization to `https://www.amazon.es/dp/<ASIN>`, `store_name_overrides_page`) plus always-on `_BUILTIN_RULES` consulted before snapshot rules in `marketplaces.py`
  - [x] Iteration 2: `service.py` uses `MarketplaceRegistry.clean_url`; Amazon anti-bot signatures (`validatecaptcha`, `api-services-support@amazon`, en/es captcha phrases) in `CHALLENGE_SIGNATURES`
  - [x] Iteration 3: `parser.py` store-name override in `derive_store_name`, Amazon.es fallback layer (title/price/image, empty fields only, ambiguous price -> None), `normalize_currency(default_currency=...)` with EUR for Amazon.es
  - [x] Result: `tests/test_amazon_es_support.py` 42 passed; full `make test` 3211 passed, 2 skipped; `make analyze` clean
- [x] **STEP 5: Code Cleanup**
  - [x] `make analyze` (ruff, format check, mypy) clean
  - [x] Cleanup edits: explanatory comments (lazy imports, `parts.port`, `_BUILTIN_RULES`), test constant/param dedup
  - [x] Targeted tests (537 passed) and full `make test`
  - `ai-tasks/WISHENKA-410/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - [x] Audit: rule match, URL clean, anti-bot detection, fallback-skipped, completion events already adequate
  - [x] Added DEBUG events `amazon_fallback_applied` and `amazon_price_ambiguous` in `parser.py` (no values logged)
  - [x] Caplog tests (section 12 of `tests/test_amazon_es_support.py`)
  - [x] `make analyze` clean, targeted tests (542 passed)
  - [x] Full `make test`: 3216 passed, 2 skipped
  - [x] Review PASS (orchestrator)
  - `ai-tasks/WISHENKA-410/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - [x] Analysis of diff, tests and cassettes against requirements, architecture, cleanup and observability notes
  - [x] `ai-tasks/WISHENKA-410/60-tech-debt.md` (12 items TD-1..TD-12, no BLOCKER; Jira fields left empty for the orchestrator)
  - [x] Review PASS (orchestrator)
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md` (Amazon.es: key capabilities, section 2 rule and built-in rules, section 5 fallback layer, section 6 signatures, section 11 cassettes, log events, troubleshooting 5b)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-410/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-410/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-410/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-410/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-410/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
