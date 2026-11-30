# WISHENKA-357: Break the WishlistStore circular import that stops create_app

## Goals

Ensure the web application starts reliably and deterministically regardless of the order in which its internal components are loaded. Resolving this startup failure unblocks isolated automated verification of public wishlist and Mini App entry scenarios and prevents fragile, order-dependent application initialization in production and development environments.

## User Stories

- As an **operator**, I want the web application to initialize cleanly every time it is launched, so that the service starts reliably without depending on accidental module load ordering.
- As a **developer / QA engineer**, I want to run any test module in isolation (including Mini App and public API verification suites), so that test setup succeeds deterministically and exposes real behavioral results rather than startup errors.
- As an **end user** (wishlist owner or gifter), I want the wishlist service and its automated quality checks to run without startup failures, so that sharing and reservation features remain dependable.

## Definition of Done

- Starting the web application succeeds when initialization begins from the notification component as well as from the wishlist component.
- Isolated test setup for `tests/test_bot_entry_repro.py` no longer errors during application creation.
- Existing wishlist, notification, authentication, and web application test suites continue to pass without behavioral regressions.
- Implementation language is Python.

## Task Description

### Problem

Creating the web application fails during startup when component loading begins at the notification store. A circular dependency chain across notifications, wishlists, and authentication causes authentication dependencies to reference the wishlist store before the wishlist store has finished initializing. Certain existing test runs pass only because another module happens to load the wishlist service first, masking the underlying startup defect.

This pre-existing issue was observed on commit `f27bcac` and on the `WISHENKA-235` branch, and it prevents `tests/test_bot_entry_repro.py::test_anonymous_public_api_does_not_disclose_reservations` from reaching its test assertions because setup fails while creating the application.

### Programming Language

- **Python**

### Functional & Non-Functional Requirements

- **Deterministic Initialization**: Application creation must succeed regardless of whether notification, wishlist, or authentication components are loaded first.
- **Test Isolation**: Running individual verification suites in isolation must not fail due to component load-order dependencies.
- **Behavioral Preservation**: User-facing functionality, API responses, authentication checks, and notification/wishlist business rules must remain unchanged.

### Scope & Boundaries

- **In Scope**: Eliminating the circular initialization dependency involving the wishlist store, notifications, wishlists, and authentication so that web application creation succeeds in any load order.
- **Out of Scope**: Modifying anonymous public wishlist reservation disclosure behavior or updating the assertions in `tests/test_bot_entry_repro.py::test_anonymous_public_api_does_not_disclose_reservations` (tracked separately under `WISHENKA-356`).

### Main Domain Entities

- **Web Application**: The entry point that assembles routes, middleware, and background services.
- **Wishlist Management**: Domain services, repository operations, and persistence for wishlists and reservations.
- **Notifications**: Persistence and delivery coordination for user notices.
- **Authentication & Access Control**: Session/user resolution and request-level access dependencies.

### Constraints & Assumptions

- Existing public and internal contracts, data models, and security boundaries must be preserved.
- No new external runtime dependencies are introduced.

## Q&A

- **Why is this technical fix needed from a business/operational perspective?**
  An application that can fail to start depending on module load order is fragile in deployment, CLI/tooling entry points, and isolated test runs. Specifically, it blocks automated verification of Mini App public-link behavior (such as `WISHENKA-356` follow-up checks) from even executing.
- **Does this task change how anonymous users view public wishlists?**
  No. Anonymous public wishlist projection behavior is out of scope here and is tracked in `WISHENKA-356` (documented in `ai-tasks/WISHENKA-235/60-tech-debt.md`).
