# WISHENKA-284: Supported IP-pinned outbound connection integration

## Goals

Keep product-link previews reliable and secure across supported network dependency updates.
Currently, the application pins validated destination IP addresses by hooking into undocumented
internal structures of its HTTP client and connection-pool stack. While unknown internal layouts
fail closed to prevent unsafe requests, any routine dependency upgrade can break preview fetching
or cause service disruption. Replacing this private hook with a supported integration ensures
predictable upgrades without weakening protections against server-side request forgery (SSRF),
DNS rebinding, or TLS identity spoofing.

Implementation language: Python, consistent with the existing application.

## User Stories

- As a wishlist owner, I want product-link previews to continue working reliably after routine
  dependency updates, so that adding a wish from a link does not suddenly fail or require manual
  entry due to internal library changes.
- As an operator, I want every outbound preview request and redirect to connect only to the
  validated destination IP address while preserving proper TLS identity verification, so that
  attackers cannot use DNS rebinding or certificate mismatches to reach internal or unintended
  hosts.
- As an operator, I want dependency upgrades affecting the network client stack to be verified
  against an automated compatibility matrix before deployment, so that breaking changes are caught
  before reaching production.
- As an integrator, I want explicitly configured direct outbound routes to remain supported and
  properly closed when no longer needed, so that caller-owned and application-owned resources
  behave predictably.

## Definition of Done

1. Outbound preview fetching and redirect handling use only supported, documented integration
   mechanisms of the HTTP client and connection stack, with no reliance on undocumented internal
   attributes or private hooks for IP pinning.
2. Every outbound request and every intermediate redirect hop resolves and validates destination
   addresses against the active safety policy, and connects strictly to the validated IP address
   without re-querying DNS at connection time (preventing DNS rebinding / TOCTOU).
3. Encrypted (HTTPS) connections to pinned IP addresses continue to present the original target
   hostname for TLS Server Name Indication (SNI) and verify the server certificate against that
   expected hostname.
4. Explicitly configured direct outbound routes remain functional, preserve request isolation and
   safety checks, and fail closed if an unsupported or unsafe connection state is encountered.
5. Connection pools and transport resources created by the application or an integrator follow their
   intended lifecycle: application-owned resources are cleanly released on shutdown, and
   connections may be reused safely without leaking state across requests.
6. Automated verification covers:
   - DNS rebinding prevention (connection targets only the validated pinned IP);
   - TLS hostname verification and SNI accuracy on pinned-IP HTTPS connections;
   - direct route creation, dispatch, and policy enforcement;
   - clean resource lifecycle and shutdown;
   - an automated compatibility matrix across the supported HTTP client and connection-pool
     dependency versions.
7. Supported dependency version ranges and the pre-deployment dependency-change verification
   requirement are documented so operators can safely evaluate future updates.

## Task Description

When a wishlist owner submits a product URL, the application fetches page metadata to build an
editable preview. Because outbound requests target user-supplied URLs, the application enforces
strict SSRF protections: validating URL schemes, resolving DNS, blocking forbidden/internal IP
ranges, and pinning the validated IP address for the actual network connection so that a
subsequent DNS change cannot redirect the connection to an internal address.

In the current system, this IP-pinning behavior relies on undocumented internal hooks of the HTTP
client library. A follow-up from `WISHENKA-114` (`ai-tasks/WISHENKA-114/60-tech-debt.md`)
identified this coupling as high-priority technical debt: even though an unrecognized internal
layout fails closed, an upstream patch or minor release could silently disable previews in
production.

### Scope

- Investigating and adopting a supported integration mechanism for IP-pinned outbound connections
  within the preview-fetching subsystem.
- Preserving all existing SSRF policy checks, redirect validation, DNS rebinding protection, TLS
  hostname/SNI verification, direct-route behavior, and resource lifecycle guarantees.
- Establishing automated tests for all security and lifecycle invariants and a version-compatibility
  matrix for the supported HTTP client and connection-pool dependencies.
- Documenting supported dependency versions and pre-deployment dependency verification steps.

### Out of Scope

- Changing user-facing wishlist or preview UI workflows, metadata extraction rules, or caching
  policies.
- Relaxing SSRF validation rules or allowing unverified proxies or arbitrary unvalidated external
  clients (already addressed in `WISHENKA-114`).
- Addressing unrelated test-suite performance or flaky i18n tests (`WISHENKA-285`, `WISHENKA-283`).

### Main Business Entities

- **Wishlist Owner**: Submits a product link and receives an editable preview (or manual entry
  fallback if the fetch is blocked or fails).
- **Operator**: Maintains the deployed application, enforces outbound security policies, and
  verifies dependency updates prior to deployment.
- **Integrator**: Configures or invokes explicit direct outbound routes for preview fetching.
- **External Product Page**: The remote HTTP/HTTPS resource targeted by a preview request or
  redirect chain.
- **Outbound Safety Policy**: The set of rules governing allowed schemes, forbidden IP ranges,
  redirect limits, and response-size limits.

## Constraints and Assumptions

- **Security-first fail-closed behavior**: If destination validation or IP pinning cannot be
  guaranteed, the outbound request must be rejected rather than falling back to an unpinned
  connection.
- **No regression in SSRF or TLS guarantees**: Replacing the internal hook must not weaken DNS
  rebinding protection, certificate validation, SNI, credential stripping, or redirect-hop
  inspection.
- **Pre-deployment gate until resolved**: Until this task is complete (and for any future upgrades
  outside the tested matrix), changes to the HTTP client or connection-pool dependencies must be
  reviewed and verified before deployment.
- **Supported versions**: Compatibility must be explicitly defined and tested for the supported
  HTTP client and connection-pool dependency versions; unsupported versions are not implicitly
  guaranteed.

## Q&A

- **Why replace the private connection-pinning hook?**
  Although the current implementation fails closed when it detects an unfamiliar internal layout,
  relying on undocumented library internals creates an operational risk: a routine security or
  maintenance update to the HTTP client or connection-pool library can break all product-link
  previews. Using a supported integration makes dependency upgrades predictable and testable.
- **Can we simply rely on the standard HTTP client without IP pinning?**
  No. Without IP pinning, an attacker-controlled DNS server can return a public IP during
  validation and a private/internal IP when the HTTP client opens the socket (DNS rebinding /
  TOCTOU). IP pinning is a mandatory security requirement.
- **What happens if an HTTPS server's certificate is checked when connecting to an IP?**
  Connecting directly to an IP address without preserving the original hostname for TLS SNI and
  certificate verification would either fail TLS validation or weaken identity checks. Both SNI and
  hostname verification against the original target host must remain intact.
- **What if a supported integration requires constraining or pinning specific dependency versions?**
  Any required version constraints and the tested compatibility matrix must be explicitly
  documented and enforced in automated checks so dependency updates remain safe.
