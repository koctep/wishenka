# WISHENKA-260: Verify Re-authorization of Overbooking Notifications

## Goals

Ensure that notifications about a wish item becoming overbooked (`item_quantity_overbooked`) are strictly re-verified right before delivery so that givers never receive stale, irrelevant, or privacy-violating messages when circumstances change between queuing and sending. Additionally, ensure that when a notification is blocked at send time due to failed authorization, the system records the `unauthorized` skip reason reliably in operational logs for auditability and diagnostics.

## User Stories

- **As a Giver**, I want the system not to send me an overbooking notification if I have already cancelled my promise, so that I am not confused by alerts about wishes I am no longer fulfilling.
- **As a Giver**, I want the system not to send me an overbooking notification if the wishlist owner raised the required quantity back up before the message was sent, so that I am not misled into thinking my gift is no longer needed.
- **As a Recipient**, I want the system not to send me an overbooking notification if I was designated as the recipient of the wish item before delivery, so that the surprise invariant is preserved and I do not learn about givers' reservations.
- **As a Wishlist Owner**, I want pending overbooking notifications to be suppressed if I delete my wishlist before delivery, so that givers are not notified about a list that no longer exists.
- **As a System Operator**, I want blocked overbooking notifications to be recorded with the `unauthorized` skip reason in operational logs (without exposing private wishlist, item, or user details), so that I can monitor and verify notification suppression behaviour.

## Definition of Done

1. Automated verification confirms that a queued overbooking notification is suppressed before delivery when the giver cancels their promise, and the skip is logged with reason `unauthorized`.
2. Automated verification confirms that a queued overbooking notification is suppressed before delivery when the wish item's required quantity is increased so the item is no longer overbooked, and the skip is logged with reason `unauthorized`.
3. Automated verification confirms that a queued overbooking notification is suppressed before delivery when the giver becomes the designated recipient of the wish item, and the skip is logged with reason `unauthorized`.
4. Automated verification confirms that a queued overbooking notification is suppressed before delivery when the parent wishlist is deleted, and the skip is logged with reason `unauthorized`.
5. Operational logs for the `unauthorized` skip reason are verified to contain no private user, item, or wishlist details.
6. All new and existing automated tests pass without regressions.

## Task Description

### Context & Problem

When a wishlist owner reduces the required quantity of a wish item below the total already received plus active/purchased promises, the item enters an overbooked state and overbooking notifications are queued for affected givers. Because notification delivery is asynchronous, the state of the wish item, the giver's promise, the recipient assignment, or the wishlist itself can change before the message is actually dispatched.

Follow-up technical debt from `WISHENKA-218` identified two verification gaps:
- Send-time re-authorization of `item_quantity_overbooked` notifications has no automated tests covering scenarios where the overbooked state or giver eligibility is cleared before delivery.
- The `unauthorized` skip reason for suppressed service notices is not yet covered by automated tests.

### Programming Language

- **Python**

### Functional Requirements

- **FR-1 (Cancelled Promise)**: If a giver's promise is cancelled after an overbooking notification is queued and before it is sent, the notification must not be delivered and must be marked skipped as `unauthorized`.
- **FR-2 (Quantity Restored)**: If the wish item's required quantity is raised back to or above the sum of received and active/purchased promised units before delivery, the queued overbooking notification must not be delivered and must be marked skipped as `unauthorized`.
- **FR-3 (Giver Becomes Recipient)**: If the giver is assigned as the wish item's recipient before delivery (e.g., in a collaborative wishlist), the queued overbooking notification must not be delivered and must be marked skipped as `unauthorized`.
- **FR-4 (Wishlist Deleted)**: If the wishlist containing the item is deleted before delivery, the queued overbooking notification must not be delivered and must be marked skipped as `unauthorized`.
- **FR-5 (Skip Observability)**: Every notification suppressed by send-time authorization must emit a structured skip log entry with reason `unauthorized` and must not leak private wishlist titles, item titles, or user identifiers.

### Non-Functional Requirements

- **Privacy & Surprise Invariant**: Suppressed notifications must never leak information about other givers' promises or private wishlist contents in either messages or logs.
- **Reliability**: Automated tests must be deterministic and execute within bounded timeouts.

### Scope

- **In Scope**:
  - Automated verification of send-time re-authorization for `item_quantity_overbooked` across the four state-change scenarios (promise cancelled, quantity raised, giver becomes recipient, wishlist deleted).
  - Automated verification of the `unauthorized` skip reason in operational logs and absence of private data leaks.
  - Any minimal fix if one of the four scenarios reveals a defect in send-time re-authorization.
- **Out of Scope**:
  - End-to-end localized text rendering checks and multi-giver privacy tests for `item_quantity_overbooked` (tracked separately in `WISHENKA-261`).
  - Refactoring or deduplicating overbooking and authorization logic (tracked separately in `WISHENKA-262`).
  - Product copy review or renaming legacy event/translation keys (tracked separately in `WISHENKA-263`).

### Main Business Entities

- **Wishlist**: A collection of wishes owned by a user (or collaborative group) with a lifecycle status (active, archived, deleted).
- **Wish Item**: A desired gift within a wishlist with a required quantity, received quantity, and optional designated recipient.
- **Promise (Reservation)**: A giver's commitment to fulfill a quantity of a wish item (active, purchased, or cancelled).
- **Overbooking Notification**: An asynchronous service notice informing an affected giver that a wish item's required quantity dropped below existing commitments.
- **Service Notice Skip Event**: An operational log record emitted when a queued notification is suppressed before delivery, carrying a standardized skip reason (`unauthorized` or `ineligible`).

## Q&A

- **Q: Why is testing the `unauthorized` skip reason important from a business perspective?**
  - **A**: Without verifying the `unauthorized` skip reason, operators cannot distinguish between a user opting out/lacking a delivery channel (`ineligible`) and a security/privacy or state-validity block (`unauthorized`), and regressions in send-time authorization could silently leak sensitive gift information.
- **Q: Is any product copy or refactoring included in this task?**
  - **A**: No. Copy changes and code refactoring are tracked in separate follow-up tasks (`WISHENKA-261`, `WISHENKA-262`, `WISHENKA-263`).
