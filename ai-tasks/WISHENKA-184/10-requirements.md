# WISHENKA-184: Unify Reminder Eligibility Rules and Wishlist Mutation Ownership

## Goals

- **Consistent notification access control:** Ensure that reminder claiming and pre-delivery refresh evaluate the exact same live eligibility rules (wishlist status, membership, reservation eligibility, and recipient exclusion) from a single source of truth so users never receive stale or unauthorized notifications if rules evolve.
- **Single domain boundary for wishlist mutations:** Ensure that updating wishlist details and changing a member's role are governed by the wishlist domain service rather than the web transport layer, so business invariants, persistence, and shared-event notifications remain consistent regardless of how an action is triggered.
- **Zero behavioral regression:** Preserve all existing user-facing behaviors, permissions, validation outcomes, and notification side effects while eliminating the underlying maintenance hazards.

## User Stories

- **As a Wishlist Participant (Owner, Member, or Reserver)**, I want reminder and change notifications to apply the same access and eligibility rules both when queued for delivery and right before sending, so I never receive notifications for wishlists or items I am no longer eligible to see.
- **As a Wishlist Owner or Manager**, I want wishlist updates (title, description, event details) to enforce all validation, archival guards, and shared-event notifications consistently through the wishlist domain, so collaborator notifications and wishlist state never fall out of sync.
- **As a Wishlist Owner**, I want member role changes to enforce ownership, archival, and membership rules within the wishlist domain, so role updates and membership-change notifications are always atomic and consistent.
- **As a Product Maintainer**, I want eligibility rules and wishlist mutations each defined in one authoritative place, so future permission or notification changes cannot silently drift between duplicate copies or bypass domain rules.

## Definition of Done

1. **Single source of truth for reminder eligibility:** Reminder claiming and pre-delivery refresh share one authoritative eligibility check covering wishlist status, membership, open-reservation eligibility, and recipient exclusion, with identical behavior to current rules.
2. **Domain-owned wishlist update:** Updating wishlist metadata (title, description, event title, event date) is executed as a domain operation rather than direct state mutation in the web route, preserving all existing authorization checks, archived-list protections, name validation, and shared-event notifications.
3. **Domain-owned member role change:** Changing a wishlist member's role is executed as a domain operation rather than direct state mutation in the web route, preserving owner-only authorization, archived-list protections, target-member validation, and membership-change notifications.
4. **Transport layer stays thin:** The web route handlers delegate these mutations and their associated shared-event recording to the domain service instead of mutating domain objects or orchestrating persistence and event recording directly.
5. **Behavior preserved and verified:** Existing automated tests for reminders, notifications, wishlist updates, and member role management continue to pass without regression.

## Task Description

- **Programming language:** Python.
- **Problem:** Two maintainability and correctness-drift hazards remain from `WISHENKA-60`:
  1. Reminder claiming and pre-delivery refresh independently duplicate the same live-eligibility check for wishlists, memberships, reservations, and recipient exclusion. Any future change to notification eligibility must be applied in two places and risks silent authorization drift.
  2. The web endpoints for updating a wishlist and changing a member's role mutate domain entities directly, invoke persistence, and trigger shared-event recording from the transport layer instead of delegating the domain operation to the wishlist service.
- **Current-state verification (HEAD):**
  - The duplicated live-eligibility logic in reminder claiming and pre-delivery refresh is still present.
  - Direct domain mutations and persistence/event orchestration for wishlist updates and member role changes are still present in the web routes (the event-recording helper itself is now exposed publicly on the service, but the domain mutations have not yet been moved into public service operations).
- **In Scope:**
  - Consolidating the shared live-eligibility check used when claiming and refreshing reminders.
  - Moving wishlist update and member role-change domain mutations (and their shared-event recording) from the web routes into public wishlist domain service operations.
- **Out of Scope:**
  - Changing notification eligibility rules, user-facing API contracts, HTTP status codes, response payloads, or permission models.
  - Addressing other `WISHENKA-60` follow-up items (such as outbox purge batching, `reminder_outbox` schema changes, or store interface refactoring tracked in separate issues).
- **Constraints:**
  - All existing functional, authorization, validation, and notification behaviors must remain unchanged.

## Q&A

- **Why is this technical debt worth addressing from a business perspective?**
  Duplicated eligibility checks create a security and privacy risk: if an access rule changes in one place and is missed in the other, users could receive notifications for wishlists or reservations they should no longer see. Similarly, keeping domain mutations in web handlers couples business rules to HTTP transport and risks inconsistent state or missing notifications if another entry point (such as a bot handler or background job) performs the same operation.
- **Has any part of `WISHENKA-184` already been resolved on HEAD?**
  Partially at the naming level: the web routes now call a public `record_shared_event` method on the wishlist service rather than a private `_record_shared_event` method. However, both core issues remain unresolved on HEAD: the reminder eligibility logic is still duplicated across claiming and refreshing, and the web routes still perform wishlist and member-role mutations directly.
