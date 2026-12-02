# WISHENKA-483: Technical Debt Analysis

Scope: `git diff` across [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) (`_DECATHLON_NEW_ID_RE`, `_DECATHLON_NEW_VARIANT_RE`, `DecathlonRule._extract_pid`, `DecathlonRule._identify`) and [tests/test_decathlon_support.py](file:///home/src/tests/test_decathlon_support.py) (`NEW_VARIANT_PATH`, `NEW_VARIANT_URL`, and 4 new test functions / 10 test cases), evaluated against [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-483/10-requirements.md), [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-483/20-architecture.md), [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-483/40-code-cleanup.md), [50-observability.md](file:///home/src/ai-tasks/WISHENKA-483/50-observability.md), and prior Decathlon debt in [WISHENKA-417/60-tech-debt.md](file:///home/src/ai-tasks/WISHENKA-417/60-tech-debt.md).

## Blocker Review

No Step 7 **Blocker** found:
- **DoD 1 (Recognition & backward compatibility)**: Met. `DecathlonRule._extract_pid` and `_identify` recognize `/es/p/<slug>/<id>/c<variant>` (including `/es/p/botas-calidas-de-senderismo-impermeables-hombre-mh500-negro/335920/c3`), `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>`, and `/p/<slug>/<id>`, while preserving legacy `/es/p/<slug>/_/R-p-<id>` and `/p/<slug>/_/R-p-<id>`.
- **DoD 2 (ID/variant preservation & redirect protection)**: Met. `product_identity` encodes `dec:{id}:c{variant}` (or `dec:{id}` when variantless), so `ItemPreviewService` redirect checks (`product_identity(response_url) != source_id`) reject substitutions of product ID, variant (`c3` -> `c4`), or variantless URLs (`redirected_off_product`).
- **DoD 3–4 (Extraction, fallback, network/SSRF safety)**: Met. `_parse_safe_path_url` and `exact_domain_match=True` / `allowed_hosts=_DECATHLON_HOSTS` remain unchanged; offline `fetch_preview` test verifies metadata extraction and `store_name="Decathlon"`.
- **Test Timeouts (`do-testing`)**: Met. [tests/test_decathlon_support.py](file:///home/src/tests/test_decathlon_support.py) declares module-level `pytestmark = pytest.mark.timeout(15)`.
- **Code Quality & Checks**: [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-483/40-code-cleanup.md) reports `make analyze` clean (`ruff check`, `ruff format --check`, `mypy` across 350 files) and `tests/test_decathlon_support.py` (`74 passed`).
- **Step 8 (Docs)**: Documentation updates in `doc/dev/` are planned for Step 8 (`td-70-dev-docs`), not a Step 7 blocker.

## Shortcuts Taken

### TD-1 Numeric-only assumptions for new-format product ID and `c<variant>` path segment (Severity: Low) — NON-BLOCKER (covered by existing `WISHENKA-477`)
- **Location**: [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L947-L948) (`_DECATHLON_NEW_ID_RE = re.compile(r"(?P<id>\d{4,16})")`, `_DECATHLON_NEW_VARIANT_RE = re.compile(r"[cC](?P<variant>\d{1,8})")`).
- **Context**: Based on the `/es/p/<slug>/335920/c3` format without live `decathlon.es` responses (anti-bot/WAF constraints).
- **Impact**: If live `decathlon.es` new-format URLs use alphanumeric IDs, IDs outside 4–16 digits, or non-`c<digits>` variant segments (e.g. `c3a`, `m1`), `_extract_pid` returns `None` and degrades safely to `not_a_product_link`.
- **Remediation**: Already within the scope of existing [WISHENKA-477](https://pypost.atlassian.net/browse/WISHENKA-477) (live `decathlon.es` URL/variant schema verification); no new Jira ticket needed.

## Code Quality Issues

- **Case preservation in `clean_url` path** (Severity: Low — NON-BLOCKER): `DecathlonRule._identify` matches `es`/`p` case-insensitively and `_extract_pid` normalizes `[cC]` to lowercase `c` in `product_identity`, while `normalized_path = "/" + "/".join(segments)` keeps the input casing in `clean_url`. This matches existing `DecathlonRule` legacy behavior and causes no functional issue.
- **Pre-existing shared marketplace debt** (`NON-BLOCKER — existing`): `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` (live challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (degraded DTO `DEFAULT_CURRENCY`), and `WISHENKA-462` (input-validation alignment).

## Missing Tests

- **Boundary cases for new-format path parsing in [tests/test_decathlon_support.py](file:///home/src/tests/test_decathlon_support.py)** (Severity: Low — NON-BLOCKER, NEW):
  - `tests/test_decathlon_support.py` covers the target `/es/p/.../335920/c3` path, `/p/.../335920/c3`, variantless `/es/p/.../335920` and `/p/.../335920`, `fetch_preview` extraction, and redirect substitution.
  - Explicit negative/boundary cases for the new format — uppercase `/C3` (`product_identity` normalization), out-of-range IDs (`<4` or `>16` digits) or non-numeric ID/variant segments, trailing slash on new-format URLs, and extra path segments (`/es/p/<slug>/335920/c3/extra`) — are not explicitly asserted in `tests/test_decathlon_support.py`.

## Performance Concerns

- None. `_DECATHLON_NEW_ID_RE` and `_DECATHLON_NEW_VARIANT_RE` are simple anchored `fullmatch` regexes with bounded quantifiers (`\d{4,16}`, `\d{1,8}`), and `_parse_safe_path_url` bounds total URL length.

## Follow-up Tasks

- [ ] **Step 8 (in-task)**: Update `doc/dev/` (e.g. `doc/dev/items.md`) if needed to document the new Decathlon `/es/p/<slug>/<id>/c<variant>` URL format.
- `NON-BLOCKER — existing`: [WISHENKA-477](https://pypost.atlassian.net/browse/WISHENKA-477) (live `decathlon.es` HTTP/HTML/URL/variant verification — covers `_DECATHLON_NEW_ID_RE` / `_DECATHLON_NEW_VARIANT_RE` assumptions), `WISHENKA-444`, `WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`, `WISHENKA-457`, `WISHENKA-458`, `WISHENKA-459`, `WISHENKA-462`.
- `NON-BLOCKER — minor` (optional): Add boundary unit cases in `tests/test_decathlon_support.py` for uppercase `/C3`, invalid new-format ID/variant segments, trailing slash, and extra path segments.
