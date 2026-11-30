# WISHENKA-344: Optimize Favorites Addition Lookup and Bulk Share-Access Revocation

## Goals

Ensure that adding a wishlist to Favorites and revoking historical share-link access scale efficiently as wishlists grow in item count and visitor count, without altering existing access-control or functional behavior.

Specifically:
1. **Responsive Favorites addition**: Adding a wishlist to Favorites should only inspect the wishlist's metadata (existence, lifecycle status, ownership, share token) and the user's membership/share-access eligibility, without loading all items and reservations in the wishlist.
2. **Efficient share-access revocation**: Revoking share-link access grants during wishlist persistence (for example, when rotating a public share link or restoring a deleted wishlist) should remove revoked grants in bulk rather than issuing one operation per historical visitor.

## User Stories

- **As a Giver (authenticated user)**, I want adding a wishlist to my Favorites to remain fast even when the wishlist contains many items and reservations, so that saving a list feels instantaneous.
- **As a Wishlist Owner**, I want rotating a public share link or restoring a wishlist to complete quickly even if many visitors previously opened the link, so that access revocation does not degrade system responsiveness.
- **As a System Maintainer**, I want both persistence paths in the wishlist domain to uphold the exact same access-control and revocation guarantees without unnecessary data loading or per-row deletion overhead.

## Definition of Done

1. Adding a wishlist to Favorites:
   - Continues to enforce all existing eligibility rules (rejects missing or deleted wishlists, rejects self-favoriting by the owner, and requires active membership or valid share-link access).
   - Evaluates eligibility using lightweight wishlist metadata and membership/share-access checks without loading the wishlist's items or reservations.
2. Revoking share-link access during wishlist persistence:
   - Removes all revoked share-access grants in a batched/bulk operation rather than one operation per revoked user-wishlist pair.
   - Preserves exact revocation semantics (only grants that were removed from the active set are deleted; active grants remain intact).
3. All existing Favorites and share-access functional and access-control tests continue to pass without regression, and new/updated automated tests verify the optimized behavior.

## Task Description

### Problem Statement

This task addresses two performance and code-quality follow-ups identified during the implementation of Favorites access control (WISHENKA-302):

1. **Over-fetching when adding a favorite**: The repository-backed Favorites addition flow currently loads the full wishlist aggregate (including all items, reservations, and all members) just to check wishlist status, ownership, share token, and user membership.
2. **Per-grant deletion loop on share-access revocation**: When persisting wishlist changes after share-access grants are revoked, the store-backed persistence layer currently deletes revoked share-access records one by one per user-wishlist pair instead of batching the deletions.

### Programming Language

- **Python**

### Scope

- **In Scope**:
  - Replacing full wishlist loading during Favorites addition with lightweight metadata and membership verification.
  - Batching share-access grant deletions when persisting revoked grants in the wishlist store.
  - Automated verification covering both optimizations and preserving all existing access-control rules.
- **Out of Scope**:
  - Changing Favorites access-control rules, notification filtering, or viewing-history access control (tracked separately).
  - Changing HTML share routes or account deletion cleanup tests (tracked separately).
  - Introducing new user-facing features or altering public API contracts.

### Constraints and Assumptions

- All existing business rules for Favorites (non-deleted status, non-owner restriction, member or valid share-link access) must remain strictly unchanged.
- Existing observability events and error semantics (e.g., not-found vs. self-favorite errors) must remain consistent.

## Q&A

- **Q: Why is this technical optimization needed from a business perspective?**
  - **A:** Wishlists with large numbers of items/reservations or many historical share-link visitors can experience avoidable latency and database load during routine user actions (favoriting a list or rotating a share link). Fixing both bottlenecks keeps the user experience responsive and prevents linear degradation as usage grows.
- **Q: Does this change any user-visible access rules or error responses?**
  - **A:** No. Access eligibility, error types, and revocation behavior remain identical to WISHENKA-302.
