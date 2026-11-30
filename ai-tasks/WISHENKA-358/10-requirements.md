# WISHENKA-358: Concurrent Wish Preview Requests

## Goals

Let people preview wish links reliably when several previews are requested at the same time.
A slow external product source should not force an unrelated preview to wait for it, and one
person's preview must not expose another person's browsing state. This preserves a responsive
quick-add experience and confidence that personal data stays isolated.

## User Stories

- As an owner or member of an active wishlist, I want to preview a product link while another
  preview is in progress so that I can continue adding wishes without unnecessary delay.
- As a person requesting a preview, I want each request's browsing state to remain private so
  that a product source does not receive another request's cookies.
- As a wishlist owner, I want existing access rules to continue to apply to previews so that
  unauthorized people cannot use my list to request them.

## Definition of Done

- Two authorized link previews can reach their external product sources concurrently, including
  while the other source has not yet returned, and both can complete successfully.
- Concurrent requests do not transmit cookies received from another preview to the product source.
- Automated regression coverage demonstrates actual overlap between two preview requests and
  checks each request's isolation; a merely sequential execution is insufficient.
- Existing preview access rules remain in effect: owners and members can preview for an active
  list; unauthorized or missing/deleted lists are rejected, and archived lists are rejected under
  their existing conflict behavior. Rejected requests do not fetch product information.
- Previewing does not create or modify a wish. Plain text retains its existing immediate behavior;
  product information and fallback behavior remain available as before.
- Existing applicable preview, access, and isolation checks continue to pass.

## Task Description

A preview is a temporary presentation of information from an entered product link or text; saving
is a separate action. The present flow can serialize previews while waiting for a product source,
which prevents a reliable concurrent isolation check and can delay another user's preview.

The scope is simultaneous quick-add previews and preservation of their existing access, output,
error, and isolation behavior. Product-source availability is outside the application's control;
this task does not promise a fixed response time or change product parsing, wishlist permissions,
or wish creation. The implementation language is Python.

### Business Entities

- **Person:** an owner or member authorized to edit an active wishlist, or an unauthorized visitor.
- **Wishlist:** the list whose access and active status govern whether preview is allowed.
- **Preview request:** one person's temporary request derived from a link or text input.
- **Product source:** an external source of link metadata that may respond slowly or be unavailable.
- **Browsing state:** request-specific cookies or comparable state that must remain isolated.

## Q&A

- **Why is concurrency required?** A slow product source should not hold up another eligible
  person's quick-add preview, and simultaneous use must preserve request isolation.
- **Does a preview save a wish?** No. Saving is a separate, explicit action.
- **What happens when metadata cannot be obtained?** The existing manual-entry fallback remains.
- **Sources:** [Product specification](../../in-docs/spec.md) section 5.3 and
  [Mini App developer documentation](../../doc/dev/miniapp.md) section 9.3.
