# WISHENKA-322: Reliable Wishlist Creation Retries

## Goals

Let a user retry creating a wishlist after an uncertain response without accidentally creating
multiple lists. A creation can succeed even when its response is lost or an intermediary reports
an error; the user should be able to recover the original result while keeping control of their
entered data.

## User Stories

- As a wishlist owner, I can retry the same confirmed creation after a connection or server error
  and get the originally created list rather than a duplicate.
- As a wishlist owner, I can correct the form after a failed attempt and submit the changed details
  as a new creation without confusing it with the earlier attempt.
- As an integrating client, I can identify a retry of a creation and receive a consistent result,
  while existing clients that do not provide such an identifier continue to work.

## Definition of Done

1. A valid confirmed creation succeeds with the existing fields, validation, ownership, defaults,
   response and navigation behavior. Merely opening, editing, or leaving the form creates nothing.
2. Within the existing retry-retention period, repeated or concurrent requests from the same user
   for the same creation attempt and same details produce at most one wishlist. Once successful,
   a retry returns the original successful result, including its identity and response status.
3. Reusing an attempt identifier with different creation details for the same user is rejected as
   a conflict (HTTP 409); it creates no additional wishlist and leaves the original result intact.
4. Attempt identities are scoped to the authenticated user: one user's identifier cannot expose,
   replay, or conflict with another user's creation. Authentication and authorization remain intact.
5. A creation and its retry record succeed together or neither takes effect. A failure before
   completion must not leave an unusable retry record or an extra wishlist on retry.
6. The Mini App keeps the same attempt identity when the user retries unchanged details after an
   uncertain or failed response. A successful creation or any form-field change starts a new
   attempt; cancelling and reopening the form starts a fresh attempt as well.
7. The form retains entered values and gives the existing failure feedback on an unsuccessful
   attempt. Existing validation and double-submit protection remain effective in the Mini App and
   a plain mobile browser.
8. An absent attempt identifier preserves the existing creation behavior for compatible clients;
   malformed identifiers are rejected according to the existing identifier rules without creating
   a list. Retry protection applies only while its record is retained.
9. Automated checks cover replay, changed-details conflict, account isolation, concurrent retries,
   atomic failure, and existing no-identifier behavior. Browser checks simulate a committed
   creation whose response is lost, retry unchanged details, and verify a single list, plus a new
   attempt after form changes. Existing creation and validation checks continue to pass.

## Task Description

The creation flow currently prevents rapid duplicate submissions in a single page instance, but
that guard cannot tell whether a request succeeded when the response was lost. A later retry may
therefore add a duplicate. The requested change applies the established retry contract to new
wishlist creation and gives the creation form a stable identity for each unchanged attempt.

The business entities are the authenticated owner, the wishlist and its creation details, and a
creation attempt that associates an owner and a set of details with its outcome. The retry scope
is an individual user's creation attempt, not a global prohibition on multiple similar lists:
users may intentionally create separate lists with identical details through separate attempts.

Implementation languages: Python for server behavior and JavaScript for the Mini App.

### Scope and constraints

- Applies to personal wishlist creation and its existing Mini App creation form. It does not change
  list editing, sharing, reservation secrecy, deletion, or existing lists.
- An uncertain failure cannot prove whether the server committed; recovery is guaranteed for an
  unchanged retry only while the existing retry record remains available. A changed form is a new
  attempt and does not undo a creation that may already have succeeded.
- A fresh form opened after cancellation or a page reload is a new attempt; persistence of draft
  data or retry identity across reloads is outside this task.
- Apply the existing retry identifier validation and retention policy; no new user-facing setting
  or extension of retention is required.

## Q&A

- **Why is this needed?** The limitation recorded in WISHENKA-296 allows a duplicate when creation
  commits but the response is lost. Preventing duplicates keeps the owner's list collection under
  their control and makes retrying reliable.
- **Does matching content alone identify a retry?** No. A distinct attempt may intentionally create
  an identical list. Only the same owner's same attempt and same details are replayed.
- **What happens if details change after an uncertain response?** The changed submission is a new
  attempt. The earlier list may already exist; the change does not delete or modify it.
- **What is the compatibility boundary?** Clients without a retry identifier retain their current
  creation behavior. Existing identifier validation, retention, authentication and normal form
  validation continue to apply.
- **Sources:** Jira WISHENKA-322; `ai-tasks/WISHENKA-296/60-tech-debt.md` S-3;
  `ai-tasks/WISHENKA-296/10-requirements.md` F6; `in-docs/spec.md` section 4.2 and UC-01.
