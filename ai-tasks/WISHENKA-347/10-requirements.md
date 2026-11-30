# WISHENKA-347: Add direct WishlistService unit tests for viewing history

## Goals

Ensure that viewing history access control, recording, listing, and revocation rules are verified directly at the domain service boundary (`WishlistService`) rather than relying solely on HTTP route tests. Direct service-level coverage protects against regressions if web adapters change or if other application entry points invoke the domain service directly, while keeping privacy and access-control guarantees intact.

## User Stories

- **As a maintainer**, I want direct unit tests for `WishlistService.record_view` so that view recording is verified to succeed for authorized users (owners, members, and active share-link viewers) and fail closed for unauthorized users and deleted wishlists without needing the HTTP layer.
- **As a maintainer**, I want direct unit tests for `WishlistService.get_history` so that viewing history listing is verified to return only non-deleted wishlists the user is still authorized to access, in order and within the requested limit.
- **As a maintainer**, I want direct unit tests for `WishlistService.remove_member` viewing-history revocation so that removing a collaborator is verified to revoke their viewing history when they have no active share-link access, while preserving it if they hold active share-link access.

## Definition of Done

1. Direct unit tests for `WishlistService.record_view` are added in `tests/test_history_access_control.py` covering:
   - Recording a view for an authorized user (owner, collaborator member, and authenticated user with active share-link access).
   - Denying view recording (failing closed) for an unauthorized user without membership or share-link access, and for a deleted wishlist.
   - Failing closed when the service is invoked without a backing store (repository-required guard).
2. Direct unit tests for `WishlistService.get_history` are added in `tests/test_history_access_control.py` covering:
   - Returning recorded wishlists for authorized users (owner, member, active share-link viewer).
   - Excluding wishlists that are deleted or for which the user lacks authorization (including pre-existing unauthorized history entries).
   - Respecting the requested `limit` parameter.
3. Direct unit tests for `WishlistService.remove_member` are added in `tests/test_history_access_control.py` covering:
   - Revoking viewing history for a removed member who has no active share-link access (and denying subsequent `record_view` calls).
   - Preserving viewing history for a removed member who retains active share-link access.
4. All new and existing tests in `tests/test_history_access_control.py` pass without modifying or removing existing HTTP route and ownership-transfer tests.

## Task Description

- **Programming language**: Python.
- **Problem**: `tests/test_history_access_control.py` currently exercises viewing history access control primarily through HTTP routes and `transfer_ownership`, leaving direct `WishlistService.record_view`, `WishlistService.get_history`, and `WishlistService.remove_member` history revocation with limited direct unit coverage.
- **Scope**: Add direct `WishlistService` unit tests alongside the existing route tests in `tests/test_history_access_control.py`.
- **Constraints**:
  - Do not alter existing production behavior or weaken any access-control invariants.
  - Keep all existing route, migration, observability, and `transfer_ownership` tests in `tests/test_history_access_control.py` intact.
  - Follow project testing conventions (including timeout markers and bounded async waits).

## Q&A

- **Q**: What is the source of this task?
  - **A**: Follow-up item #2 in `ai-tasks/WISHENKA-303/60-tech-debt.md` (parent issue: `WISHENKA-303`).
- **Q**: Are production code changes expected?
  - **A**: No behavioral changes are planned; this task adds direct unit test coverage for existing `WishlistService` viewing history behavior.
