# WISHENKA-353: Batch share-access checks when opening viewing history

## Goals

A person opens their personal history of recently viewed wishlists. WISHENKA-325
already combined the loading of wishlist details and the person's memberships into
grouped reads. However, for any wishlist on the history list where the person is
neither the owner nor a member, the system still checks share-link access one
wishlist at a time.

This task removes that remaining per-wishlist lookup by checking active
share-link access for all such wishlists on the history page together. The
business goal is a consistently fast, responsive viewing history even when a
person's recent visits consist mostly or entirely of shared-link wishlists,
without changing who appears in the history or what the person sees.

Implementation language: Python.

## User Stories

- As a person opening my viewing history, I see the exact same wishlists in the
  same order as before, including wishlists I only visited via a share link, so
  the faster check does not alter my history.
- As a person whose share-link access to a wishlist was revoked or whose share
  link was rotated, that wishlist no longer appears in my viewing history,
  preserving privacy and access boundaries.
- As a person who owns or is a member of a wishlist on my recent history, my
  access continues to be recognized without needing a share-link grant.
- As a person with an empty viewing history, opening history succeeds without
  extra share-access checks.
- As a person with many shared-link visits in my capped recent history, opening
  history stays responsive because share-link access is verified together rather
  than once per wishlist.

## Definition of Done

- Opening a person's viewing history verifies active share-link access for the
  visited wishlists together rather than issuing a separate share-access check
  for each non-owner, non-member wishlist.
- Who appears in the viewing history is unchanged:
  - Owners and members of a wishlist continue to see it in history (when
    permitted by history rules).
  - Non-owners and non-members with an active, matching share-link grant
    continue to see the wishlist in history.
  - Non-owners and non-members whose share-link grant is missing, revoked, or
    outdated (e.g., after link rotation) do not see that wishlist in history.
- The order of entries, the page size cap, the stored visit records, and all
  displayed wishlist fields remain unchanged.
- An empty viewing history skips unnecessary share-access checks.
- No new user-facing screens, controls, or copy are introduced.

## Task Description

WISHENKA-325 reduced per-row reads when opening viewing history by loading
wishlist headers and the viewer's memberships in batches, and recorded a
low-priority follow-up (WISHENKA-353) for the remaining per-row share-access
check on non-owner, non-member entries.

### Scope and Boundaries

- **In scope:** Checking active share-link access in bulk for the wishlists
  present on a single viewing-history open.
- **Out of scope:** Changing viewing-history retention, caps, ordering,
  displayed fields, recording visits, clearing history, or access-control rules
  for owners, members, or share-link holders; changing other screens or
  operations.

### Business Entities

- **Person:** An authenticated user opening their own viewing history.
- **Wishlist:** A personal or collaborative wishlist that the person previously
  visited.
- **Viewing Visit:** A recorded visit by the person to a wishlist at a specific
  time.
- **Share-Link Grant:** Permission recorded for a person to view a specific
  wishlist via its current share link. If the wishlist's share link is rotated or
  revoked, older grants are no longer valid.

### Functional Requirements

1. **Grouped share-access verification:** When opening viewing history, active
   share-link grants for the wishlists in the recent visit list are verified
   together rather than one wishlist at a time.
2. **Preserved visibility rules:** A wishlist where the person is neither owner
   nor member appears in viewing history if and only if the person holds a valid
   share-link grant matching that wishlist's current share link and history
   visibility rules allow it.
3. **Preserved owner and member access:** Wishlists owned by the person or where
   the person is a member remain governed by their existing ownership and
   membership rules.
4. **Empty history handling:** If the person has no recent visits, no
   share-access verification is performed and an empty list is returned.
5. **Unchanged output:** The returned wishlists, their ordering, visit
   timestamps, and displayed attributes remain identical to current behavior.

### Non-Functional Requirements

- **Performance:** Share-link grant verification for a viewing-history open
  scales with the grouped request rather than linearly with the number of
  non-owner, non-member wishlists in the history list.
- **Security and Privacy:** Revoked or rotated share links must continue to
  exclude the corresponding wishlists from the person's viewing history.
- **Constraints and Assumptions:**
  - Viewing history remains capped by the caller's requested limit (default 20
    on the history route), though larger limits must remain supported safely.
  - Implementation language is Python.

## Q&A

- **Q:** Why is this technical-debt item needed from a business perspective?
  **A:** Even after WISHENKA-325 batched wishlist headers and memberships, a
  person whose recent history contains many wishlists opened via share links
  still triggers one share-access check per wishlist. Batching those checks
  keeps the viewing history screen consistently fast while preserving the exact
  same access boundaries and user-visible results. (Source:
  `ai-tasks/WISHENKA-325/60-tech-debt.md`, Follow-up 1.)
