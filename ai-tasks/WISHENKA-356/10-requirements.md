# WISHENKA-356: Align anonymous public wishlist view verification with the giver perspective

## Goals

Ensure that automated verification of the public wishlist view accurately reflects the product's role-based visibility rules:
- **Giver coordination:** An unauthenticated (anonymous) visitor opening a shared wishlist link is treated as a prospective giver, not as the gift recipient, and must see up-to-date aggregate item availability so they do not purchase already-taken gifts.
- **Surprise preservation:** The gift recipient must remain completely isolated from any reservation or availability information, and no individual reservation records or giver identities may be disclosed to anonymous visitors.
- **Reliable quality gate:** Eliminate outdated test expectations and descriptions left over from the previous anonymous-recipient assumption so the automated suite faithfully validates the intended business behavior.

## User Stories

- **As an Anonymous Visitor (Prospective Giver)** viewing a shared wishlist without signing in, I want to see how many units of each wish are still available (and see that count decrease when someone reserves a unit), while not seeing who reserved items or any personal reservation status, so that I can coordinate gift-giving without duplicating purchases.
- **As an Identified Giver** viewing a shared wishlist, I want to see my own reservation status alongside aggregate availability, so that I know which gifts I have already reserved.
- **As a Gift Recipient** (wishlist owner or co-owner) viewing my own shared wishlist, I want no reservation or availability information to be disclosed to me, so that the surprise is preserved.

## Definition of Done

1. Automated verification for the anonymous public wishlist view confirms that:
   - An unauthenticated visitor is recognized as unidentified (`identified` is false).
   - Before and after another giver reserves a unit of a wish, the aggregate available quantity shown to the anonymous visitor reflects the reservation (decreases by the reserved amount).
   - Individual reservation records, giver identities, and personal reservation flags remain hidden/empty for the anonymous visitor.
   - An identified giver still sees their own active reservation status.
   - The gift recipient (owner) still receives no availability or reservation details.
2. The test description and expectations consistently refer to the unauthenticated caller as an anonymous visitor / prospective giver rather than an "unidentified recipient".
3. The verification suite passes without setup or assertion failures under the current product behavior.

## Task Description

### Problem
Previously, an unauthenticated visitor to the public wishlist view was treated as a potential recipient and shown a silent view with no availability information, unchanged before and after a reservation. Product behavior was updated (in WISHENKA-235) so that an unauthenticated visitor is projected as a prospective giver who sees aggregate availability, while individual reservation details remain hidden and the actual gift recipient remains isolated.

An existing automated check was left expecting the old silent-recipient behavior (expecting availability to be omitted and the payload to remain identical before and after a reservation), and was also previously blocked in setup by an unrelated circular-import issue.

### Implementation Language
- **Python**

### Scope & System Boundaries
- **In scope:** Updating and verifying the automated test expectations and description for the anonymous public wishlist view behavior.
- **Out of scope:** Changing production visibility logic, modifying the public wishlist list summary behavior, or altering recipient surprise-protection rules.

### Main Business Entities
- **Wishlist:** A shared collection of wishes accessible via a public link.
- **Wish:** An item in a wishlist with a title and a target/available quantity.
- **Reservation:** A giver's commitment to purchase a quantity of a wish.
- **Anonymous Visitor (Prospective Giver):** An unauthenticated user viewing a shared wishlist; sees aggregate availability but no personal reservation state or reservation list.
- **Identified Giver:** An authenticated non-recipient user viewing a shared wishlist; sees aggregate availability and their own reservation status.
- **Recipient:** The wishlist owner/beneficiary; sees no availability or reservation information.

### Constraints & Assumptions
- Production behavior for anonymous public wishlist viewing is already established and must not be weakened.
- A prior fix for the pre-existing startup/import cycle may have already adjusted part of the test assertions; Step 2/3/4 must verify the exact current state of the test and ensure both assertions and documentation/docstring match the requirements completely.

## Q&A

- **Q: Why should an anonymous visitor see changing availability instead of a completely static response?**
  **A:** Per the product specification (`specs/00-high.md` and WISHENKA-235), an anonymous visitor opening a shared wishlist link is a prospective giver. Showing aggregate remaining availability prevents duplicate gift purchases, while hiding individual reservation lists, giver identities, and personal reservation flags preserves privacy. Only the gift recipient is isolated from availability and reservation details to protect the surprise.
