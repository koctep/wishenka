# WISHENKA-346: Enforce Wishlist Access Rules in Notification Queries for Favorited Lists

## Goals

Ensure that all notification and reminder workflows respect the same wishlist access rules as the Favorites feature itself. Even if a stale or inconsistent favorite record exists (for example, after membership removal, share-link rotation, or an uncoordinated data change), users who no longer have valid access to a wishlist (as owner, member, or valid share-link recipient) must never see that wishlist in their notification settings or receive event reminders for it.

This provides defense-in-depth privacy protection so that notification delivery and preference management cannot drift from wishlist access control.

## User Stories

1. **As a Wishlist Owner**, I want users who were removed from my wishlist or whose share-link access was invalidated (e.g., via share-link regeneration or wishlist restoration) to immediately stop seeing my wishlist in their notification preferences and stop receiving reminders for it, even if a stale favorite entry remains.
2. **As a Giver (User)**, I want my notification preferences list and scheduled reminders to include only wishlists I legitimately have access to (as an owner, member, or valid share-link visitor), so I do not receive irrelevant or unauthorized notifications.
3. **As a Product Maintainer**, I want notification access checks for favorited wishlists to enforce the same membership-or-share-access invariant at read/delivery time, so future changes to wishlist sharing or favorites cleanup cannot silently leak notifications.

## Task Description

### Problem Statement

Currently, notification preference lookups, reminder scheduling, and reminder delivery context checks treat any favorited wishlist as accessible to the user without independently verifying that the user still holds valid access (wishlist ownership, active membership, or a valid share-link access grant). While eager cleanup currently removes invalid favorites on known revocation paths, relying solely on write-time cleanup leaves notification workflows vulnerable to drift if any future operation or direct data change leaves a stale favorite behind.

### Programming Language

Python

### Functional Requirements

1. **Notification Preferences Access Filtering**:
   - When listing wishlists for which a user can configure notification preferences, a favorited wishlist must only be included if the user is an owner, a member, or holds valid share-link access to that wishlist.
   - When looking up or updating notification preferences for a specific wishlist, access via a favorite must require valid membership or valid share-link access.
2. **Reminder Scheduling Access Filtering**:
   - When scheduling upcoming event reminders for a wishlist, users who only have a favorite entry must only be included as recipients if they also hold valid membership or valid share-link access.
3. **Reminder Delivery Context Verification**:
   - When preparing or validating context for a scheduled list reminder prior to delivery, a user's access via a favorite must only be honored if the user also holds valid membership or valid share-link access.
4. **Preservation of Existing Access Paths**:
   - Wishlist owners and active members must continue to have access to notification preferences and event reminders regardless of favorite status or share-link access.
   - Existing reservation-based reminder access rules must remain unchanged.
   - Deleted wishlists must remain excluded from notification preferences and reminders.

### Non-Functional Requirements

- **Security / Privacy (Defense in Depth)**: Read-time and delivery-time notification queries must independently enforce the Favorites access invariant rather than assuming write-time cleanup is always complete.
- **Consistency**: All notification subsystems (preferences, reminder scheduling, reminder delivery) must apply the same access definition for favorited wishlists.
- **Backward Compatibility**: Valid owners, members, and share-link visitors with favorited wishlists must experience no change in notification behavior.

### Scope & Constraints

- **In Scope**:
  - Enforcing membership or valid share-link access checks whenever favorited wishlists are queried for notification preferences, reminder scheduling, and reminder delivery context.
  - Automated tests verifying that stale/unbacked favorites (without ownership, membership, or valid share-link access) are excluded across all three notification flows, while legitimate favorites (backed by membership or valid share-link access) continue to work.
- **Out of Scope**:
  - Changes to how share-link access is granted or revoked in the wishlists domain.
  - Access control for viewing history (tracked separately in WISHENKA-303).
  - Performance optimizations in wishlist favorite addition or bulk revocation (tracked separately in WISHENKA-344).

### Main Business Entities

- **User**: A registered participant who can own wishlists, be a member of wishlists, favorite wishlists, configure notification preferences, and receive reminders.
- **Wishlist**: A gift list with an owner, lifecycle status (active, archived, deleted), and optional event date.
- **Wishlist Membership**: Explicit membership granting a user access to a wishlist.
- **Share-Link Access Grant**: A record that a user has accessed a wishlist via its currently valid public share link.
- **Favorite**: A user's bookmark of an accessible wishlist.
- **Notification Preferences**: Per-user and per-wishlist settings controlling which notification events are enabled.
- **Event Reminder**: A scheduled notification reminding eligible users about an upcoming wishlist event date.

## Definition of Done

1. Listing accessible wishlists for notification preferences excludes any favorited wishlist for which the user has neither ownership, membership, nor valid share-link access.
2. Fetching or updating per-wishlist notification preferences denies/excludes access when the user only has an unbacked favorite (no ownership, membership, or valid share-link access).
3. Scheduling wishlist event reminders does not enqueue reminders for users who only have an unbacked favorite.
4. Loading reminder context for delivery rejects/skips list reminders when the recipient only has an unbacked favorite.
5. Users who are wishlist owners, active members, or holders of valid share-link access with a favorite continue to see the wishlist in notification preferences and receive scheduled event reminders as before.
6. Automated tests cover both negative cases (unbacked/stale favorites excluded) and positive cases (legitimate favorites via membership or valid share-link access included) across preferences, scheduling, and reminder delivery.

## Q&A

- **Q**: Why is read-time filtering needed if invalid favorites are already cleaned up when access is revoked?
  - **A**: Follow-up from WISHENKA-302 (`ai-tasks/WISHENKA-302/60-tech-debt.md`): relying solely on eager write-time cleanup creates a risk of privacy drift if any future code path or direct data change leaves a stale favorite behind. Enforcing the access rule at read and delivery time provides defense in depth.
