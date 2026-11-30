# WISHENKA-353: Technical Debt Analysis

## Shortcuts Taken

None. `WishlistRepository.list_share_access_tokens_by_wishlist_ids` in `wishenka/wishlists/repository.py` and `RepoWishlistOps.get_history` in `wishenka/wishlists/repo_ops.py` follow the repository's existing batch-read pattern (`_chunked_unique_ids`, `_in_clause_params`, `wishlist_repo_batch_read` debug logging) and match the architecture in `ai-tasks/WISHENKA-353/20-architecture.md` without temporary workarounds or deviations.

## Code Quality Issues

- **Local SQL-capture test helpers:** `tests/test_wishenka_353_history_share_batch_repro.py` defines local `_capture_sql`, `_compact`, and `_batch_ids_from_params` helpers that mirror helpers in `tests/test_wishenka_325_history_batch_repro.py` and `tests/test_wishenka_340_personal_hydration_repro.py`. Keeping repro test helpers local is intentional for test isolation and is not a defect.
- **Explicit timeout markers:** Verified `tests/test_wishenka_353_history_share_batch_repro.py` declares `pytestmark = pytest.mark.timeout(30)` (no blocker).

## Missing Tests

- **Multi-chunk share-access batching (> 500 IDs):** `tests/test_wishenka_353_history_share_batch_repro.py` exercises a single-chunk batch (`_SHARE_COUNT = 5`) and empty/owner-only/member-only history (`0` queries). It does not explicitly exercise `> 500` non-member candidate IDs spanning multiple `_chunked_unique_ids` chunks in `list_share_access_tokens_by_wishlist_ids`. Risk is low because `_chunked_unique_ids` and `_in_clause_params` are shared helpers already used by `get_wishlist_headers_by_ids` and `list_user_memberships_by_wishlist_ids`.

## Performance Concerns

None. `RepoWishlistOps.get_history` now issues at most 4 bounded queries per call regardless of `limit` (`list_view_history`, `get_wishlist_headers_by_ids`, `list_user_memberships_by_wishlist_ids`, and `0` or `1` batched `list_share_access_tokens_by_wishlist_ids` call chunked at `_ID_BATCH_SIZE = 500`).

## Follow-up Tasks

No new technical-debt follow-up tasks are required for `WISHENKA-353`.

- `NON-BLOCKER — pre-existing` (`WISHENKA-372`): `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` and `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` are known pre-existing failures on baseline HEAD already tracked in `WISHENKA-372` (not introduced by or debt of `WISHENKA-353`).
