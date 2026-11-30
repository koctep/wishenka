# WISHENKA-348: Fix baseline share-page and public wishlist view failures

## Goals

Ensure that users opening a shared wishlist link or public wishlist view can reliably view and interact with the wishlist without encountering server errors. Restoring this baseline functionality protects two core product invariants:

1. **Instant access by link**: Gifters and visitors can open a shared wishlist immediately without barriers or failures.
2. **Surprise preservation**: Recipients and anonymous visitors never see gift reservation details, while gifters see accurate availability information.

## User Stories

- **As a Gifter**, I want to open a shared wishlist link and view the wishlist and its items without errors, so that I can see what the recipient wants and coordinate my gift.
- **As a Gifter**, I want to expand and collapse wish cards on a shared wishlist page using either a pointer click or keyboard controls (`Enter`, `Space`), so that I can inspect full item details comfortably.
- **As a Wishlist Viewer (Gifter or Recipient)**, I want the shared wishlist view to be read-only with respect to item ordering (no reorder handle and no ability to reorder items), so that the owner's intended presentation is preserved.
- **As a Recipient**, I want any reservation details to remain hidden when I open a shared wishlist link, so that the surprise of my gifts is never spoiled.
- **As an Anonymous Visitor**, I want public wishlist views to load cleanly without disclosing private reservation information, so that gift coordination remains confidential.

## Definition of Done

- Opening a shared wishlist page loads successfully with all required static assets available offline/locally and renders the wishlist without server errors.
- Wish cards on the shared wishlist page can be toggled open and closed via pointer click, `Enter` key, and `Space` key.
- The shared wishlist page displays no reorder handle and does not allow viewers to reorder wish items.
- Opening a shared link as a recipient hides all reservation information.
- Anonymous public wishlist views succeed and do not disclose reservation details, while authenticated gifter views continue to show gifter-appropriate information.
- All eight baseline share-page and public wishlist scenarios pass reliably without regression.

## Task Description

### Problem Statement

Opening a shared wishlist page or public wishlist view currently fails with an internal storage/server error instead of returning the wishlist view. As a result, all core share-page and public wishlist user journeys—loading the share page, toggling wish cards, enforcing non-reorderable shared views, and serving role-appropriate public views—are broken.

### Programming Language

- **Python**

### Functional Requirements

1. **Share Page Rendering**: Opening a valid shared wishlist link must render the wishlist page successfully for visitors, recipients, and gifters.
2. **Public Wishlist Access**: Requesting a public wishlist view (both anonymously and as a gifter) must return the wishlist data without failing on data access or persistence.
3. **Interactive Wish Cards**: On the shared wishlist page, users must be able to toggle wish cards using click, `Enter`, and `Space`.
4. **Read-Only Ordering on Share Page**: The shared wishlist page must not expose item-reordering controls or allow reordering items.
5. **Role-Appropriate Visibility (Surprise Invariant)**:
   - Recipient views via a shared link must omit reservation status and gifter details.
   - Anonymous public views must not disclose reservation details.
   - Gifter views must display gifter-relevant reservation/availability state.

### Non-Functional Requirements

- **Reliability & Data Consistency**: Viewing a shared or public wishlist must not fail due to invalid or missing relational references during read/tracking operations.
- **Privacy & Confidentiality**: Reservation data must never leak to recipients or anonymous viewers.
- **Offline Asset Availability**: Shared pages must load cleanly using bundled/local assets without requiring external network access.
- **Accessibility**: Interactive wish card controls on the shared page must be operable via keyboard (`Enter`, `Space`) as well as pointer click.

### Constraints and Assumptions

- **Scope Boundary**: This task covers only the baseline share-page and public wishlist view failures represented by the eight identified test scenarios.
- **Out of Scope**:
  - Unrelated history-screen flakiness (tracked separately as `WISHENKA-311`).
  - Public-link rate-limiting behavior introduced after commit `7e7b7f1`.
- **No Functional Regressions**: Existing wishlist management, owner editing, and gifter reservation workflows must remain intact.

### Main Business Entities

- **Wishlist**: A collection of wishes created by an owner, accessible via a share link or public view.
- **Wish**: An individual item within a wishlist (title, description, price, link, quantity) rendered as a toggleable card.
- **Share Link**: A direct link allowing recipients, gifters, or anonymous visitors to open a wishlist.
- **Reservation**: A gifter's commitment to purchase a wish, which must remain hidden from recipients and anonymous visitors.
- **Viewer Roles**:
  - **Owner**: Creator of the wishlist with full management rights.
  - **Recipient**: Intended gift receiver; must never see reservation details.
  - **Gifter**: User viewing a shared wishlist to coordinate and reserve gifts.
  - **Anonymous Visitor**: Unauthenticated viewer accessing a public wishlist link.

## Q&A

- **Why is this fix needed from a business perspective?**
  Sharing wishlists by link is the primary way gifters discover wishes and coordinate gifts. When shared and public wishlist pages fail with a server error, users cannot view shared lists at all, breaking the core product value proposition.
- **Are history-screen flakes part of this task?**
  No. The history-screen flake is tracked separately under `WISHENKA-311` and is explicitly out of scope for `WISHENKA-348`.
