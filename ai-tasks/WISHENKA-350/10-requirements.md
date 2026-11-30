# WISHENKA-350: Consistent Rules for Shared Wishlist Actions

## Goals

Protect the consistency of wishlist actions across the service so that owners, collaborators,
recipients, and givers receive the same access and business rules when they use a shared action.
Detect accidental changes that bypass the established rules before they can reach users.

## User Stories

- As a wishlist participant, I want shared actions to follow the same established rules whenever
  the application performs them, so that outcomes and access restrictions remain consistent.
- As a maintainer, I want changes that disconnect a shared action from its established rules to
  be detected, so that an unused fallback cannot silently become an alternative rule set.

## Definition of Done

- Every action currently designated as shared uses its corresponding established wishlist rule
  when the service has access to the persistent wishlist store.
- For every such action, automated verification demonstrates that the corresponding established
  rule is invoked, and detects a missing or incorrectly connected action.
- When the service has no persistent wishlist store, a shared action fails closed and does not
  invoke the established persistent rule.
- Existing action signatures, outcomes, access restrictions, and user-facing behavior remain
  unchanged.
- The verification covers the whole current shared-action inventory and continues to cover it
  when that inventory changes.

## Task Description

The current service exposes shared wishlist actions whose business rules are maintained in a
common rule set. An accidental mismatch between an exposed action and that rule set could leave
an action unavailable or allow an unused fallback to become a second, inconsistent source of
rules. This task adds assurance of that connection; it does not introduce new wishlist actions or
change their semantics.

The business entities in scope are a **wishlist**, its **participants** (owner, collaborator,
recipient, or giver), and a **shared wishlist action** governed by the established wishlist rules.
Persistence is available in normal store-backed operation; without it the shared action must fail
closed. The work must not weaken access controls or reveal protected wishlist information.
Python is the implementation language.

## Q&A

- **Why verify the shared action connection?** A disconnected action could behave differently or
  stop working, undermining consistent wishlist behavior and access checks. The risk and requested
  coverage are documented in [WISHENKA-323 technical debt](../WISHENKA-323/60-tech-debt.md).
- **Does this change product behavior?** No. It preserves the established rules and adds
  regression assurance for both store-backed and no-store operation.
