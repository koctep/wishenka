# WISHENKA-351: Lock Missing-User View History Skip Behavior

## Goals

Ensure that when an authenticated visitor who does not yet have a stored user profile views a shared wishlist, the system's graceful skip behavior for view history is reliably verified by automated checks:

- Operators have guaranteed observability that the view-history skip occurred (via a recorded warning event).
- Data integrity is preserved because no viewing history entry is created for an unregistered visitor.
- Visitors can open shared wishlist pages without interruption or error even when their user profile is absent from storage.

## User Stories

- **As an authenticated visitor without a stored user profile**, I want to open a shared wishlist link and view the wishlist normally (HTTP 200) without encountering errors caused by missing viewing-history data.
- **As a system operator**, I want a structured log event to be emitted whenever viewing history recording is skipped for a missing user profile, so that I can monitor and diagnose unexpected missing-profile visits.
- **As a product maintainer**, I want automated verification confirming that missing-user view history skips emit the expected log event, leave viewing history empty for that visitor, and keep the shared wishlist page available, so that future changes cannot silently break this contract.

## Definition of Done

1. Automated verification confirms that attempting to record a wishlist view for an authenticated visitor without a stored user profile emits the missing-user skip log event.
2. Automated verification confirms that no viewing history entry is stored for that visitor when the skip occurs.
3. Automated verification confirms that an authenticated visitor without a stored user profile receives a successful response (HTTP 200) when opening a shared wishlist page.
4. No regressions are introduced to existing wishlist viewing, history, or sharing behavior.

## Task Description

### Problem

During WISHENKA-323, the view-history recording flow was updated to skip persisting a viewing history entry and emit a warning log event when an authenticated visitor has no stored user profile, while keeping shared wishlist pages accessible. However, existing automated checks only verify that an error is raised at the domain operation boundary and do not verify the full contract:

- That the missing-user skip event is actually logged.
- That no viewing history entry is persisted for that visitor.
- That the shared wishlist page still responds with HTTP 200 for such a visitor.

### Programming Language

- **Python**

### Functional Requirements

1. **Observable Skip Event**: When view-history recording is skipped because the visitor has no stored user profile, a warning-level log event (`view_history_user_missing`) must be verifiable.
2. **No Persisted History Entry**: When the skip occurs, zero viewing history entries must exist for that visitor.
3. **Uninterrupted Shared Page Access**: When an authenticated visitor without a stored user profile opens a shared wishlist page, the page must still return HTTP 200 and remain viewable.

### Non-Functional Requirements

- Verification must be deterministic, isolated, and fast, without relying on external network services.

### Scope and Constraints

- **In Scope**: Adding and/or strengthening automated verification for the missing-user view-history skip contract (log event, absent history entry, HTTP 200 on shared wishlist page).
- **Out of Scope**: Changing production behavior for user creation, viewing history storage, or share-page access control, unless a gap is discovered that prevents the stated requirements from holding.

### Main Business Entities

- **Visitor (Authenticated User)**: A user identified in the request context who may or may not have a stored user profile.
- **Wishlist**: A shared list of wishes accessible via a share link.
- **View History Entry**: A record indicating that a stored user viewed a specific wishlist.

## Q&A

- **Q: Why is this task needed if the skip logic already exists?**
  **A:** Current automated checks only assert the exception type at the domain boundary. Without verifying the logged event, the absence of a persisted history entry, and the HTTP 200 response on the shared wishlist page, regressions in logging, persistence, or error suppression on the share route could go unnoticed. (Source: `ai-tasks/WISHENKA-323/60-tech-debt.md`, Follow-up 2.)
- **Q: Does this task require changing production behavior?**
  **A:** No behavioral change is requested; the goal is to lock the existing skip contract with automated checks.
