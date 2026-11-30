# Roadmap: WISHENKA-257

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-257/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-257/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_wishenka_257_repro.py` (3 failed: missing `notification_outbox(status, updated_at)` index, `COALESCE` blocking range seek, un-stamped `updated_at` on skip)
- [x] **STEP 4: Development**
  - [x] Added reversible Alembic migration `add_outbox_retention_indexes` (`idx_notification_outbox_status_updated` + `reminder_outbox.updated_at` backfill), removed `COALESCE` in `NoticeStore._purge_batch`, stamped `updated_at` on `status='skipped'` in `wishenka/wishlists/store.py`, and updated `tests/test_wishenka_183_repro.py` for direct `updated_at` retention.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-257/40-code-cleanup.md` — verified `make analyze` (`314` files) and targeted pytest (`16 passed`) with zero cleanup fixes needed
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-257/50-observability.md` — documented outbox/cleanup/suppression structured logs (`notice_outbox_purged`, `background_cleanup_completed`, `receipt_notices_suppressed`)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-257/60-tech-debt.md` — 0 blockers; 1 Medium + 3 Low NON-BLOCKER follow-ups documented
- [x] **STEP 8: Dev Docs**
  - `doc/dev/notifications.md`, `doc/dev/migrations.md` — documented `add_outbox_retention_indexes`, `idx_notification_outbox_status_updated`, direct `updated_at` purge, and `skipped` `updated_at` stamping
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-257/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-257/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-257/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-257/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-257/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
