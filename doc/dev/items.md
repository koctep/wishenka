# Items Domain: Input Parsing, Metadata Extraction, Preview Service, Marketplace Normalization, REST CRUD API, Piece Accounting, Safe Archiving, and Network Security

## Overview

The `wishenka.items` package and its integration with `wishenka.wishlists` implement universal wish creation, marketplace URL sanitization, rich asynchronous metadata extraction, resilient anti-bot degradation, enterprise-grade SSRF defense, streaming DoS payload limits, RESTful CRUD lifecycle endpoints, piece-by-piece inventory accounting, atomic reordering, safe archiving, and collaborative gift targeting for the **Wishlist Service («Вишенка»)** Telegram Mini App.

```text
+----------------------------------------------------------------------------------------------------+
|                                      User Input Entry                                              |
|   (Plain text note, explicit URL https://..., implicit domain ozon.ru/..., or mobile share text)   |
+----------------------------------------------------------------------------------------------------+
                                                   |
                                                   v
+----------------------------------------------------------------------------------------------------+
|                          UniversalInputClassifier.classify(raw_text)                               |
|   - Output: InputClassificationResult (input_type, normalized_url, residual_text, url_truncated)   |
+----------------------------------------------------------------------------------------------------+
                                                   |
                     +-----------------------------+-----------------------------+
                     | PLAIN_TEXT                                                | URL / COMPOSITE_SHARE
                     v                                                           v
+-----------------------------------------+         +------------------------------------------------+
|       ItemPreviewDTO (Manual Entry)     |         |     Marketplace URL Sanitizer (clean_url)      |
|   - title = residual_text               |         |  - Strip utm_*, clid, from=share*, tracking    |
|   - is_fallback = False                 |         +------------------------------------------------+
+-----------------------------------------+                                  |
                                                                             v
                                                    +------------------------------------------------+
                                                    |            UrlMetadataService                  |
                                                    |  - Scheme Check (SSRFPolicy.allowed_schemes)   |
                                                    |  - Async DNS Resolution (getaddrinfo)          |
                                                    |  - SSRF IP Validation (is_ip_safe)             |
                                                    |  - SSRFSafeTransport + SSRFSafeNetworkBackend  |
                                                    |    (Pinned-IP & Redirect Hops Check)           |
                                                    +------------------------------------------------+
                                                              |                             |
                                               SSRF / Bad IP  |                             | Destination Safe
                                                              v                             v
                                            +---------------------------+   +--------------------------------+
                                            | SSRFBlockedError / Scheme |   | Streaming HTTP Response Body   |
                                            | Graceful Fallback Preview |   | - Content-Length <= max_bytes  |
                                            | - fallback_reason =       |   | - Stream chunks <= max_bytes   |
                                            |   "ssrf_blocked"          |   |   (default 2 MB, configurable) |
                                            | - is_fallback = True      |   +--------------------------------+
                                            +---------------------------+             |              |
                                                                          > max_bytes |              | <= max_bytes
                                                                                      v              v
                                            +---------------------------+   +--------------------------------+
                                            | ResponseBodyTooLargeError |   | Anti-Bot Challenge / Error?    |
                                            | Graceful Fallback Preview |   | (403/429/503/WAF/Turnstile/    |
                                            | - fallback_reason =       |   |  Qrator challenge signatures)  |
                                            |   "response_too_large"    |   +--------------------------------+
                                            | - is_fallback = True      |             |              |
                                            +---------------------------+      YES    |              | NO (200 OK)
                                                                                      v              v
                                                                        +---------------------+  +-------------------+
                                                                        | Graceful Fallback   |  | HtmlMetadata      |
                                                                        | - is_fallback=True  |  |   Extractor       |
                                                                        | - anti_bot/timeout  |  | - JSON-LD @graph  |
                                                                        | - clean url, store  |  | - AggregateOffer  |
                                                                        +---------------------+  | - OpenGraph       |
                                                                                                 | - Microdata       |
                                                                                                 | - HTML Fallback   |
                                                                                                 +-------------------+
                                                                                                           |
                                                                                                           v
                                                                                                 +-------------------+
                                                                                                 | Rich Preview DTO  |
                                                                                                 | - cleaned title   |
                                                                                                 | - parsed price    |
                                                                                                 | - currency, image |
                                                                                                 | - store name/icon |
                                                                                                 +-------------------+
```

### Key Capabilities

1. **Universal Input Classification**:
   - Accurately classifies user inputs into four distinct types:
     - `PLAIN_TEXT`: Freeform gift description or wish note without hyperlinks.
     - `EXPLICIT_URL`: Direct link containing protocol scheme (`https://...` or `http://...`).
     - `IMPLICIT_URL`: Domain-style link pasted without protocol (e.g. `ozon.ru/product/...`), automatically normalized with `https://`.
     - `COMPOSITE_SHARE`: Mobile OS "Share" text containing both a link and surrounding commentary (e.g. `Посмотри кроссовки https://ozon.ru/t/123 классная модель!`). Extracts the URL while isolating `residual_text`.
2. **Marketplace Normalization & URL Sanitization**:
   - Strips affiliate, tracking, and marketing query parameters (`utm_*`, `clid`, `from=share*`, `ref`, `fbclid`, `yclid`, etc.) via [`clean_url`](file:///home/src/wishenka/items/marketplaces.py#L29) and [`MarketplaceRegistry`](file:///home/src/wishenka/items/marketplaces.py#L162).
   - Extensible marketplace protocol [`MarketplaceRule`](file:///home/src/wishenka/items/marketplaces.py#L83) with built-in rules for major Russian e-commerce platforms: **Ozon**, **Wildberries**, **Yandex Market**, **Avito**, and **Megamarket**.
   - Supported international store: **Amazon.es** (`WISHENKA-410`), an always-on built-in rule
     that canonicalizes product links to `https://www.amazon.es/dp/<ASIN>` (see section 2).
     Other Amazon domains are not supported and keep the generic cleanup.
   - Supported international store: **AliExpress** (`WISHENKA-411`), an always-on built-in rule
     for exactly five hosts (`aliexpress.com`, `www.aliexpress.com`, `ru.aliexpress.com`,
     `aliexpress.ru`, `www.aliexpress.ru`) that canonicalizes product links to
     `https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]` and applies strict price and
     currency extraction (see sections 2, 5 and 6). Other AliExpress hosts and TLDs are not
     supported and keep their previous behavior.
   - Supported international store: **Temu** (`WISHENKA-412`), an always-on built-in rule for
     exactly two hosts (`temu.com`, `www.temu.com`) that keeps the user's slug and canonicalizes
     product links to `https://www.temu.com/<slug>-g-<id>.html[?sku_id=<n>]` (or
     `https://www.temu.com/goods.html?goods_id=<id>[&sku_id=<n>]` for the query form) and applies
     strict price and currency extraction (see sections 2, 5 and 6). Its link shapes are not
     verified against the live site (see *Known limitations of Temu support*). Other Temu
     hosts are not supported and keep their previous behavior.
   - Supported international store: **Miravia** (`WISHENKA-413`), an always-on built-in rule for
     exactly two hosts (`miravia.es`, `www.miravia.es`) without ports or credentials that strips
     only `utm_*`, `gclid`, and `fbclid` tracking parameters, preserves unknown query parameters,
     locale/path segments, scheme, host, and fragment, recognizes `-i<id>[-s<sku>].html` product
     links, and applies bound-offer strict price and currency extraction with nullable `currency`
     support (see sections 2, 5, and 6). Other Miravia hosts and subdomains are not supported and
     keep their previous behavior.
   - Supported international store: **El Corte Inglés** (`WISHENKA-414`), an always-on built-in
     rule for exactly two hosts (`elcorteingles.es`, `www.elcorteingles.es`) without ports or
     credentials that recognizes retail (`A<digits>`), marketplace (`MP_<id>`), and supermarket
     (`/supermercado/.../<digits>`) product paths, keeps an allowlist of variant/seller query
     parameters (`seller`, `color`, `talla`, `size`, `sku`, `sku_id`, `variant`, `offer`),
     canonicalizes product links to `https://www.elcorteingles.es/...`, and applies strict price
     and currency extraction (see sections 2, 5, and 6). Other El Corte Inglés hosts and
     subdomains are not supported and keep their previous behavior.
   - Supported international store: **PcComponentes** (`WISHENKA-415`), an always-on built-in
     rule for exactly two hosts (`pccomponentes.com`, `www.pccomponentes.com`) without ports or
     credentials that recognizes single-segment product slugs (`>= 2` hyphens, excluding
     `_PCCOMPONENTES_NON_PRODUCT_SLUGS`) and `/configurador/<id>` configurator paths, keeps an
     allowlist of variant/offer/configurator query parameters (`offer`, `offer_id`, `seller`,
     `seller_id`, `variant`, `sku`, `sku_id`, `color`, `size`, `talla`, `config`, `id`),
     canonicalizes product links to `https://www.pccomponentes.com/...`, and applies strict price
     and currency extraction (see sections 2, 5, and 6). Other PcComponentes hosts and
     subdomains are not supported and keep their previous behavior.
   - Supported international store: **MediaMarkt** (`WISHENKA-416`), an always-on built-in rule
     for exactly two hosts (`mediamarkt.es`, `www.mediamarkt.es`) without ports or credentials
     that recognizes `/es/product/<slug>-<id>.html` and `/product/<slug>-<id>.html` product paths
     (rejecting trailing slashes), keeps an allowlist of Mirakl offer/variant query parameters
     (`offerId`, `offer_id`, `offer`, `sellerId`, `seller_id`, `seller`, `sku`, `sku_id`, `model`,
     `variant`, `color`, `size`, `capacity`, `id`), canonicalizes product links to
     `https://www.mediamarkt.es/...`, and applies strict price and currency extraction (see
     sections 2, 5, and 6). Other MediaMarkt hosts and subdomains are not supported and keep their
     previous behavior.
   - Supported international store: **Decathlon** (`WISHENKA-417`, `WISHENKA-483`), an always-on
     built-in rule for exactly two hosts (`decathlon.es`, `www.decathlon.es`) without ports or
     credentials that recognizes legacy (`/es/p/<slug>/_/R-p-<id>`, `/p/<slug>/_/R-p-<id>`) and
     new (`/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>`,
     `/p/<slug>/<id>`) product paths (rejecting trailing slashes), keeps an allowlist of
     variant/model/offer query parameters (`mc`, `c`, `talla`, `size`, `color`, `variant`, `sku`,
     `sku_id`, `offer`, `offer_id`, `seller`, `seller_id`, `id`), canonicalizes product links to
     `https://www.decathlon.es/...`, normalizes `product_identity` (`dec:<id>` or
     `dec:<id>:c<variant>`), and applies strict price and currency extraction (see sections 2, 5,
     and 6). Other Decathlon hosts and subdomains are not supported and keep their previous
     behavior.
   - Supported international store: **IKEA** (`WISHENKA-418`), an always-on built-in rule for
     exactly two hosts (`ikea.com`, `www.ikea.com`) without ports or credentials that recognizes
     `/es/es/p/<slug>-<article_id>/` (with or without trailing slash, 8-digit or `s`-prefixed
     8-digit article IDs), keeps an allowlist of variant/article/offer query parameters (`variant`,
     `color`, `colour`, `size`, `talla`, `sku`, `sku_id`, `article`, `offer`, `offer_id`, `id`),
     canonicalizes product links to `https://www.ikea.com/es/es/p/<segment>/`, and applies strict
     price and currency extraction (see sections 2, 5, and 6). Mobile/share short links on
     `ingka.page.link` are followed as external redirects by `ItemPreviewService`. Other IKEA hosts,
     locales, and subdomains are not supported and keep their previous behavior.
   - Supported international store: **Zara** (`WISHENKA-419`), an always-on built-in rule for
     exactly two hosts (`zara.com`, `www.zara.com`) without ports or credentials that recognizes
     `/es/<lang>/<slug>-p<id>.html` (and `/es/<lang>/p<id>.html`, rejecting trailing slashes, for
     `_ZARA_ES_LANGS`: `es`, `en`, `ca`, `gl`, `eu` and 6–12 digit IDs), keeps an allowlist of
     variant query parameters (`v1`, `variant`, `color`, `colour`, `size`, `talla`, `sku`,
     `sku_id`, stripping `v2` and tracking params), canonicalizes product links to
     `https://www.zara.com/es/<lang>/<segment>`, and applies strict price and currency extraction
     (see sections 2, 5, and 6). External short links on `go.zara` are followed as external
     redirects by `ItemPreviewService` (same-domain `/share/...` links without `/es/<lang>/...-p<id>.html`
     are rejected as `not_a_product_link`). Other Zara hosts, regions, and subdomains are not
     supported and keep their previous behavior.
   - Supported international store: **Zalando** (`WISHENKA-420`), an always-on built-in rule for
     exactly two hosts (`zalando.es`, `www.zalando.es`) without ports or credentials that recognizes
     single-segment `/<slug>-<sku>.html` and `/<sku>.html` paths (rejecting trailing slashes,
     requiring digits in both `<config>` and `<color>` parts of `<sku>`), keeps an allowlist of
     variant/offer query parameters (`size`, `talla`, `color`, `colour`, `variant`, `sku`, `offer`,
     `offer_id`), canonicalizes product links to `https://www.zalando.es/<segment>`, and applies
     strict price and currency extraction (see sections 2, 5, and 6). External short links on
     `zln.do` are followed as external redirects by `ItemPreviewService`. Other Zalando hosts,
     regions, and subdomains are not supported and keep their previous behavior.
   - Supported international store: **LEGO** (`WISHENKA-423`), an always-on built-in rule for
     exactly two hosts (`lego.com`, `www.lego.com`) without ports or credentials that recognizes
     `/es-es/product/<slug>-<set_number>` and `/es-es/product/<set_number>` paths (normalizing
     trailing slashes, requiring at least one digit in the 4–8 character alphanumeric `<set_number>`),
     keeps an allowlist of variant/offer query parameters (`variant`, `sku`, `id`, `offer`,
     `offer_id`, `color`, `colour`), canonicalizes product links to
     `https://www.lego.com/es-es/product/<segment>`, and applies strict price and currency extraction
     (see sections 2, 5, and 6). External short links on `lego.build` are followed as external
     redirects by `ItemPreviewService`. Other LEGO hosts (`shop.lego.com`, `ideas.lego.com`,
     `education.lego.com`), regions (`/en-us/product/...`, `/fr-fr/product/...`), and subdomains are
     not supported and keep their previous behavior.
   - Supported international store: **Apple** (`WISHENKA-424`), an always-on built-in rule for
     exactly two hosts (`apple.com`, `www.apple.com`) without ports or credentials that recognizes
     `/es/shop/product/<part>[/<rev>][/<slug>]` and `/es/shop/buy-<family>/<model>[/<config>]` paths
     (normalizing trailing slashes), keeps an allowlist of variant/configurator query parameters
     (`product`, `step`, `option`, `part`, `sku`, `variant`, `model`, `color`, `colour`, `finish`,
     `storage`, `capacity`, `memory`, `size`, `connectivity`, `case`, `band`), canonicalizes product
     links to `https://www.apple.com/es/shop/...`, and applies strict price and currency extraction
     (see sections 2, 5, and 6). External short links on `apple.co` are followed as external
     redirects by `ItemPreviewService`. Other Apple hosts (`store.apple.com`, `apps.apple.com`,
     `support.apple.com`, `developer.apple.com`), regions (`/us/shop/...`, `/shop/product/...`), and
     subdomains are not supported and keep their previous behavior.
   - Supported international store: **Carrefour** (`WISHENKA-425`), an always-on built-in rule for
     exactly two hosts (`carrefour.es`, `www.carrefour.es`) without ports or credentials that
     recognizes product paths ending in `/p` with at least 3 segments (`/<category-or-slug>/.../<id>/p`,
     normalizing trailing slashes and case of `/p`), excludes non-product prefixes (`carrito`,
     `checkout`, `mi-cuenta`, `login`, `registro`, `buscar`, `tiendas`, `club-carrefour`), validates
     product IDs (`R-...`, `VC4A...`, or 5–32 char numeric/alphanumeric SKU with at least one digit),
     keeps an allowlist of 1P/3P offer & variant query parameters (`offer`, `offer_id`, `seller`,
     `seller_id`, `variant`, `sku`, `sku_id`, `color`, `colour`, `size`, `talla`, `capacity`),
     canonicalizes product links to `https://www.carrefour.es/.../p`, forces `store_name="Carrefour"`
     (`store_name_overrides_page=True`), and applies strict price and currency extraction
     (`strict_pricing=True`, see sections 2, 5, and 6). Subdomains (`viajes.carrefour.es`,
     `pass.carrefour.es`, `serviciosfinancieros.carrefour.es`) and other country domains
     (`carrefour.fr`, `carrefour.it`, etc.) are not supported and keep their previous behavior.
   - Resolves canonical store names and platform aliases (e.g. `wb.ru` $\rightarrow$ `Wildberries`, `m.avito.ru` $\rightarrow$ `Авито`).
3. **Server-Side Request Forgery (SSRF) Defense**:
   - Multi-layered defense-in-depth driven by an immutable [`SSRFPolicy`](file:///home/src/wishenka/items/ssrf.py#L49-L77) resolved from [`Settings`](file:///home/src/wishenka/config.py#L68-L205) (`WISHENKA_SSRF_*` environment variables / `.env`), preventing outbound calls to internal infrastructure, local loops, cloud metadata services, and unroutable addresses:
     - Scheme allowlist: defaults to `http` and `https`, configurable via `ssrf_allowed_schemes` (`WISHENKA_SSRF_ALLOWED_SCHEMES`) within `SUPPORTED_SSRF_SCHEMES = {"http", "https"}`; `file://`, `gopher://`, `ftp://`, etc. fail fast on startup or are rejected before network I/O.
     - IP boundary enforcement: unconditionally blocks IPv4/IPv6 private ranges (RFC 1918), loopbacks (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16`, `fe80::/10`), cloud metadata endpoints (`169.254.169.254`), CGNAT (`100.64.0.0/10`), multicast, broadcast, reserved/unspecified addresses, and IPv6-mapped IPv4 representations (`::ffff:127.0.0.1`), plus configurable CIDR blocks via `ssrf_forbidden_cidrs` (`WISHENKA_SSRF_FORBIDDEN_CIDRS`, 20 default CIDRs).
     - Non-blocking asynchronous DNS resolution via `asyncio.get_running_loop().getaddrinfo` with validation across all returned IP addresses, backed by a bounded in-memory TTL/LRU DNS cache ([`DNSCache`](file:///home/src/wishenka/items/ssrf.py#L312-L371), default 60s TTL / 512 hostnames, shared by all ports) that re-validates cached IPs against the caller's active `forbidden_networks` on every hit, and per-event-loop single-flight coalescing keyed by normalized hostname and active CIDR networks (`WISHENKA-94`, `WISHENKA-93`, `WISHENKA-280`).
     - Custom transport [`SSRFSafeTransport`](file:///home/src/wishenka/items/ssrf.py#L912-L1087) and [`SSRFSafeNetworkBackend`](file:///home/src/wishenka/items/ssrf.py#L698-L841) that inspect every outbound request and every intermediate redirect hop under the active `SSRFPolicy` (`_active_policy_var`), pin validated IPs in a task-scoped `ContextVar` (`_pinned_ips_var`), redact URL userinfo credentials before logging ([`redact_url_credentials`](file:///home/src/wishenka/items/ssrf.py#L112-L120)), and connect directly to the pinned IP without re-querying DNS (eliminating DNS rebinding TOCTOU).
4. **DoS & Payload Size Limiting (Configurable, 2 MB Default Ceiling)**:
   - Enforces a configurable response size ceiling (`ssrf_max_response_bytes` / `WISHENKA_SSRF_MAX_RESPONSE_BYTES`, defaulting to 2 MB / `2,097,152` bytes, or per-service `max_bytes` override) on all upstream responses:
     - Fast-fail early rejection on `Content-Length > self.max_bytes` before downloading response bytes.
     - Streaming chunk accumulation counter (`aiter_bytes`) enforcing `self.max_bytes` in real time to neutralize chunked transfer encoding bombs (`Transfer-Encoding: chunked`) or infinite streams.
     - Raises [`ResponseBodyTooLargeError`](file:///home/src/wishenka/items/exceptions.py#L56) immediately when breached, aborting network consumption.
5. **Cascading HTML Metadata Extraction with JSON-LD `@graph` & `AggregateOffer`**:
   - Prioritized hierarchical extraction pipeline: **JSON-LD Schema.org Product/Offer** $\rightarrow$ **OpenGraph** (`og:title`, `og:image`, `product:price:amount`) $\rightarrow$ **Microdata** (`itemprop`) $\rightarrow$ **Standard HTML** (`<title>`, `<meta name="description">`, `<link rel="icon">`).
   - Iteratively traverses bounded JSON-LD graphs and matches standard and URI Product types.
   - Extracts pricing from both simple `Offer` and `AggregateOffer` structures (extracting `lowPrice`, `highPrice`, or `price`).
   - Cleans store advertising noise and marketing slogans from titles using regex patterns (e.g. stripping `— купить в интернет-магазине Ozon`, `в наличии на маркетплейсе`).
   - Normalizes currency symbols (`₽`, `руб`, `₸`, `Br`, `$`, `€`, `£`, `¥`) to standard ISO 4217 uppercase codes.
6. **Anti-Bot & Threat Graceful Fallback**:
   - Zero-crash degradation on SSRF blocks, oversized payloads, anti-bot gates (Cloudflare Turnstile, Qrator, DDoS-GUARD, WAF signatures, Russian marketplace anti-bot screens such as Yandex SmartCaptcha, Avito IP firewall, Ozon/Wildberries/Megamarket browser verification pages, HTTP 403 Forbidden, HTTP 429 Too Many Requests, HTTP 503 Service Unavailable), and network timeouts (2.0s connect budget per TCP connection; 4.0s per read, write or pool wait; no total deadline).
   - Rather than returning 500 server errors, emits a valid fallback [`ItemPreviewDTO`](file:///home/src/wishenka/items/schemas.py#L11-L24) populated with the sanitized URL, recognized store name, and extracted residual title for seamless manual entry (a link that cannot be cleaned safely has no URL or store name, see `invalid_url`) (never leaking anti-bot challenge `<title>` text such as `"Почти готово..."` or `"Доступ ограничен: проблема с IP"` into the wish title).
7. **Piece Accounting & Multi-Quantity Invariants**:
   - Desired quantity boundary: $1 \le \text{desired} \le 1000$.
   - Occupied units are the sum of reservation `quantity` in `ACTIVE` or `PURCHASED`. The free remainder a promise may take is $\max(0, \text{requested} - \text{received} - \text{occupied})$.
   - A receipt adds received units and is capped by requested minus units already received. It leaves the promise open. After a successful receipt, occupied plus received may exceed the requested quantity.
   - **Quantity reduction**: An author may reduce the requested quantity to
     `max(1, received_quantity)` even when open promises occupy more units. A smaller value
     raises `CannotReduceQuantityBelowReservedError` without revealing booking information.
     If received plus occupied units exceed the new quantity, the wish is over-booked and
     existing promises remain unchanged.
   - Inventory writes for one wish run in a wish-scoped SQLite WAL transaction ([`WishlistStore.execute_wish`](file:///home/src/wishenka/wishlists/store.py#L942-L997)). `SQLITE_BUSY` after `busy_timeout` becomes [`InventoryBusyError`](file:///home/src/wishenka/wishlists/exceptions.py#L52-L59) and changes nothing.
   - **Surprise Invariant**: Gift recipients receive [`WishItemRecipientViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L14-L35) strictly devoid of reservation statuses, gifter identities, or booked quantities.
8. **RESTful Wish Items CRUD API & Atomic Reordering**:
   - Complete endpoint suite mounted at `/api/wishlists/{wishlist_id}/items` supporting item creation, listing, detail reading, patch updating, atomic reordering, safe archiving, and restoring.
   - Reordering enforces strict 1:1 active permutation integrity: the request must include all active item IDs with zero duplicates, contiguous display indexing ($0, 1, \dots, N-1$), and transactional commit.
9. **Collaborative Wishlist Targeting & Dual-Role Projections**:
   - Items can be designated for specific members via `recipient_user_id` or descriptive `recipient_name`.
   - Access control verifies `recipient_user_id` belongs to the wishlist's active members.
   - Dual-role projection: recipients see clean recipient views (`WishItemRecipientViewDTO`), while collaborators and gifters see full booking and availability states (`WishItemGifterViewDTO`). Per `WISHENKA-154` (`FR-4` / Q11), a co-author who is also the recipient retains full author rights (edit, archive/restore, record/undo/correct receipt) under strict surprise protection and cannot self-book, while acting as a normal gifter on other wishes in the list.
10. **Safe Archiving & End-of-List Restoration**:
    - Archiving acts as a non-destructive soft-delete (`is_archived = True`), preserving all active reservations in the database while immediately hiding the item from default listings and blocking new bookings.
    - Restoring reactivates the item (`is_archived = False`) and safely appends it to the tail of the active display order (`display_order = max(active_orders) + 1`).
11. **Telegram Mini App (TMA) HTMX Wish Item UI & BottomSheet Modals**:
    - Server-rendered Jinja2 + HTMX interface mounted at `/web/wishlists/{wishlist_id}` ([`wishenka/web/routes/items_ui.py`](file:///home/src/wishenka/web/routes/items_ui.py)) providing a fixed bottom Universal Quick Add Bar (`partials/item_quick_add.html`), debounced live URL preview card (`partials/item_preview_card.html`), Out-of-Band (`hx-swap-oob`) DOM updates, and a detailed creation/editing bottom-sheet modal (`partials/item_edit_modal.html`) with visual Reduction Lock enforcement, HTTP 409 quantity recovery, and HTTP 503 when the wish is busy.
12. **VCR-Compatible Marketplace Web Cassette Testbench (`wishenka.items.cassettes`, `WISHENKA-97`)**:
    - Offline-first recording, sanitization, and deterministic replay engine built on [`CassetteTransport(httpx.AsyncBaseTransport)`](file:///home/src/wishenka/items/cassettes.py#L498) and VCR-compatible YAML cassettes (`tests/cassettes/marketplaces/*.yaml`).
    - Supports three execution modes via [`CassetteMode`](file:///home/src/wishenka/items/cassettes.py#L88) (`REPLAY`, `RECORD`, `REFRESH` or `WISHENKA_CASSETTE_MODE`), fail-closed offline verification raising [`CassetteMissError`](file:///home/src/wishenka/items/exceptions.py#L75) on unrecorded requests, automatic stripping of sensitive headers/cookies/query tokens (`sanitize_headers`, `sanitize_uri`, `sanitize_interaction`), and a CLI audit tool (`python -m wishenka.items.cassettes --verify` / `--mode record|refresh`).

---

## Architecture & Components

The items subsystem consists of eleven core architectural building blocks:

### 1. [`UniversalInputClassifier`](file:///home/src/wishenka/items/classifier.py#L52-L140)

Located in [`wishenka/items/classifier.py`](file:///home/src/wishenka/items/classifier.py).

Responsible for pure string classification and URL normalization without performing network operations.
- Regex pattern [`EXPLICIT_URL_REGEX`](file:///home/src/wishenka/items/classifier.py#L15) detects `https?://` schemes.
- Regex pattern [`DOMAIN_URL_REGEX`](file:///home/src/wishenka/items/classifier.py#L18-L21) matches popular e-commerce TLDs (`.ru`, `.com`, `.org`, `.net`, `.by`, `.kz`, `.io`, `.me`, `.app`, `.store`, `.shop`, `.market`, `.su`) and prepends `https://`.
- Strips matched URL substrings and consolidates surrounding whitespace into `residual_text`.
- Sets `url_truncated=True` when an explicit link was cut inside its credentials, because
  `EXPLICIT_URL_REGEX` stops at spaces, quotes and angle brackets. Then `residual_text` is `None`
  (it would hold the rest of the username or password, so any text before the link is dropped
  too), and the `input_classified` event logs `url_domain=None`. `normalized_url` still holds the
  cut start (for example `https://user:pa`): do not display, log or store it.
- The truncation rule is a heuristic and applies only when the matched part has no `/`, `?` or
  `#` after `//`. It fires when either condition holds for the text right after the match:
  - a quote or angle bracket starts a run without spaces, `/`, `?` or `#` that reaches `@`;
  - the matched network part contains `:`, is not a `host:port` form (`HOST_PORT_REGEX`), and
    `@` follows before any `/`, `?` or `#`.
- [`extract_domain(url)`](file:///home/src/wishenka/items/parser.py#L349) returns only the host:
  no userinfo, port, IPv6 brackets or leading `www.`, in lower case. It returns `None` for an
  empty, hostless or malformed link, including an invalid port.

### 2. Marketplace Rule Registry, External Config & URL Normalization (`wishenka.items.marketplaces`, `wishenka.items.rules_config`)

Located in [`wishenka/items/marketplaces.py`](file:///home/src/wishenka/items/marketplaces.py) and [`wishenka/items/rules_config.py`](file:///home/src/wishenka/items/rules_config.py).

Handles marketplace-specific store identification, URL cleaning, affiliate tracking parameter removal, and external YAML/JSON rules configuration with hot-reloading:

- **Tracking Parameter Sanitization ([`clean_url`](file:///home/src/wishenka/items/marketplaces.py#L33-L77))**:
  - Reads the active [`MarketplaceRulesSnapshot`](file:///home/src/wishenka/items/rules_config.py#L180-L188) lock-free from [`MarketplaceRulesManager`](file:///home/src/wishenka/items/rules_config.py#L212-L375) and filters query string parameters via `_is_tracking_param` while preserving non-tracking keys (e.g. product IDs, SKU parameters, variant queries).
  - By default (`DEFAULT_TRACKING_PREFIXES`, `DEFAULT_TRACKING_KEYS`, `DEFAULT_TRACKING_VALUE_RULES`):
    - Strips prefixes starting with `utm_` (e.g. `utm_source`, `utm_medium`, `utm_campaign`).
    - Strips share parameters matching `key="from"`, `match="contains"`, `values=("share",)` (e.g. `from=share_android`).
    - Strips 13 common affiliate and ad click identifiers: `targeturl`, `clid`, `src`, `promo`, `track`, `_ref`, `ref`, `fbclid`, `gclid`, `yclid`, `dclid`, `sub_id`, `_bqv_`.
  - Emits structured log event `marketplace_url_cleaned` recording removed parameter names without exposing sensitive query values.
- **Protocol [`MarketplaceRule`](file:///home/src/wishenka/items/marketplaces.py#L80-L93)** & **Base Class [`BaseMarketplaceRule`](file:///home/src/wishenka/items/marketplaces.py#L96-L116)**:
  - Runtime-checkable protocol specifying `domains: tuple[str, ...]`, `store_name: str`, `store_icon_url: str | None`, `matches(domain: str) -> bool`, and `clean_url(url: str) -> str`.
  - `BaseMarketplaceRule` strips `www.` and matches exact domains or subdomains (`domain.endswith("." + d)`).
  - `BaseMarketplaceRule.store_name_overrides_page: bool = False`. When a rule sets it to `True`,
    `derive_store_name` returns the rule's `store_name` even if the page supplies `og:site_name`
    or a brand (see section 5).
  - Optional hooks added for AliExpress (`WISHENKA-411`) and reused by Temu (`WISHENKA-412`). Every default keeps the previous
    behavior, so existing and externally configured rules are unaffected:
    - `strict_pricing: bool = False`: when `True`, the extractor empties price and currency
      together instead of guessing (see *AliExpress strict pricing* in section 5).
    - `requires_product_url: bool = False`: when `True`, `ItemPreviewService` requires the source
      link and the final (post-redirect) link to identify the same product (see section 6).
    - `strict_number_format: bool = False`: when `True`, ambiguous thousand/decimal formats (such
      as a single `.` or `,` followed by 3 digits with a non-zero integer part, or 4+ comma decimal
      digits) are dropped instead of parsed (`WISHENKA-413`).
    - `strict_offer_currencies: bool = False`: when `True`, all offers in structured data must
      agree on a single currency (`WISHENKA-413`).
    - `require_bound_offer: bool = False`: when `True`, extracted offer pricing must come from a
      complete, bounded JSON-LD `Product` / `Offer` tree whose `Offer.url` matches the fetched URL
      (and `ItemPreviewService` clears extracted price/currency if `target_url != response_url`
      after redirects; `WISHENKA-413`). In `HtmlMetadataExtractor.extract`, `strict_number_format`
      and `strict_offer_currencies` are currently enforced when `require_bound_offer=True` (see
      *Known limitations of Miravia support*).
    - `accepts_url(url: str) -> bool`: allows rules to reject an otherwise matching URL authority
      (such as hosts with ports or credentials). The default returns `True`.
    - `matches_host(host: str) -> bool`: checks the raw host as written, with `www.` kept.
      The default accepts every host unless `allowed_hosts` is set.
    - `product_identity(url: str) -> str | None`: returns a product identifier for the link. The
      default returns `None` (unsupported).
    - **Declarative host/domain flags & shared protected helpers (`WISHENKA-465`)**:
      - `exact_domain_match: bool = False`: when `True`, `matches(domain)` checks exact membership
        in `domains` (after stripping one leading `www.`) without subdomain fallback
        (`domain.endswith("." + d)`).
      - `allowed_hosts: frozenset[str] | None = None`: when set, `matches_host(host)` and
        `_parse_allowed_url()` restrict lowercased raw hosts to this set.
      - `_parse_allowed_url(url: str, *, parse_fn=urlsplit) -> SplitResult | ParseResult | None`:
        parses the stripped URL, validates the port (catching `ValueError` on malformed ports),
        rejects URLs with userinfo (`username` or `password`), and verifies `parts.hostname`
        against `allowed_hosts` when configured.
      - `_filter_variant_params(query, *, variant_keys, canonical_key=None, value_validator=None, dedup_as_removed=True, skip_once=None) -> tuple[list[tuple[str, str]], list[str]]`:
        filters parsed query tuples into retained variant parameters and removed key names. Supports
        both multi-key preservation (`canonical_key=None`, preserving `variant_keys` order;
        `dedup_as_removed` controls whether duplicate variant keys are counted as removed) and
        single-key canonicalization (`canonical_key` set, e.g. `"sku_id"`, with optional
        `value_validator` and `skip_once` to keep a non-variant parameter such as
        `("goods_id", pid)` out of `removed`).
      - `_log_url_cleaned(removed, *, url_domain: str, label: str | None = None) -> None`: emits
        the `marketplace_url_cleaned` `INFO` log with `removed_params_count` and `removed_keys`
        when `removed` is non-empty (using `label or self.store_name` in the log message).
    - **Single-pass `_identify` -> `clean_url` pattern (`WISHENKA-465`)**:
      - `AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`,
        `ZalandoRule`, `LegoRule`, `AppleRule`, and `CarrefourRule` all declare `exact_domain_match = True` and
        `allowed_hosts` (`_AMAZON_ES_HOSTS`, `_ALIEXPRESS_HOSTS`, `_TEMU_HOSTS`, `_MIRAVIA_HOSTS`,
        `_ELCORTEINGLES_HOSTS`, `_PCCOMPONENTES_HOSTS`, `_MEDIAMARKT_HOSTS`, `_DECATHLON_HOSTS`,
        `_IKEA_HOSTS`, `_ZARA_HOSTS`, `_ZALANDO_HOSTS`, `_LEGO_HOSTS`, `_APPLE_HOSTS`, `_CARREFOUR_HOSTS`).
      - `AmazonEsRule.clean_url` delegates authority/host validation, `th`/`psc` variant filtering
        (`dedup_as_removed=False`), and logging to `_parse_allowed_url`, `_filter_variant_params`,
        and `_log_url_cleaned`.
      - `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`,
        `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`, `ZalandoRule`, `LegoRule`,
        `AppleRule`, and `CarrefourRule` each implement a single-pass `_identify(url)` helper returning the parsed product
        identity together with the query/path state so both `product_identity(url)` and
        `clean_url(url)` perform one parse and validation pass (`AliExpressRule`, `TemuRule`,
        `ElCorteInglesRule`, `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`,
        `ZaraRule`, `ZalandoRule`, `LegoRule`, `AppleRule`, and `CarrefourRule` also use `_parse_allowed_url`,
        `_filter_variant_params`, and `_log_url_cleaned`; `ElCorteInglesRule`, `PcComponentesRule`,
        `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`, `ZalandoRule`, `LegoRule`,
        `AppleRule`, and `CarrefourRule` share `_parse_safe_path_url` for URL length, ASCII, scheme/port/params, and
        path-segment safety validation; `MiraviaRule` uses `_log_url_cleaned` and still shares
        `_temu_slug_is_safe` with `TemuRule`, tracked for renaming in `WISHENKA-471`).
    - The service reads these through `isinstance(rule, BaseMarketplaceRule)`, so a rule object
      that is not a `BaseMarketplaceRule` subclass never triggers the product-link checks.
- **Configured & Standard Marketplace Rules**:
  - [`ConfiguredMarketplaceRule`](file:///home/src/wishenka/items/marketplaces.py#L119-L140): `BaseMarketplaceRule` subclass constructed from external config entries via `ConfiguredMarketplaceRule.from_config(config)`.
  - Built-in default rule classes (preserved for backward compatibility and default snapshot):
    - [`OzonRule`](file:///home/src/wishenka/items/marketplaces.py#L143-L148): `("ozon.ru", "ozon.by", "ozon.kz")`, `"Ozon"`.
    - [`WildberriesRule`](file:///home/src/wishenka/items/marketplaces.py#L151-L156): `("wildberries.ru", "wb.ru")`, `"Wildberries"`.
    - [`YandexMarketRule`](file:///home/src/wishenka/items/marketplaces.py#L159-L164): `("market.yandex.ru", "yandex.ru")`, `"Яндекс Маркет"`.
    - [`AvitoRule`](file:///home/src/wishenka/items/marketplaces.py#L167-L172): `("avito.ru", "m.avito.ru", "avito.st")`, `"Авито"`.
    - [`MegamarketRule`](file:///home/src/wishenka/items/marketplaces.py#L175-L180): `("megamarket.ru", "sbermegamarket.ru")`, `"Мегамаркет"`.
  - **Amazon.es (`AmazonEsRule`, `WISHENKA-410`)**: `("amazon.es",)`, store name `"Amazon"`,
    `store_name_overrides_page = True`. It is not part of `_DEFAULT_RULES` (see *Always-on
    built-in rules* below).
    - **Matching**: `matches` accepts only `amazon.es` and `www.amazon.es` (case-insensitive).
      Subdomains such as `m.amazon.es` or `smile.amazon.es` and other Amazon domains
      (`amazon.fr`, `amazon.com`, `amazon.co.uk`, ...) do not match and keep the generic cleanup.
    - **Canonical form**: a product link is reduced to `https://www.amazon.es/dp/<ASIN>`
      (scheme forced to `https`, host forced to `www.amazon.es`, fragment dropped). The ASIN is
      the 10 alphanumeric characters after `/dp/` or `/gp/product/`, optionally preceded by a
      slug segment (`/<slug>/dp/<ASIN>`). A trailing path (for example `/ref=...`) is dropped.
      The ASIN keeps the case it had in the link.
    - **Variant parameters**: only `th` and `psc` survive. Keys are matched case-insensitively,
      the first occurrence of each key wins, blank values are kept, and the output order is
      always `th` then `psc` (for example `?psc=1&th=1` becomes `?th=1&psc=1`), each
      independent of the other. Every other parameter (`tag`, `ref`, `smid`, `utm_*`, ...)
      is dropped. When anything is dropped, `marketplace_url_cleaned` is logged with
      `url_domain="amazon.es"` and the removed key names only.
    - **Generic fallback**: a link on `amazon.es` / `www.amazon.es` without a recognizable
      product path (no `/dp/` or `/gp/product/` plus ASIN), a link with credentials in the
      authority, or a link with a malformed port is cleaned by the generic cleaner
      (tracking parameters only), not canonicalized.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **AliExpress (`AliExpressRule`, `WISHENKA-411`)**: `("aliexpress.com", "ru.aliexpress.com",
    "aliexpress.ru")`, store name `"AliExpress"`, `store_name_overrides_page = True`,
    `strict_pricing = True`, `requires_product_url = True`. Like Amazon.es it is not part of
    `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly five)**: `aliexpress.com`, `www.aliexpress.com`, `ru.aliexpress.com`,
      `aliexpress.ru`, `www.aliexpress.ru` (case-insensitive). `matches` accepts the three listed
      domains with an optional single `www.`; `matches_host` accepts only the five raw hosts. Any
      other subdomain (`m.`, `a.`, `es.`, `fr.`, `login.`, `www.ru.`, ...) and any other TLD do not
      match, so those links keep their old behavior, including the `KNOWN_STORES` store name
      `AliExpress` for `aliexpress.com` / `aliexpress.ru` and their subdomains.
    - **Product link**: `product_identity` returns the numeric product id for the path forms
      `/item/<id>.html`, `/item/<slug>/<id>.html` and `/i/<id>.html` (optional trailing slash,
      case-insensitive, id of 8 to 20 digits). It returns `None` for any other path, a host
      outside the five, credentials in the authority, or a malformed port.
    - **Canonical form**: a product link is reduced to
      `https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]` (scheme forced to `https`, host
      forced to `www.aliexpress.com`, slug, port and fragment dropped). Links on `ru.aliexpress.com`,
      `aliexpress.ru` and `www.aliexpress.ru` are canonicalized to the `.com` host, so the
      canonical string is both the stored link and the URL that is fetched: an `aliexpress.ru`
      link is fetched on `.com` (see *Known limitations of AliExpress support*).
    - **Variant parameter**: only `sku_id` (or `skuId`, key matched case-insensitively) with a
      numeric value of 1 to 20 digits survives, and is written as `sku_id`. The first valid
      occurrence wins. Every other parameter (`spm`, `utm_*`, `skuAttr`, a non-numeric `sku_id`,
      a repeated `sku_id`, ...) is dropped. When anything is dropped, `marketplace_url_cleaned` is
      logged with `url_domain="aliexpress"` (a constant label, not the host), the removed count and
      the removed key names only.
    - **Generic fallback**: a link on one of the five hosts that is not a product link (home page,
      search, a path without a valid id), a link with credentials, or a link with a malformed
      port is cleaned by the generic cleaner (tracking parameters only), not canonicalized. On the
      preview path such a link never reaches the network (`not_a_product_link`, see section 6).
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Temu (`TemuRule`, `WISHENKA-412`)**: `("temu.com",)`, store name `"Temu"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`. It
    sets the same four hooks as AliExpress (`strict_pricing`, `requires_product_url`,
    `matches_host`, `product_identity`), so strict pricing and the product-link checks are
    described in sections 5 and 6 and are not repeated here. Like the other two it is not part of
    `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `temu.com` and `www.temu.com` (case-insensitive). `matches_host`
      checks the raw host, so `www.www.temu.com`, `www.m.temu.com`, `m.temu.com`, any other
      subdomain, a trailing-dot host and other TLDs are out of scope: `get_rule` returns `None`
      for them and their behavior is unchanged (generic cleaning; no rule, so the store name is
      never `Temu`: it is whatever `derive_store_name` gives, i.e. the host after ONE leading
      `www.` is stripped by `extract_domain`, because `KNOWN_STORES` has no Temu entry).
      Measured on `https://<host>/x`: `m.temu.com` gives `m.temu.com`, `www.m.temu.com` gives
      `m.temu.com`, `www.www.temu.com` gives `www.temu.com` (it looks like the in-scope host
      name but is not Temu) and `temu.com.` gives `temu.com.`. `matches` strips one `www.` and compares with `temu.com`, which is why the
      raw-host check is needed (see *Raw-host check* below).
    - **Accepted inputs**: the path must be `/[<locale>/]<slug>-g-<id>.html` (optional trailing
      slash) or `[/<locale>]/goods.html?goods_id=<id>`, where `<id>` is 8 to 20 ASCII digits and
      `<locale>` is one optional segment shaped `xx` or `xx-yy` / `xx-yyy` (letters, for example
      `fr/` or `pt-br/`). The path patterns are case-insensitive. Digits are matched as
      `[0-9]` and the id, the `goods_id` value and the `sku_id` value with `fullmatch`; path
      patterns end with `\Z`. Non-ASCII digits (Arabic-Indic, fullwidth) and a trailing newline
      (`%0A`) are therefore not product links. Credentials in the authority and a malformed port
      make the link a non-product link as well.
    - **Product link**: `product_identity` returns the numeric id for both forms and `None` for
      anything else (including an unsafe slug). It is id-based: two links with different slugs but
      the same id have the same identity.
    - **Canonical forms (as implemented)**:
      - Slug form: `https://www.temu.com/<slug>-g-<id>.html[?sku_id=<n>]`. The user's own slug is
        kept (the slug may be empty, giving `/-g-<id>.html` only when the user wrote it). The
        locale segment, fragment, port, `;params`, trailing slash and every query parameter except
        a numeric `sku_id` / `skuId` are dropped. The scheme is forced to `https` and the host to
        `www.temu.com`; `-g-` and `.html` are written in lowercase.
      - Query form: `https://www.temu.com/goods.html?goods_id=<id>[&sku_id=<n>]`. It is kept as a
        `goods.html` link (it is not folded into a `-g-` path); the locale segment is dropped.
      - Different slugs for one id do **not** collapse into one canonical string (accepted; see
        *Known limitations of Temu support*).
    - **Variant parameter**: `sku_id` (or `skuId`, key matched case-insensitively) with 1 to 20
      ASCII digits survives and is written as `sku_id`; the first valid occurrence wins. Every
      other parameter (`spm`, `utm_*`, a non-numeric or repeated `sku_id`, a second `goods_id`,
      ...) is dropped. In the slug form a `goods_id` in the query is dropped too. In the query
      form the `goods_id` equal to the identified id is kept and is not counted as removed.
    - **Safe-slug rule (`_temu_slug_is_safe`)**: because the slug is copied into a link that is
      stored and fetched, it must match `[A-Za-z0-9_.~%-]{0,200}` (length bound 200), must not
      contain `..`, and every `%` must start a valid `%XX` escape. Escaped bytes must form valid
      UTF-8, and an escaped ASCII byte must be an unreserved character, so controls, space,
      `/`, backslash, an escaped `%` and other specials are rejected. An unsafe slug makes the
      link **not a product link**: `product_identity` returns `None`, `clean_url` falls back to
      the generic cleaner (tracking parameters only) and, on the preview path, the link never
      reaches the network (`not_a_product_link`).
    - **Generic fallback**: a link on one of the two hosts that is not a product link (home page,
      search, other path shapes, a short id, an unsafe slug, a locale outside the accepted
      shapes), a link with credentials or a link with a malformed port is cleaned by the generic
      cleaner, not canonicalized.
    - **Logging**: when something is dropped, `marketplace_url_cleaned` is logged with
      `url_domain="temu"` (a constant label, not the host), the removed count and the removed key
      names only. The kept `goods_id` is not listed as removed.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Miravia (`MiraviaRule`, `WISHENKA-413`)**: `("miravia.es",)`, store name `"Miravia"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `strict_number_format = True`,
    `strict_offer_currencies = True`, `require_bound_offer = True`, `requires_product_url = True`.
    Like the other built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in
    rules* below).
    - **Hosts (exactly two)**: `miravia.es` and `www.miravia.es` (case-insensitive), with no port
      and no credentials (`accepts_url` and `matches_host` both check `_MIRAVIA_HOSTS`). Any other
      subdomain (such as `m.miravia.es`), trailing-dot host, other TLD, or URL with a port or
      credentials is out of scope and keeps generic behavior.
    - **Accepted inputs & path/variant handling**:
      - Raw URL length must be `<= 4096` and contain only printable ASCII (`[\x21-\x7e]+`); scheme
        must be `http` or `https`.
      - Path must have 1 to 3 segments (for example `/<slug>-i<id>[-s<sku>].html`,
        `/<locale>/<slug>-i<id>[-s<sku>].html`, or `/<locale>/p/<slug>-i<id>[-s<sku>].html`), where
        every segment is non-empty, passes `_temu_slug_is_safe`, and has no `..` or `.` after
        percent-decoding.
      - Final segment must match `(?:[A-Za-z0-9_.~%-]*-)?i([0-9]{6,20})(?:-s([0-9]{1,20}))?\.html`
        (product id of 6 to 20 ASCII digits, optional `-s<sku>` variant id of 1 to 20 ASCII
        digits).
    - **URL normalization & denylist rules**:
      - Minimal denylist: strips only `utm_*` (prefix match on `unquote_plus(key).lower()`),
        `gclid`, and `fbclid`.
      - Retained query segments must match `[A-Za-z0-9_.~%+:,=@/-]{1,512}` without malformed or
        control percent-escapes (`_MIRAVIA_BAD_ESCAPE`) and total retained query length `<= 2048`;
        otherwise `product_identity` returns `None` and `clean_url` returns the URL unchanged.
      - Preserves scheme (`http` / `https`), lowercased host (`miravia.es` or `www.miravia.es`),
        original path/locale/slug, retained query parameters in order, and fragment.
    - **Product identity**: `product_identity` returns
      `repr((product_id, sku_id, tuple(kept_query), fragment))` and `None` for any non-matching
      or invalid URL. Variant `-s<sku>`, retained query parameters, and fragment are therefore part
      of product identity.
    - **Logging**: when denylisted parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="miravia"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already cleaned link returns it unchanged.
  - **El Corte Inglés (`ElCorteInglesRule`, `WISHENKA-414`)**: `("elcorteingles.es",)`, store name
    `"El Corte Inglés"`, `store_name_overrides_page = True`, `strict_pricing = True`,
    `requires_product_url = True`, `exact_domain_match = True`,
    `allowed_hosts = frozenset({"elcorteingles.es", "www.elcorteingles.es"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `elcorteingles.es` and `www.elcorteingles.es` (case-insensitive),
      with no port and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (such as `m.elcorteingles.es` or
      `www.www.elcorteingles.es`), trailing-dot host, other TLD, or URL with a port or credentials
      is out of scope and keeps generic behavior.
    - **Accepted inputs & path validation**:
      - Raw URL length must be `<= 4096` and contain only printable ASCII (`[\x21-\x7e]+`); scheme
        must be `http` or `https`, with no port and no `;params`.
      - Path must start with `/`, must not be `/`, must not match `_ELCORTEINGLES_BAD_PATH_RE`
        (backslashes, malformed `%`-escapes, or encoded control characters), and every segment must
        be non-empty and free of `..`, `.`, `/`, and `\` after `unquote_to_bytes`.
      - Final segment must match one of three product path shapes:
        - **Retail**: `^A(?P<id>[0-9]{6,20})(?:-[A-Za-z0-9_.~%-]+)?\Z` (identity `A<id>`).
        - **Marketplace**: `^MP_(?P<id>[A-Za-z0-9_]{4,40})(?:-[A-Za-z0-9_.~%-]+)?\Z` (identity
          `MP_<id>`).
        - **Supermarket**: `^(?P<id>[0-9]{8,20})(?:-[A-Za-z0-9_.~%-]+)?\Z` when the first path
          segment is `supermercado` (case-insensitive; identity `SM:<id>`).
    - **Variant/seller allowlist & canonicalization**:
      - Only allowlisted keys (`_ELCORTEINGLES_VARIANT_KEYS`: `seller`, `color`, `talla`, `size`,
        `sku`, `sku_id`, `variant`, `offer`, matched case-insensitively) whose values match
        `[A-Za-z0-9_.-]{1,64}` (`_ELCORTEINGLES_VARIANT_VAL_RE`) survive; duplicate keys are
        deduplicated (`dedup_as_removed=True`) and all other parameters (`utm_*`, `gclid`,
        `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.elcorteingles.es<normalized_path>[?<kept>]` (scheme forced to `https`, host
        forced to `www.elcorteingles.es`, fragment dropped).
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `elcorteingles.es` / `www.elcorteingles.es` without a
      recognized product path, with credentials, or with a malformed port falls back to
      `super().clean_url(url)` and degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="elcorteingles"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **PcComponentes (`PcComponentesRule`, `WISHENKA-415`)**: `("pccomponentes.com",)`, store name
    `"PcComponentes"`, `store_name_overrides_page = True`, `strict_pricing = True`,
    `requires_product_url = True`, `exact_domain_match = True`,
    `allowed_hosts = _PCCOMPONENTES_HOSTS = frozenset({"pccomponentes.com", "www.pccomponentes.com"})`.
    Like the other built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in
    rules* below).
    - **Hosts (exactly two)**: `pccomponentes.com` and `www.pccomponentes.com` (case-insensitive),
      with no port and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain, trailing-dot host, other TLD,
      or URL with a port or credentials is out of scope and keeps generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Both `ElCorteInglesRule` and `PcComponentesRule` validate URLs through the shared
        `_parse_safe_path_url(rule, url)` helper: raw URL length must be `<= 4096` and contain only
        printable ASCII (`[\x21-\x7e]+`); scheme must be `http` or `https`, with no port and no
        `;params`; path must start with `/`, must not be `/`, must not match `_BAD_PATH_RE`
        (backslashes, malformed `%`-escapes, or encoded control characters), and every segment must
        be non-empty and free of `..`, `.`, `/`, and `\` after `unquote_to_bytes`.
      - Recognized path shapes:
        - **Product slugs** (single path segment): matches `_PCCOMPONENTES_SLUG_RE`
          (`^[A-Za-z0-9]+(?:-[A-Za-z0-9]+){2,}\Z`, i.e., `>= 2` hyphens, alphanumeric segments,
          no dots) and `slug.lower()` is not in `_PCCOMPONENTES_NON_PRODUCT_SLUGS` (identity
          `slug:<slug.lower()>`).
        - **Configurator** (`/configurador/<id>`): two path segments with `segments[0].lower() ==
          "configurador"` and `segments[1]` matching `_PCCOMPONENTES_CONFIG_ID_RE`
          (`^(?P<id>[A-Za-z0-9_-]{4,64})\Z`; identity `cfg:<id>`).
    - **Variant/offer/configurator allowlist & canonicalization**:
      - Only allowlisted keys (`_PCCOMPONENTES_VARIANT_KEYS`: `offer`, `offer_id`, `seller`,
        `seller_id`, `variant`, `sku`, `sku_id`, `color`, `size`, `talla`, `config`, `id`, matched
        case-insensitively) whose values match `[A-Za-z0-9_.-]{1,64}`
        (`_PCCOMPONENTES_VARIANT_VAL_RE`) survive; duplicate keys are deduplicated
        (`dedup_as_removed=True`) and all other parameters (`utm_*`, `gclid`, `fbclid`, etc.) are
        stripped.
      - Canonicalizes in-scope product links to
        `https://www.pccomponentes.com<normalized_path>[?<kept>]` (scheme forced to `https`, host
        forced to `www.pccomponentes.com`, fragment dropped).
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `pccomponentes.com` / `www.pccomponentes.com` without a
      recognized product path, with credentials, or with a malformed port falls back to
      `super().clean_url(url)` and degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="pccomponentes"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **MediaMarkt (`MediaMarktRule`, `WISHENKA-416`)**: `("mediamarkt.es",)`, store name
    `"MediaMarkt"`, `store_name_overrides_page = True`, `strict_pricing = True`,
    `requires_product_url = True`, `exact_domain_match = True`,
    `allowed_hosts = _MEDIAMARKT_HOSTS = frozenset({"mediamarkt.es", "www.mediamarkt.es"})`.
    Like the other built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in
    rules* below).
    - **Hosts (exactly two)**: `mediamarkt.es` and `www.mediamarkt.es` (case-insensitive),
      with no port and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain, trailing-dot host, other TLD,
      or URL with a port or credentials is out of scope and keeps generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule` and
        `PcComponentesRule`) and rejects `trailing_slash`.
      - Recognized path shapes: `/es/product/<slug>-<id>.html` (3 segments, `segments[0].lower() == "es"`
        and `segments[1].lower() == "product"`) and `/product/<slug>-<id>.html` (2 segments,
        `segments[0].lower() == "product"`), where the final segment matches
        `_MEDIAMARKT_PRODUCT_RE` (`^(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[0-9]{5,20})\.html\Z`; trailing
        slash rejected; identity `mm:<id>`).
    - **Mirakl offer/variant allowlist & canonicalization**:
      - Only allowlisted keys (`_MEDIAMARKT_VARIANT_KEYS`: `offerId`, `offer_id`, `offer`,
        `sellerId`, `seller_id`, `seller`, `sku`, `sku_id`, `model`, `variant`, `color`, `size`,
        `capacity`, `id`, matched case-insensitively in `_MEDIAMARKT_VARIANT_KEYS` declaration order)
        whose values match `_MEDIAMARKT_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) survive; duplicate
        keys are deduplicated (`dedup_as_removed=True`) and all other parameters (`utm_*`, `gclid`,
        `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.mediamarkt.es<normalized_path>[?<kept>]` (scheme forced to `https`, host
        forced to `www.mediamarkt.es`, fragment dropped).
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `mediamarkt.es` / `www.mediamarkt.es` without a recognized
      product path (including trailing-slash paths), with credentials, or with a malformed port
      falls back to `super().clean_url(url)` and degrades with `not_a_product_link` before network
      I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="mediamarkt"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Decathlon (`DecathlonRule`, `WISHENKA-417`, `WISHENKA-483`)**: `("decathlon.es",)`, store name
    `"Decathlon"`, `store_name_overrides_page = True`, `strict_pricing = True`,
    `requires_product_url = True`, `exact_domain_match = True`,
    `allowed_hosts = _DECATHLON_HOSTS = frozenset({"decathlon.es", "www.decathlon.es"})`. Like the
    other built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `decathlon.es` and `www.decathlon.es` (case-insensitive), with no
      port and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (including `m.decathlon.es`),
      trailing-dot host, other TLD, or URL with a port or credentials is out of scope and keeps
      generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, and `MediaMarktRule`) and rejects `trailing_slash`.
      - Recognized path shapes (extracted via `DecathlonRule._extract_pid` after `/es/p` or `/p`
        prefix; `<slug>` matches `_DECATHLON_SLUG_RE` `[A-Za-z0-9_.~%-]+`; trailing slash rejected):
        - **Legacy `R-p-<id>` format**: `/es/p/<slug>/_/R-p-<id>` (3 tail segments, `tail[1] == "_"`)
          and `/p/<slug>/_/R-p-<id>`, where `tail[2]` matches `_DECATHLON_PRODUCT_RE`
          (`R-p-(?P<id>[A-Za-z0-9_-]{4,32})`), producing identity `dec:<id>`.
        - **New numeric `<id>` format (`WISHENKA-483`)**: `/es/p/<slug>/<id>`, `/p/<slug>/<id>`
          (2 tail segments, identity `dec:<id>`), and `/es/p/<slug>/<id>/c<variant>`,
          `/p/<slug>/<id>/c<variant>` (3 tail segments), where `tail[1]` matches
          `_DECATHLON_NEW_ID_RE` (`(?P<id>\d{4,16})`) and optional `tail[2]` matches
          `_DECATHLON_NEW_VARIANT_RE` (`[cC](?P<variant>\d{1,8})`), producing identity
          `dec:<id>:c<variant>` with lowercase `:c<variant>`.
    - **Variant/model/offer allowlist & canonicalization**:
      - Only allowlisted keys (`_DECATHLON_VARIANT_KEYS`: `mc`, `c`, `talla`, `size`, `color`,
        `variant`, `sku`, `sku_id`, `offer`, `offer_id`, `seller`, `seller_id`, `id`, matched
        case-insensitively in `_DECATHLON_VARIANT_KEYS` declaration order) whose values match
        `_DECATHLON_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) survive; duplicate keys are
        deduplicated (`dedup_as_removed=True`) and all other parameters (`utm_*`, `gclid`,
        `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.decathlon.es<normalized_path>[?<kept>]` (scheme forced to `https`, host
        forced to `www.decathlon.es`, fragment dropped).
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid` (`dec:<id>` or `dec:<id>:c<variant>` with
      lowercase `:c<variant>` for redirect anti-substitution), and `None` for any non-matching or
      invalid URL.
    - **Generic fallback**: a link on `decathlon.es` / `www.decathlon.es` without a recognized
      product path (including trailing-slash paths), with credentials, or with a malformed port
      falls back to `super().clean_url(url)` and degrades with `not_a_product_link` before network
      I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="decathlon"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **IKEA (`IkeaRule`, `WISHENKA-418`)**: `("ikea.com",)`, store name `"IKEA"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`,
    `exact_domain_match = True`,
    `allowed_hosts = _IKEA_HOSTS = frozenset({"ikea.com", "www.ikea.com"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `ikea.com` and `www.ikea.com` (case-insensitive), with no port and
      no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (including `m.ikea.com`),
      trailing-dot host, other TLD, or URL with a port or credentials is out of scope and keeps
      generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, and `DecathlonRule`), accepting both with and without
        a trailing slash.
      - Recognized path shape: `/es/es/p/<slug>-<article_id>/` (4 segments where
        `segments[0].lower() == "es"`, `segments[1].lower() == "es"`,
        `segments[2].lower() == "p"`, and `segments[3]` matches `_IKEA_PRODUCT_RE`
        `(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[sS]?\d{8})`). Other locales (`/fr/fr/p/...`,
        `/es/en/p/...`) and non-product paths (`/es/es/cat/...`, `/es/es/search/...`) are not
        matched; identity is `ikea:<article_id>` (lowercased, e.g. `ikea:00263850` or
        `ikea:s89485672`).
    - **Variant/article/offer allowlist & canonicalization**:
      - Only allowlisted keys (`_IKEA_VARIANT_KEYS`: `variant`, `color`, `colour`, `size`, `talla`,
        `sku`, `sku_id`, `article`, `offer`, `offer_id`, `id`, matched case-insensitively in
        `_IKEA_VARIANT_KEYS` declaration order) whose values match `_IKEA_VARIANT_VAL_RE`
        (`[A-Za-z0-9_. -]{1,64}`) survive; duplicate keys are deduplicated (`dedup_as_removed=True`)
        and all other parameters (`utm_*`, `gclid`, `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.ikea.com/es/es/p/<segment>/[?<kept>]` (scheme forced to `https`, host forced
        to `www.ikea.com`, trailing slash ensured, fragment dropped).
    - **Short-link redirects (`ingka.page.link`)**: `ingka.page.link` is not added to `IkeaRule`;
      `ItemPreviewService` treats it as an external URL (`source_id is None`), fetches it through
      the SSRF-safe fetcher, follows HTTP redirects to `https://www.ikea.com/es/es/p/...`, and
      derives `store_name="IKEA"` from the final URL.
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `ikea.com` / `www.ikea.com` without a recognized product
      path, with credentials, or with a malformed port falls back to `super().clean_url(url)` and
      degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="ikea"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Zara (`ZaraRule`, `WISHENKA-419`)**: `("zara.com",)`, store name `"Zara"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`,
    `exact_domain_match = True`,
    `allowed_hosts = _ZARA_HOSTS = frozenset({"zara.com", "www.zara.com"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `zara.com` and `www.zara.com` (case-insensitive), with no port and
      no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (including `m.zara.com`),
      trailing-dot host, other TLD, or URL with a port or credentials is out of scope and keeps
      generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, and `IkeaRule`), rejecting trailing
        slashes (`if trailing_slash: return None`).
      - Recognized path shape: `/es/<lang>/<slug>-p<id>.html` (or `/es/<lang>/p<id>.html`,
        3 segments where `segments[0].lower() == "es"`, `segments[1].lower() in _ZARA_ES_LANGS`
        (`es`, `en`, `ca`, `gl`, `eu`), and `segments[2]` matches `_ZARA_PRODUCT_RE`
        `(?:[A-Za-z0-9_.~%-]+-)?p(?P<id>[0-9]{6,12})\.html`). Other locales (`/fr/fr/...`,
        `/us/en/...`) and non-product paths (`/es/es/woman-...`, `/es/es/share/...`) are not
        matched; identity is `zara:<id>` (e.g. `zara:01234567`).
    - **Variant allowlist & canonicalization**:
      - Only allowlisted keys (`_ZARA_VARIANT_KEYS`: `v1`, `variant`, `color`, `colour`, `size`,
        `talla`, `sku`, `sku_id`, matched case-insensitively in `_ZARA_VARIANT_KEYS` declaration
        order) whose values match `_ZARA_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) survive;
        duplicate keys are deduplicated (`dedup_as_removed=True`) and all other parameters
        (`v2`, `utm_*`, `gclid`, `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.zara.com/es/<lang>/<segment>[?<kept>]` (scheme forced to `https`, host forced
        to `www.zara.com`, `<lang>` lowercased, fragment dropped).
    - **Short-link redirects (`go.zara`)**: `go.zara` is not added to `ZaraRule`;
      `ItemPreviewService` treats it as an external URL (`source_id is None`), fetches it through
      the SSRF-safe fetcher, follows HTTP redirects to
      `https://www.zara.com/es/<lang>/...-p<id>.html`, and derives `store_name="Zara"` from the
      final URL. Same-domain `/share/...` links without `/es/<lang>/...-p<id>.html` are rejected
      by `ZaraRule` as `not_a_product_link` before network I/O.
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `zara.com` / `www.zara.com` without a recognized product
      path, with a trailing slash, with credentials, or with a malformed port falls back to
      `super().clean_url(url)` and degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="zara"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Zalando (`ZalandoRule`, `WISHENKA-420`)**: `("zalando.es",)`, store name `"Zalando"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`,
    `exact_domain_match = True`,
    `allowed_hosts = _ZALANDO_HOSTS = frozenset({"zalando.es", "www.zalando.es"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `zalando.es` and `www.zalando.es` (case-insensitive), with no port
      and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (including `m.zalando.es`,
      `static.ztat.net`), trailing-dot host, other regional TLD (`zalando.de`, `zalando.fr`,
      `zalando.co.uk`, `zalando.it`), or URL with a port or credentials is out of scope and keeps
      generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, and `ZaraRule`),
        rejecting trailing slashes and multi-segment paths (`if trailing_slash or len(segments) != 1: return None`).
      - Recognized path shape: `/<slug>-<sku>.html` or `/<sku>.html`, where `segments[0]` matches
        `_ZALANDO_PRODUCT_RE`
        `(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{6,12}-(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{2,4})\.html`
        (requiring at least one digit in both `<config>` and `<color>` parts of `<sku>`).
        Category/editorial paths (`/ropa-hombre/`, `/outfits/...`) are not matched; identity is
        `zalando:<sku>` lowercased (e.g. `zalando:ni112o0bt-a11`).
    - **Variant allowlist & canonicalization**:
      - Only allowlisted keys (`_ZALANDO_VARIANT_KEYS`: `size`, `talla`, `color`, `colour`,
        `variant`, `sku`, `offer`, `offer_id`, matched case-insensitively in
        `_ZALANDO_VARIANT_KEYS` declaration order) whose values match `_ZALANDO_VARIANT_VAL_RE`
        (`[A-Za-z0-9_. -]{1,64}`) survive; duplicate keys are deduplicated (`dedup_as_removed=True`)
        and all other parameters (`wmc`, `opc`, `utm_*`, `gclid`, `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.zalando.es/<segment>[?<kept>]` (scheme forced to `https`, host forced to
        `www.zalando.es`, fragment dropped).
    - **Short-link redirects (`zln.do`)**: `zln.do` is not added to `ZalandoRule`;
      `ItemPreviewService` treats it as an external URL (`source_id is None`), fetches it through
      the SSRF-safe fetcher, follows HTTP redirects to `https://www.zalando.es/<segment>`, and
      derives `store_name="Zalando"` from the final URL.
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `zalando.es` / `www.zalando.es` without a recognized product
      path, with a trailing slash, with credentials, or with a malformed port falls back to
      `super().clean_url(url)` and degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="zalando"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **LEGO (`LegoRule`, `WISHENKA-423`)**: `("lego.com",)`, store name `"LEGO"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`,
    `exact_domain_match = True`,
    `allowed_hosts = _LEGO_HOSTS = frozenset({"lego.com", "www.lego.com"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `lego.com` and `www.lego.com` (case-insensitive), with no port
      and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (including `shop.lego.com`,
      `ideas.lego.com`, `education.lego.com`), trailing-dot host, other regional TLD, or URL with
      a port or credentials is out of scope and keeps generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`, and
        `ZalandoRule`), normalizing optional trailing slashes to no trailing slash.
      - Requires `len(segments) == 3`, `segments[0].lower() == "es-es"`, and
        `segments[1].lower() == "product"`.
      - Recognized path shapes: `/es-es/product/<slug>-<set_number>` and
        `/es-es/product/<set_number>` (with optional trailing slash), where `segments[2]` matches
        `_LEGO_PRODUCT_RE`
        `(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{4,8})`
        (requiring at least one digit in the 4–8 character alphanumeric `<set_number>`).
        Other locales (`/en-us/product/...`, `/fr-fr/product/...`), category/theme paths, or
        non-product pages are not matched; identity is `lego:<set_number>` lowercased (e.g.
        `lego:10316`).
    - **Variant allowlist & canonicalization**:
      - Only allowlisted keys (`_LEGO_VARIANT_KEYS`: `variant`, `sku`, `id`, `offer`, `offer_id`,
        `color`, `colour`, matched case-insensitively in `_LEGO_VARIANT_KEYS` declaration order)
        whose values match `_LEGO_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) survive; duplicate keys
        are deduplicated (`dedup_as_removed=True`) and all other parameters (`icmp`, `utm_*`,
        `gclid`, `fbclid`, etc.) are stripped.
      - Canonicalizes in-scope product links to
        `https://www.lego.com/es-es/product/<segment>[?<kept>]` (scheme forced to `https`, host
        forced to `www.lego.com`, trailing slash and fragment dropped).
    - **Short-link redirects (`lego.build`)**: `lego.build` is not added to `LegoRule`;
      `ItemPreviewService` treats it as an external URL (`source_id is None`), fetches it through
      the SSRF-safe fetcher, follows HTTP redirects to
      `https://www.lego.com/es-es/product/<segment>`, and derives `store_name="LEGO"` from the
      final URL.
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `lego.com` / `www.lego.com` without a recognized
      `/es-es/product/...` path, with credentials, or with a malformed port falls back to
      `super().clean_url(url)` and degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="lego"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Apple (`AppleRule`, `WISHENKA-424`)**: `("apple.com",)`, store name `"Apple"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`,
    `exact_domain_match = True`,
    `allowed_hosts = _APPLE_HOSTS = frozenset({"apple.com", "www.apple.com"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `apple.com` and `www.apple.com` (case-insensitive), with no port
      and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any other subdomain (including `store.apple.com`,
      `apps.apple.com`, `support.apple.com`, `developer.apple.com`), trailing-dot host, other
      regional TLD, or URL with a port or credentials is out of scope and keeps generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`, `ZalandoRule`,
        and `LegoRule`), normalizing optional trailing slashes to no trailing slash.
      - Requires `len(segments) >= 4`, `segments[0].lower() == "es"`, and
        `segments[1].lower() == "shop"`.
      - Recognized product path shapes: `/es/shop/product/<part>[/<rev>][/<slug>]` (with optional
        trailing slash), where `<part>` matches `_APPLE_PART_RE`
        `(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9_-]{4,16}` (4–16 characters with at least one digit),
        optional `<rev>` matches `_APPLE_PART_REV_RE` `[A-Za-z0-9]{1,3}`, and optional `<slug>`
        matches `_APPLE_SLUG_RE` `[A-Za-z0-9._~%,-]{1,160}`. Identity is
        `apple:product:<part>` or `apple:product:<part>/<rev>` lowercased (e.g.
        `apple:product:mtjv3zm/a`).
      - Recognized configurator path shapes: `/es/shop/buy-<family>/<model>[/<config>]` (with
        optional trailing slash), where `buy-<family>` matches `_APPLE_BUY_FAMILY_RE`
        `buy-[a-z0-9-]{2,32}` and `<model>` / optional `<config>` match `_APPLE_SLUG_RE`
        `[A-Za-z0-9._~%,-]{1,160}`. Identity is `apple:<section>:<model>` or
        `apple:<section>:<model>/<config>` lowercased (e.g. `apple:buy-iphone:iphone-16-pro`).
      - Category/hub pages (`/`, `/es`, `/es/shop`, `/es/shop/buy-iphone`, `/es/shop/bag`,
        `/es/shop/checkout`), other locales (`/us/shop/...`, `/shop/product/...`), and other
        non-product paths are not matched.
    - **Variant allowlist & canonicalization**:
      - Only allowlisted keys (`_APPLE_VARIANT_KEYS`: `product`, `step`, `option`, `part`, `sku`,
        `variant`, `model`, `color`, `colour`, `finish`, `storage`, `capacity`, `memory`, `size`,
        `connectivity`, `case`, `band`, matched case-insensitively in `_APPLE_VARIANT_KEYS`
        declaration order) whose values match `_APPLE_VARIANT_VAL_RE` (`[A-Za-z0-9_.,/+ -]{1,96}`)
        survive; duplicate keys are deduplicated (`dedup_as_removed=True`) and all other parameters
        (`utm_*`, `gclid`, `fbclid`, `cid`, `aosid`, `afid`, `ref`, etc.) are stripped.
      - Canonicalizes in-scope product links to `https://www.apple.com/es/shop/...[?<kept>]`
        (scheme forced to `https`, host forced to `www.apple.com`, trailing slash and fragment
        dropped).
    - **Short-link redirects (`apple.co`)**: `apple.co` is not added to `AppleRule`;
      `ItemPreviewService` treats it as an external URL (`source_id is None`), fetches it through
      the SSRF-safe fetcher, follows HTTP redirects to
      `https://www.apple.com/es/shop/...`, and derives `store_name="Apple"` from the final URL.
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `apple.com` / `www.apple.com` without a recognized
      `/es/shop/product/...` or `/es/shop/buy-<family>/...` path, with credentials, or with a
      malformed port falls back to `super().clean_url(url)` and degrades with `not_a_product_link`
      before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="apple"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
  - **Carrefour (`CarrefourRule`, `WISHENKA-425`)**: `("carrefour.es",)`, store name `"Carrefour"`,
    `store_name_overrides_page = True`, `strict_pricing = True`, `requires_product_url = True`,
    `exact_domain_match = True`,
    `allowed_hosts = _CARREFOUR_HOSTS = frozenset({"carrefour.es", "www.carrefour.es"})`. Like the other
    built-in rules, it is not part of `_DEFAULT_RULES` (see *Always-on built-in rules* below).
    - **Hosts (exactly two)**: `carrefour.es` and `www.carrefour.es` (case-insensitive), with no port
      and no credentials (`exact_domain_match=True` and `allowed_hosts` enforced via
      `_parse_allowed_url` / `matches_host`). Any subdomain (`viajes.carrefour.es`,
      `pass.carrefour.es`, `serviciosfinancieros.carrefour.es`), trailing-dot host, other regional TLD
      (`carrefour.fr`, `carrefour.it`, etc.), or URL with a port or credentials is out of scope and
      keeps generic behavior.
    - **Accepted inputs & path validation (shared `_parse_safe_path_url`)**:
      - Reuses `_parse_safe_path_url(self, url)` (same length `<= 4096`, printable ASCII,
        `http`/`https`, no port, no `;params`, and safe segment checks as `ElCorteInglesRule`,
        `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`, `ZalandoRule`,
        `LegoRule`, and `AppleRule`), normalizing optional trailing slashes to no trailing slash.
      - Requires `len(segments) >= 3` and `segments[-1].lower() == "p"`, rejects first segments in
        `_CARREFOUR_NON_PRODUCT_PREFIXES` (`carrito`, `checkout`, `mi-cuenta`, `login`, `registro`,
        `buscar`, `tiendas`, `club-carrefour`), and validates preceding slug segments against
        `_CARREFOUR_SLUG_RE` (`[A-Za-z0-9._~%,-]{1,160}`).
      - Validates product ID (`segments[-2]`) against three formats: `_CARREFOUR_R_ID_RE`
        (`R-[A-Za-z0-9_-]{3,64}`, case-insensitive, covering 1P `R-...` and 3P `R-VC4AECOMM-...`),
        `_CARREFOUR_VC4A_ID_RE` (`VC4A[A-Za-z0-9_-]{1,64}`, case-insensitive), or `_CARREFOUR_NUM_ID_RE`
        (`(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]{5,32}`, numeric/alphanumeric SKU with at least one
        digit). Identity is `carrefour:<id>` lowercased (e.g. `carrefour:r-521004268`,
        `carrefour:r-vc4aecomm-432352b`).
    - **1P/3P & variant allowlist & canonicalization**:
      - Only allowlisted keys (`_CARREFOUR_VARIANT_KEYS`: `offer`, `offer_id`, `seller`, `seller_id`,
        `variant`, `sku`, `sku_id`, `color`, `colour`, `size`, `talla`, `capacity`, matched
        case-insensitively in `_CARREFOUR_VARIANT_KEYS` declaration order) whose values match
        `_CARREFOUR_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) survive; duplicate keys are
        deduplicated (`dedup_as_removed=True`) and all other parameters (`utm_*`, `gclid`,
        `fbclid`, `ic_source`, `ic_medium`, `ref`, etc.) are stripped.
      - Canonicalizes in-scope product links to `https://www.carrefour.es/<...>/<id>/p[?<kept>]`
        (scheme forced to `https`, host forced to `www.carrefour.es`, terminal `/p` lowercased,
        trailing slash and fragment dropped).
    - **1P vs 3P store name & strict pricing**: `store_name_overrides_page=True` keeps
      `store_name="Carrefour"` even when a 3P marketplace seller sets `og:site_name` or
      `offers.seller.name` (e.g. `"Bodega Directa SL"`). `strict_pricing=True` parses Spanish EUR
      formats and drops both price and currency on missing/unrecognized currency or ambiguous
      offers.
    - **Anti-bot degradation**: HTTP `403`/`429`/`503` and existing generic `CHALLENGE_SIGNATURES`
      degrade safely to `ItemPreviewDTO(is_fallback=True, fallback_reason="anti_bot_challenge")`
      with `store_name="Carrefour"` and `price=None`.
    - **Product identity**: `product_identity` returns `f"{pid}?{urlencode(kept)}"` when variant
      parameters are retained, otherwise `pid`, and `None` for any non-matching or invalid URL.
    - **Generic fallback**: a link on `carrefour.es` / `www.carrefour.es` without a recognized
      `.../<id>/p` path, with credentials, or with a malformed port falls back to
      `super().clean_url(url)` and degrades with `not_a_product_link` before network I/O.
    - **Logging**: when parameters are removed, `marketplace_url_cleaned` is logged with
      `url_domain="carrefour"`, `removed_params_count`, and `removed_keys`.
    - **Idempotence**: cleaning an already canonical link returns it unchanged.
- **External Rules Schema & Hot-Reload Manager ([`wishenka/items/rules_config.py`](file:///home/src/wishenka/items/rules_config.py))**:
  - **Pydantic v2 Schemas** (`ConfigDict(frozen=True, extra="forbid")`):
    - [`MarketplaceRulesFileConfig`](file:///home/src/wishenka/items/rules_config.py#L168-L177): `version: Literal[1] = 1`, `tracking: TrackingConfig`, `marketplaces: tuple[MarketplaceRuleConfig, ...]` (defaults to `DEFAULT_MARKETPLACE_CONFIGS`).
    - [`TrackingConfig`](file:///home/src/wishenka/items/rules_config.py#L98-L117): `prefixes` (default `DEFAULT_TRACKING_PREFIXES`), `keys` (default `DEFAULT_TRACKING_KEYS`), `value_rules: tuple[TrackingValueRuleConfig, ...]` (default `DEFAULT_TRACKING_VALUE_RULES`).
    - [`TrackingValueRuleConfig`](file:///home/src/wishenka/items/rules_config.py#L55-L90): `key: str`, `match: Literal["exact", "prefix", "contains"] = "contains"`, `values: tuple[str, ...]`.
    - [`MarketplaceRuleConfig`](file:///home/src/wishenka/items/rules_config.py#L120-L156): `name: str`, `domains: tuple[str, ...]`, `icon_url: str | None = None`.
    - Normalization & validation: tokens are trimmed, lowercased, and deduplicated; empty tokens or whitespace are rejected; `www.` is stripped from `domains`.
  - **Loader [`load_rules_config_from_file`](file:///home/src/wishenka/items/rules_config.py#L191-L200)**: Parses `.json` via `json.loads` and other extensions (`.yaml`, `.yml`) via `yaml.safe_load`, rejecting empty or non-mapping roots before `MarketplaceRulesFileConfig.model_validate`.
  - **Manager [`MarketplaceRulesManager`](file:///home/src/wishenka/items/rules_config.py#L212-L375)**:
    - Maintains an immutable [`MarketplaceRulesSnapshot`](file:///home/src/wishenka/items/rules_config.py#L180-L188) (`tracking_prefixes`, `tracking_keys: frozenset[str]`, `tracking_value_rules`, `rules`, `source`) for lock-free reader access (`get_snapshot()`), while serializing writes under `threading.Lock`.
    - `configure(path)` loads initial rules (or resets to defaults when `path` is `None`/blank). `reload_if_changed()` compares `(st_mtime_ns, st_size, st_ino)` via `os.stat` (skipping unchanged files and repeated failed stat signatures), and `reload()` forces a reload.
    - Fault tolerance: on `OSError`, `yaml.YAMLError`, `json.JSONDecodeError`, `ValueError`, or `ValidationError`, preserves the last valid `MarketplaceRulesSnapshot` (or built-in defaults on initial load failure) and logs `marketplace_rules_load_failed` / `marketplace_rules_reload_failed`.
- **Always-on built-in rules (`_BUILTIN_RULES`)**:
  - `_BUILTIN_RULES = (AmazonEsRule(), AliExpressRule(), TemuRule(), MiraviaRule(), ElCorteInglesRule(), PcComponentesRule(), MediaMarktRule(), DecathlonRule(), IkeaRule(), ZaraRule(), ZalandoRule(), LegoRule(), AppleRule(), CarrefourRule())`
    is consulted by `MarketplaceRegistry.get_rule` before the snapshot rules. It is independent of
    the active `MarketplaceRulesSnapshot`, so `MarketplaceRegistry.configure(path)` with an external
    rules file, a reload or a failed reload cannot remove Amazon.es, AliExpress, Temu, Miravia,
    El Corte Inglés, PcComponentes, MediaMarkt, Decathlon, IKEA, Zara, Zalando, LEGO, Apple or Carrefour support. The rules are not configurable
    through the external file (hosts, parameter allowlists/denylists, path patterns and store names
    are constants in the code).
  - Because the built-in rules are consulted first, an external file entry that lists
    `amazon.es`, `aliexpress.com`, `temu.com`, `miravia.es`, `elcorteingles.es`,
    `pccomponentes.com`, `mediamarkt.es`, `decathlon.es`, `ikea.com`, `zara.com`, `zalando.es`, `lego.com` or `apple.com` never takes precedence over them.
- **Registry [`MarketplaceRegistry`](file:///home/src/wishenka/items/marketplaces.py#L205-L281)**:
  - Facade over `_default_manager` providing `get_manager()`, `configure(path)`, `reload()`, `reload_if_changed()`, `reset_to_defaults()`, `register(rule)` (appends in-process extra rules preserved across snapshot reloads), `get_rule(url_or_domain)`, `clean_url(url)`, and `derive_store_name(url_or_domain)`.
  - Logs `marketplace_rule_matched` (at `DEBUG`) upon successful rule dispatch.
  - `MarketplaceRegistry.clean_url(url)` is the cleaning entry point of the preview service
    (`ItemPreviewService.fetch_preview`, `WISHENKA-410`): it dispatches to the matching rule's
    `clean_url`, so rule-specific canonicalization (Amazon.es, AliExpress, Temu) applies. Every other built-in or
    configured rule uses the generic cleaner, so their results are unchanged. The module-level
    `clean_url` remains the generic cleaner; the cassette tooling still uses it (see
    *Known limitations*).
  - When `extract_domain` returns `None`, `get_rule` treats the string as a bare domain only if it
    contains neither `://` nor `@`; otherwise there is no rule. A raw link, which may carry
    credentials, is never used as a domain.
  - **Raw-host check (`WISHENKA-411`)**: besides `rule.matches(domain)`, `get_rule` computes the
    lowercase host as written (`_raw_host`, `www.` kept; a bare domain is used as is) and applies
    the rule's optional `matches_host` (rules without it accept every host). The check is needed
    because `extract_domain` strips one `www.` and `AliExpressRule.matches` strips another, so
    `www.ru.aliexpress.com` and `www.www.aliexpress.com` would otherwise match; with the raw host
    they are rejected (the same holds for `www.www.temu.com`, `TemuRule.matches_host`), `get_rule` returns `None` and they keep the generic behavior. A rejected
    rule does not stop the search: later rules are still tried.

### 3. SSRF Protection Suite (`wishenka.items.ssrf`)

Located in [`wishenka/items/ssrf.py`](file:///home/src/wishenka/items/ssrf.py) (with public symbols also re-exported from [`wishenka/items/__init__.py`](file:///home/src/wishenka/items/__init__.py#L67-L74)).

The staggered TCP connect scheduler lives in [`wishenka/items/dialer.py`](file:///home/src/wishenka/items/dialer.py).

Provides policy resolution from application settings, credential redaction, non-blocking IP validation, cached hostname resolution with policy-aware single-flight coalescing, and HTTPX transport-level request interception:

- **Backward-Compatible Default Constants** (derived from [`wishenka/config.py`](file:///home/src/wishenka/config.py#L11-L35)):
  - [`MAX_RESPONSE_BYTES`](file:///home/src/wishenka/items/ssrf.py#L39) `= DEFAULT_SSRF_MAX_RESPONSE_BYTES` (`2 * 1024 * 1024` / 2 MB).
  - [`ALLOWED_SCHEMES`](file:///home/src/wishenka/items/ssrf.py#L40) `= frozenset(DEFAULT_SSRF_ALLOWED_SCHEMES)` (`frozenset({"http", "https"})`).
  - `DEFAULT_DNS_CACHE_TTL_SECONDS = 60.0` (60 seconds).
  - `DEFAULT_DNS_CACHE_CAPACITY = 512` (512 normalized hostnames).
  - [`FORBIDDEN_NETWORKS`](file:///home/src/wishenka/items/ssrf.py#L44-L46): tuple of 20 default `ipaddress` CIDR networks parsed from `DEFAULT_SSRF_FORBIDDEN_CIDRS` covering private RFC 1918, CGNAT (`100.64.0.0/10`), loopback (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16`, `fe80::/10`), cloud metadata (`169.254.169.254`), multicast (`224.0.0.0/4`, `ff00::/8`), broadcast (`255.255.255.255/32`), and IPv6 ULA (`fc00::/7`).
- **[`SSRFPolicy`](file:///home/src/wishenka/items/ssrf.py#L49-L77), [`get_default_ssrf_policy()`](file:///home/src/wishenka/items/ssrf.py#L196-L211), [`resolve_ssrf_policy()`](file:///home/src/wishenka/items/ssrf.py#L227-L242), and [`_active_policy_var`](file:///home/src/wishenka/items/ssrf.py#L81-L84)**:
  - `SSRFPolicy` is an immutable (`frozen=True, slots=True`) dataclass holding `max_response_bytes`, `allowed_schemes: frozenset[str]`, and `forbidden_networks: tuple[IPNetwork, ...]`. `__post_init__` enforces `max_response_bytes >= 1`, non-empty `allowed_schemes`, and `allowed_schemes.issubset(SUPPORTED_SSRF_SCHEMES)`.
  - `SSRFPolicy.from_settings(settings=None)` compiles a `Settings` instance (defaulting to `Settings()`) into a new `SSRFPolicy` on each call, pre-parsing `ssrf_forbidden_cidrs` into `IPNetwork` tuples and normalizing `ssrf_allowed_schemes` into a `frozenset[str]`.
  - `get_default_ssrf_policy()` computes a lightweight env/`.env` snapshot key (`_current_ssrf_env_signature()`) over `WISHENKA_SSRF_MAX_RESPONSE_BYTES`, `WISHENKA_SSRF_ALLOWED_SCHEMES`, `WISHENKA_SSRF_FORBIDDEN_CIDRS`, and `(cwd, .env mtime_ns, .env size)`. Matching snapshots return the cached `SSRFPolicy` without re-parsing `.env`; changes instantiate `Settings()`, refresh `_default_policy_cache`, and emit `ssrf_policy_loaded` (`DEBUG`). Invalid env/`.env` values raise `pydantic.ValidationError` fail-fast without poisoning the cache.
  - `_active_policy_var` (`ContextVar[SSRFPolicy | None]`) and [`_use_ssrf_policy(policy)`](file:///home/src/wishenka/items/ssrf.py#L214-L224) propagate an active policy across `await` boundaries (including HTTPX request hooks and 2-argument `resolve_and_validate_host(host, port)` calls) without altering existing call signatures or breaking monkeypatched test stubs.
  - `resolve_ssrf_policy(*, settings=None, policy=None)` enforces mutual exclusion between `settings` and `policy` (`ValueError`), resolving in order: explicit `policy` -> `SSRFPolicy.from_settings(settings)` -> `_active_policy_var.get()` -> `get_default_ssrf_policy()`.
- **[`redact_url_credentials(url)`](file:///home/src/wishenka/items/ssrf.py#L112-L120)**:
  - Strips `username` and `password` userinfo via `httpx.URL(url).copy_with(username="", password="")` (returning `"[invalid-url]"` on malformed URLs) before SSRF and payload-size warning logs write a URL. The result may be a placeholder or hostless, so do not show or store it; use `sanitize_link` for that.
- **[`sanitize_link(url)`](file:///home/src/wishenka/items/ssrf.py#L123-L129)**:
  - Returns the redacted link, or `None` if the result has no host according to `extract_domain` (this rejects `"[invalid-url]"` and hostless results). `ItemPreviewService.fetch_preview` and `UrlMetadataService.fetch_and_extract` use it. It checks one link, not free text, and does not remove secrets from paths or query strings.
- [`is_ip_safe(ip, *, forbidden_networks=None)`](file:///home/src/wishenka/items/ssrf.py#L284-L296):
  - Accepts `str`, `ipaddress.IPv4Address`, or `ipaddress.IPv6Address` and resolves `active_networks` from explicit `forbidden_networks` if given, otherwise from `resolve_ssrf_policy().forbidden_networks` (`_active_policy_var` or `get_default_ssrf_policy()`).
  - Checks membership in `active_networks`, recursively unwraps IPv6-mapped IPv4 addresses (e.g. `::ffff:93.184.216.34` or `::ffff:127.0.0.1`) passing the same `active_networks`, and **unconditionally** enforces baseline `ipaddress` safety checks (`not ip.is_global`, `ip.is_private`, `ip.is_loopback`, `ip.is_link_local`, `ip.is_multicast`, `ip.is_reserved`, `ip.is_unspecified`) regardless of `ssrf_forbidden_cidrs` (so even an empty `ssrf_forbidden_cidrs=()` / `'[]'` never permits internal, loopback, CGNAT, or metadata addresses).
- [`DNSCacheEntry`](file:///home/src/wishenka/items/ssrf.py#L299-L304), [`DNSCache`](file:///home/src/wishenka/items/ssrf.py#L312-L371), and [`clear_dns_cache()`](file:///home/src/wishenka/items/ssrf.py#L390-L392) (`WISHENKA-94`, `WISHENKA-280`):
  - `DNSCacheEntry(ips: tuple[str, ...], expires_at: float)` is an immutable (`frozen=True, slots=True`) dataclass storing SSRF-validated IP strings and a `time.monotonic()` expiration timestamp.
  - `DNSCache(capacity=DEFAULT_DNS_CACHE_CAPACITY, ttl=DEFAULT_DNS_CACHE_TTL_SECONDS)` is a bounded in-memory TTL and LRU cache backed by `OrderedDict[str, DNSCacheEntry]`.
  - Keys are normalized via `_normalize_dns_key(host)` to `host.strip("[]").lower().rstrip(".")`. The port is not part of the key: one name has one entry for all ports, and a lookup from any port counts as use for LRU but does not extend the TTL. Unicode and Punycode spellings of a domain are different keys.
  - `get(host)` checks whether an entry exists and `expires_at > time.monotonic()`. Expired entries are lazily removed (emitting `dns_cache_expired` at `DEBUG`); valid hits refresh LRU ordering via `move_to_end` and return a fresh `list(entry.ips)` copy so caller mutations cannot corrupt cached state.
  - `put(host, ips)` stores non-empty validated IP tuples when `capacity > 0` and `ttl > 0`, refreshes LRU position, and evicts the least-recently-used entries (`popitem(last=False)`) when `len(_entries) > capacity` (emitting `dns_cache_evicted` at `DEBUG`).
  - `clear_dns_cache()` resets the process-local `_dns_cache` singleton (invoked automatically before and after every pytest test by the `autouse` `_clear_dns_cache` fixture in [`tests/conftest.py`](file:///home/src/tests/conftest.py)).
- [`resolve_and_validate_host(host, port=80, *, forbidden_networks=None)`](file:///home/src/wishenka/items/ssrf.py#L559-L689) & Policy-Isolated Single-Flight Coalescing (`_in_flight_resolutions`):
  - Resolves `active_networks` from explicit `forbidden_networks` or the active `SSRFPolicy` (`_active_policy_var` / `get_default_ssrf_policy()`).
  - If `host` is a direct IP literal, validates it directly against `active_networks` and baseline safety checks without touching `_dns_cache`.
  - For domain names, checks `_dns_cache.get(clean_host)` first; on hit, **re-validates every cached IP** against `active_networks` before logging `dns_cache_hit` (`DEBUG`, with `forbidden_cidr_count`) and returning. If a cached IP violates a stricter active policy's `forbidden_networks`, logs `ssrf_blocked` (`WARNING`, `cache_revalidation=True`, `forbidden_cidr_count`) and raises [`SSRFBlockedError`](file:///home/src/wishenka/items/exceptions.py#L26) without evicting the shared `_dns_cache` entry for other callers.
  - **Sharing across ports** (`WISHENKA-280`): cached and in-flight results are reused for any port of the same name, so an `http` → `https` redirect needs one lookup for an ASCII name without `xn--` labels. `getaddrinfo` gets the port of the caller that created the check, and only the IP addresses are kept; this assumes the address set does not depend on the port. A call for port 443 may therefore use addresses resolved up to 60 seconds earlier for port 80, and a cached address forbidden by a stricter policy is refused on every port until the entry expires. The port still applies to the connection: `_pinned_ips_var` stays keyed by `(clean_host, port)`.
  - On cache miss, coalesces concurrent lookups on the same event loop via `_in_flight_resolutions` (`WeakKeyDictionary[asyncio.AbstractEventLoop, dict[_FlightKey, _Flight]]`). `_FlightKey` is `(_normalize_dns_key(clean_host), active_networks)`, so callers on different ports share a check, while requests under differing CIDR policies never do. `_Flight(task, waiters)` holds a shared `asyncio.Task` and the number of callers waiting for it (`WISHENKA-279`):
    - If the registered task is not done, the caller logs `dns_single_flight_coalesced` (`DEBUG`) and joins it through `_join_flight`, without another `loop.getaddrinfo` call.
    - Otherwise, the caller logs `dns_cache_miss` (`DEBUG`), creates a task running `_run_shared_resolution` with `asyncio.create_task`, attaches the `_on_flight_done` done-callback, registers the `_Flight` (unless the task is already done) and joins it the same way. The caller that created the task (the leader) only waits, like any follower.
    - The task calls `_resolve_and_validate_uncached(host, clean_host, port, active_networks)` (`await loop.getaddrinfo(clean_host, port, proto=socket.IPPROTO_TCP)`), which verifies that **all** resolved IP addresses pass `_is_ip_safe_for_networks(ip_obj, active_networks)` and immediately raises [`SSRFBlockedError`](file:///home/src/wishenka/items/exceptions.py#L26) otherwise. The task caches a non-empty result and removes its own registry entry in the same step.
  - Every waiter gets the outcome of the shared task: its own copy of the IP list (`[]` on `socket.gaierror` or `OSError`), `SSRFBlockedError`, or an unexpected exception. If the shared task itself is cancelled by something else, every waiter gets `CancelledError`.
  - Cancellation (`_join_flight` waits with `asyncio.wait`, which does not cancel the task along with the caller):
    - Cancelling one caller, **the leader included**, affects only that caller. The others keep waiting, later callers can still join, and no extra DNS request is made.
    - When the last waiter is cancelled, it removes the registry entry, cancels the task and waits for it to finish before re-raising `CancelledError`; further cancellations during that wait do not cut it short. A later call starts a new check.
    - `_drop_flight` removes an entry only if it still holds the same task, so an old check cannot remove a newer one. `_on_flight_done` also retrieves the task's exception, so asyncio does not report it as never retrieved.
  - Log privacy follows the caller that **created** the task. `create_task` gets no `context=` argument, so the task inherits that caller's `contextvars`, which `_PrivatePreviewFilter` in [`wishenka/bot/capture.py`](file:///home/src/wishenka/bot/capture.py) reads on every `wishenka.items` record. Keep it that way: an empty context would log private link previews. This also holds after the leader is cancelled:
    - Private leader: the task's records (`dns_resolution_start`, `dns_resolution_success`, `dns_resolution_failed`, `ssrf_blocked`, `dns_cache_evicted`) are suppressed even if only public callers still wait. They get the outcome, but `ssrf.py` writes no `ssrf_blocked` for it.
      - Case 2, a public follower joins a live private leader (no cancellation needed): of the DNS check, the public call logs only `dns_single_flight_coalesced`. It loses the `ssrf.py` block record (`ssrf_blocked`) and the DNS-failure record (`dns_resolution_failed`), as well as `dns_cache_miss`, `dns_resolution_start`, `dns_resolution_success` and any `dns_cache_evicted`.
      - On a block, `ItemPreviewService.fetch_preview` still writes `item_preview_ssrf_blocked`; direct callers of `resolve_and_validate_host` have no such record. That event does not replace `dns_resolution_failed`.
    - Public leader (case 1: it is cancelled and only private followers wait): those records are written even if only private callers still wait. They can name the host (in the leader's spelling), IP addresses or the DNS error, and `dns_cache_evicted` can name another, evicted host.
    - Across ports (`WISHENKA-280`): both mixed private/public cases now also happen between callers on different ports (for example 80 and 443), which used to run separate checks. A public call can also get `dns_cache_hit` from a result that a private call on another port resolved, with no public record of the DNS query.
    - Reachability: both mixed cases need private and public callers in one process, that is, only if the bot and the web application shared a process. `_preview_active` is set only by the bot, which runs as a separate process (`python -m wishenka.bot`), and the registry and cache are per process.
    - Status: the decision is **open** ([WISHENKA-404](https://pypost.atlassian.net/browse/WISHENKA-404)). Neither case is **approved** by the user, including the cross-port loss of the block record; each is to be kept or changed separately (see `ai-tasks/WISHENKA-280/60-tech-debt.md`).
  - Limits:
    - Cancellation stops only the `asyncio` task. A system `getaddrinfo` call already running in an executor thread finishes on its own, and the next check starts another one.
    - With `asyncio.eager_task_factory` (not used in this project), a call created right after the last waiter's `cancel()` can join the old check before the cancellation is handled.
    - Stopping a check is not logged. At `DEBUG`, `dns_resolution_start` with no later `dns_resolution_success`, `dns_resolution_failed` or `ssrf_blocked` means the check is unfinished, was stopped, or failed with an unexpected error. If all callers are cancelled after such a failure, it is not logged at all.
    - For a name whose first label is non-ASCII or `xn--`, the pre-check and the connect use different spellings, so an `http` → `https` redirect still makes 2 lookups, one per spelling, each serving both ports ([WISHENKA-405](https://pypost.atlassian.net/browse/WISHENKA-405)).
    - Tests do not yet pin per-waiter list copies or cancellation through `anyio` / `asyncio.timeout` scopes: [WISHENKA-403](https://pypost.atlassian.net/browse/WISHENKA-403).
  - **No Negative Caching**: `SSRFBlockedError`, `socket.gaierror`, `OSError`, and empty resolution results (`[]`) are **never** stored in `_dns_cache`. Only non-empty IP lists where every address passed validation are cached.
  - Covered by [`tests/test_dns_cache.py`](file:///home/src/tests/test_dns_cache.py) and [`tests/test_ssrf_configurable_settings.py`](file:///home/src/tests/test_ssrf_configurable_settings.py).
- [`_pinned_ips_var`](file:///home/src/wishenka/items/ssrf.py#L692-L695):
  - `ContextVar[dict[tuple[str, int], list[str]] | None]` that isolates validated IP lists per async task keyed by `(clean_host, port)` across concurrent requests.
- [`SSRFSafeNetworkBackend`](file:///home/src/wishenka/items/ssrf.py#L698-L841):
  - Subclass of `httpcore.AsyncNetworkBackend` wrapping the connection pool's inner network backend and holding an optional pinned `policy: SSRFPolicy | None`.
  - `connect_tcp`: reads pinned IPs for `(host.strip("[]"), port)` from `_pinned_ips_var`; on pinned-cache miss, resolves `active_policy = resolve_ssrf_policy(policy=self._policy)`, logs `ssrf_pinned_cache_miss` (`DEBUG` with `policy_source` `"pinned"`/`"ambient"` and `forbidden_cidr_count`), and calls `resolve_and_validate_host(clean_host, port)` inside `with _use_ssrf_policy(active_policy):`. Raises `httpcore.ConnectError` if the validated IP list is empty. Otherwise it deduplicates the IPs (keeping their order) and passes them to `race_connect` with `budget=timeout`. Only numeric IPs reach `self._inner.connect_tcp(host=ip, ...)`, never the raw hostname. Every attempt gets the same `port`, `timeout`, `local_address` and `socket_options` (a one-shot iterable is copied to a list first).
  - Results of a failed connection, after one `ssrf_all_pinned_connects_failed` event:

    | Outcome | Raised by `connect_tcp` |
    | --- | --- |
    | An attempt raised an unexpected exception | That exception, unchanged |
    | The shared budget ran out | `httpcore.ConnectTimeout`, chained from the last expected failure if there was one |
    | Every address failed; the last failure is `ConnectError` or `ConnectTimeout` | That exception |
    | Every address failed; the last failure is another `OSError` | `httpcore.ConnectError` chained from it |

  - Offline backend regression tests in `tests/test_ssrf_dns_rebinding.py` check that failed DNS
    resolution never connects to an unvalidated hostname, exhausted pinned addresses produce
    `ssrf_all_pinned_connects_failed` with the started attempt count (here, every unique
    address), and duplicate addresses are attempted once in their original order. An exhausted `OSError` is chained to the resulting
    `httpcore.ConnectError`. Run the focused module with:

    ```bash
    PYTHONPATH=. .venv/bin/pytest tests/test_ssrf_dns_rebinding.py -q
    ```

  - Shared-budget tests run on a virtual clock, without network or real sleeping (each module
    has a 30-second timeout):
    [`tests/test_ssrf_connect_budget.py`](file:///home/src/tests/test_ssrf_connect_budget.py)
    is the `WISHENKA-231` regression and defines the virtual-clock loop;
    [`tests/test_ssrf_connect_race.py`](file:///home/src/tests/test_ssrf_connect_race.py)
    covers staggering, the parallel limit, exception types, preview degradation, cleanup,
    cancellation, self-cancelled attempts and log events. It imports `_run_on_virtual_clock`
    from the first module.

    ```bash
    make test PYTEST_JOBS=0 PYTEST_ARGS='tests/test_ssrf_connect_budget.py tests/test_ssrf_connect_race.py'
    ```
  - `connect_unix_socket`: blocks Unix domain socket connections with `SSRFBlockedError(..., reason="uds")`.
  - `sleep`: delegates to `self._inner.sleep`.
- **Connect scheduler [`race_connect`](file:///home/src/wishenka/items/dialer.py#L39-L89) (`wishenka.items.dialer`, `WISHENKA-231`)**:
  - `race_connect(addresses, dial, *, budget, on_failure)` returns [`DialOutcome`](file:///home/src/wishenka/items/dialer.py#L28-L36) (`stream`, `attempted_count`, `budget_exhausted`, `last_error`, `fatal_error`). `addresses` must be non-empty and free of duplicates. The module does no name resolution and makes no security decisions. It requires asyncio and does not work under trio.
  - **Shared budget**: `budget` (the connect timeout, 2.0s for previews) is one deadline for the whole TCP connection, however many addresses the host has. Attempts are not cut off earlier, so a single address keeps the whole budget. `budget=None` sets no deadline.
  - **Staggered attempts**: the first address is tried at once. The next one starts `CONNECT_ATTEMPT_DELAY_SECONDS` (0.25s) after the previous start, or without waiting once an attempt fails. At most `MAX_PARALLEL_CONNECT_ATTEMPTS` (4) attempts are unfinished at a time; a failure frees a slot for the next address. First attempts follow the resolution order.
  - **Failures**: `httpcore.ConnectError`, `httpcore.ConnectTimeout` and `OSError` are expected; the scheduler moves on. Any other exception stops the connection and is returned in `fatal_error`. An attempt that cancels itself is reported as `RuntimeError` (`Connect attempt to <ip> cancelled itself`), not as `CancelledError`, so it is not mistaken for a cancellation of the caller.
  - **Cleanup**: before returning, the other attempts are cancelled and awaited, and surplus streams are closed. A close that raises an `Exception` is logged as `ssrf_surplus_connection_close_failed` and does not change the result. If the caller is cancelled, cleanup runs first and no stream is left open. The cleanup wait has no time limit of its own.
  - **Budget scope**: DNS resolution, the TLS handshake (`httpcore` applies the connect timeout to it separately), reads, writes, pool waits and the redirect chain are outside the budget. Each new connection gets its own.
  - **Known limits** (the first two are tracked in [WISHENKA-402](https://pypost.atlassian.net/browse/WISHENKA-402)):
    1. With four unresponsive addresses first, the fifth and later ones are never tried; the connection times out.
    2. IPv6 and IPv4 addresses are not interleaved. Four or more IPv6 addresses that drop packets, listed first, keep IPv4 from being tried. A fast failure (no route) does not cause this.
    3. A slow address behind unresponsive ones gets only the remaining time: at position 2, 3 or 4 of a 2.0s budget, 1.75s, 1.5s or 1.25s.
    4. The 0.25s delay does not scale with the budget. With unresponsive addresses, a 0.2s budget starts one attempt, 0.5s two, 0.75s three and 0.8s four.
- [`SSRFSafeTransport`](file:///home/src/wishenka/items/ssrf.py#L912-L1087):
  - Subclass of `httpx.AsyncBaseTransport` (not `httpx.AsyncHTTPTransport`) that composes `httpcore.AsyncConnectionPool` via public constructor parameters (`ssl_context` from `httpx.create_ssl_context`, `max_connections`, `max_keepalive_connections`, `keepalive_expiry`, `http1`, `http2`, `local_address`, `retries`, `socket_options`, and `network_backend=SSRFSafeNetworkBackend(...)`).
  - Accepts optional keyword-only `policy: SSRFPolicy | None = None`, `settings: Settings | None = None` (mutually exclusive; specifying either pins `self._policy` and emits `ssrf_policy_configured` at `DEBUG`, whereas zero-arg construction validates ambient `get_default_ssrf_policy()` at init if `_active_policy_var` is unset so invalid `WISHENKA_SSRF_*` env vars fail fast while keeping `self._policy = None`), and `inner_backend: httpcore.AsyncNetworkBackend | None = None` (defaulting to `httpcore.AnyIOBackend()`).
  - Fails closed (`RuntimeError` and `WARNING` log `ssrf_transport_rejected` with `reason="proxy"` or `"uds"`) if `proxy` or `uds` is passed as non-`None`. Exposes a read-only `network_backend` property returning the installed `SSRFSafeNetworkBackend`.
  - Implements `handle_async_request(request)` to intercept the initial request and every subsequent HTTP redirect hop (`301`, `302`, `303`, `307`, `308`):
    - Rejects URL credentials and `Authorization` headers (`log_ssrf_credentials_blocked`, `reason="credentials"`), resolves `active_policy = resolve_ssrf_policy(policy=self._policy)`, validates `request.url.scheme` against `active_policy.allowed_schemes` (logging credential-redacted `url` via `log_ssrf_invalid_scheme` and raising [`InvalidUrlSchemeError`](file:///home/src/wishenka/items/exceptions.py#L43)), rejects missing hosts (`SSRFError`), resolves and validates the destination under `with _use_ssrf_policy(active_policy):`, and pins the validated IPs in `_pinned_ips_var` inside a `try ... finally: _pinned_ips_var.reset(token)` block.
    - Translates `httpx.Request` to `httpcore.Request` and dispatches to `self._pool.handle_async_request(core_request)` inside `_map_httpcore_exceptions()`, returning `httpx.Response` with `_AsyncResponseStream(httpx.AsyncByteStream)` without rewriting `request.url` (preserving the `Host` header, TLS SNI `server_hostname`, relative redirect resolution, and `response.url`).
  - Implements `aclose()` to close `self._pool.aclose()` and emit `ssrf_transport_closed` at `DEBUG`.
  - Covered by [`tests/test_ssrf_supported_integration.py`](file:///home/src/tests/test_ssrf_supported_integration.py), [`tests/test_ssrf_dns_rebinding.py`](file:///home/src/tests/test_ssrf_dns_rebinding.py), and [`tests/test_ssrf_configurable_settings.py`](file:///home/src/tests/test_ssrf_configurable_settings.py) (public API composition, pinned-IP connection, redirect-hop pinning, Host/TLS SNI preservation, IPv6 pinning, multi-IP failover, concurrent `ContextVar` isolation, defense-in-depth fallback, configurable schemes/CIDRs, `aclose()` lifecycle, and UDS/proxy blocking).

### 4. Safe HTML Fetcher [`UrlMetadataService`](file:///home/src/wishenka/items/fetcher.py#L280-L522)

Located in [`wishenka/items/fetcher.py`](file:///home/src/wishenka/items/fetcher.py).

Dedicated network service responsible for pulling HTML bodies under strict security constraints:
- Accepts optional `max_bytes: int | None = None`, `timeout: httpx.Timeout = DEFAULT_TIMEOUT` (`2.0s` connect, `4.0s` for each read, write or pool wait; not a total deadline), and keyword-only `settings: Settings | None = None` or `policy: SSRFPolicy | None = None` (plus `DEFAULT_HEADERS` for storefront compatibility).
- Resolves `base_policy = resolve_ssrf_policy(settings=settings, policy=policy)`; when `max_bytes` is explicitly supplied, rejects `bool` or values `< 1` (`ValueError`) and applies `dataclasses.replace(base_policy, max_response_bytes=max_bytes)`, storing `self.policy` and `self.max_bytes = effective_policy.max_response_bytes` (emitting `ssrf_policy_configured` at `DEBUG` when `settings`, `policy`, or `max_bytes` is supplied).
- **URL & Hook Helpers ([`validate_url`](file:///home/src/wishenka/items/fetcher.py#L70-L99), [`_validate_request`](file:///home/src/wishenka/items/fetcher.py#L102-L110), [`safe_direct_route`](file:///home/src/wishenka/items/fetcher.py#L218-L232))**:
  - `validate_url(url, *, policy=None, settings=None)` resolves `active_policy = resolve_ssrf_policy(settings=settings, policy=policy)`, rejects URL userinfo credentials (`log_ssrf_credentials_blocked`, `SSRFBlockedError(..., reason="credentials")`), validates the scheme against `active_policy.allowed_schemes` (`log_ssrf_invalid_scheme`, `InvalidUrlSchemeError`), and runs `resolve_and_validate_host(parsed.host, port)` inside `with _use_ssrf_policy(active_policy):`.
  - `_validate_request(request)` strips `cookie`, blocks `authorization` headers (`log_ssrf_credentials_blocked`, `reason="credentials"`), and delegates to `await validate_url(str(request.url))` (preserving the 1-arg HTTPX request hook / `wishenka.items.cassettes` contract while inheriting `_active_policy_var` from `_fetch_html`).
  - `safe_direct_route(*, limits=None, settings=None, policy=None)` constructs a [`PreviewRoute`](file:///home/src/wishenka/items/fetcher.py#L180-L185) wrapping `SSRFSafeTransport` with forwarded `limits`, `settings`, and `policy`.
- **Internal `_fetch_html(url, client=None, routes=None)`**:
  - Rejects URL userinfo credentials (`reason="credentials"`) and validates URL scheme against `self.policy.allowed_schemes` (`InvalidUrlSchemeError`).
  - Rejects an opaque `client`, even when `routes` are also supplied, before DNS or dispatch. Use `PreviewTransportConfig` instead; the caller retains ownership of supplied routes.
  - Enters `with _use_ssrf_policy(self.policy):`, pre-validates destination host via `resolve_and_validate_host(host, port)`, and builds an isolated HTTPX client (`trust_env=False`, `CookieJar(policy=RejectCookies())`, `event_hooks={"request": [_validate_request]}`):
    - With no routes, creates `safe_direct_route(policy=self.policy)` and closes it in `finally`.
    - With explicit routes, builds non-owning `_BorrowedTransport` wrappers around the supplied transports.
  - Executes streaming download via `_stream_and_read`.
- **Early Fast-Fail & Streaming Accumulator (`_stream_and_read`)**:
  - Checks response header `Content-Length`. If `> self.max_bytes` (default 2 MB / `2,097,152` bytes, or configured `ssrf_max_response_bytes` / `max_bytes`), logs credential-redacted `payload_size_violation` (`reason="content_length_exceeded"`), aborts, and raises [`ResponseBodyTooLargeError`](file:///home/src/wishenka/items/exceptions.py#L56).
  - Iterates asynchronously over chunks via `response.aiter_bytes()`, tracking `total_bytes`. If cumulative size exceeds `self.max_bytes`, halts iteration immediately, logs credential-redacted `payload_size_violation` (`reason="stream_chunk_overflow"`), and raises [`ResponseBodyTooLargeError`](file:///home/src/wishenka/items/exceptions.py#L56).
  - Decodes accumulated raw bytes with `decode_html` after status and size checks. The buffered
    compatibility path uses the same decoder.
- **Safe Fallback Wrapper `fetch_and_extract(url, client=None, routes=None)`**:
  - High-level interface that calls `_fetch_html` and feeds the result to `HtmlMetadataExtractor.extract`.
  - Catches network, security, and parsing exceptions, logging a `fetch_and_extract_fallback` warning and returning a safe fallback [`ExtractedMetadata`](file:///home/src/wishenka/items/models.py#L34-L46). The log and `store_name` use `sanitize_link(url)`, never the original link; an empty store name becomes `None`. If the link cannot be cleaned, `store_name` is `None`, `url` is logged as `[invalid-url]`, and `error` holds only the exception class name, because the exception text may quote part of a password.
  - Explicitly re-raises [`CassetteError`](file:///home/src/wishenka/items/exceptions.py#L71) (including [`CassetteMissError`](file:///home/src/wishenka/items/exceptions.py#L75)) before the generic exception handler so missing cassette interactions fail closed during offline test replay.

#### Explicit preview routes

`PreviewTransportConfig(default, mounts)` snapshots its mount mapping. Use
`safe_direct_route(settings=..., policy=...)` for a pinned direct route, `deny_route()` for a
forbidden route, or `offline_replay_route()` for immutable response fixtures. HTTPX selects the
most specific mount for every request and redirect. A denied route never falls back to a
less-specific route. Factories bind each approved route to its original transport; arbitrary
transports and substituted routes are rejected. Per-preview clients have isolated headers, cookies
and authentication state; their non-owning wrappers do not close the route transport on completion
or cancellation.

A route rejection emits `item_preview_route_rejected` with `unknown_route` or `route_denied`,
without the URL or client data. If a preview falls back with `ssrf_blocked`, inspect this event
and migrate callers using `client=` to an explicit route configuration. Do not replace a rejected
route with an unvalidated client or enable environment proxies.

#### Extraction execution and responsiveness

`ItemPreviewService.fetch_preview` and `UrlMetadataService.fetch_and_extract` both await
`asyncio.to_thread(HtmlMetadataExtractor.extract, ...)` after the protected fetch. The extractor
itself remains synchronous and returns the same metadata; use the async service methods from
event-loop code rather than calling `extract` directly there. Each service retains its existing
exception handling and fallback result. SSRF checks, anti-bot checks, and response limits are
unchanged.

The calls share the event loop's default executor and need no additional configuration or parser
dependency. Its worker count is bounded, but submissions can queue. Cancelling the awaiting
request does not stop an extraction already running in a worker. Python's GIL and concurrent
parsing can still affect latency; thread offload is not a latency guarantee under saturation.
The network timeout settings below apply to HTTP activity, not as a deadline on worker parsing.

`tests/test_metadata_extractor_service.py` checks both service paths, including a real HTML
document over 1 MiB and a concurrent `/healthz` request. Its one-second test bound applies to
that controlled workload, not every deployment. Further load and queue analysis is tracked in
[WISHENKA-113](https://pypost.atlassian.net/browse/WISHENKA-113).

#### HTML encoding policy

`wishenka.items.encoding.decode_html(raw, content_type)` converts response bytes to text without
I/O. A recognized BOM takes precedence; otherwise strict non-ASCII UTF-8 wins over conflicting
legacy declarations. Next, valid HTTP charset and then HTML meta declarations are tried in order.
The header scan is limited to 1024 characters and the HTML meta scan to the first 4096 bytes;
unsupported, malformed, non-text or overlong codec labels are ignored. When declarations are
missing or unusable, strict UTF-8 is followed by a bounded Russian-language plausibility score
for CP1251 and KOI8-R. Low-confidence input falls back to UTF-8 replacement decoding.

Windows-1251 and CP1251 are aliases. Single-byte encodings can decode the same bytes, so the
heuristic cannot guarantee the original encoding; a valid but incorrect header also takes
precedence over a conflicting legacy meta declaration. Users can correct preview fields. This
policy is fixed in code and has no environment settings. Offline coverage for both fetch paths
and ambiguous or malformed inputs is in `tests/test_encoding_nested_graph.py`.

### 5. Cascading HTML Metadata Extractor [`HtmlMetadataExtractor`](file:///home/src/wishenka/items/parser.py#L420-L869)

Located in [`wishenka/items/parser.py`](file:///home/src/wishenka/items/parser.py).

Parses HTML documents using `BeautifulSoup4` with a multi-level fallback cascade:
- **1. JSON-LD Cascade (`_find_jsonld_products`)**:
  - Traverses `<script type="application/ld+json">` elements using bounded iterator frames and
    discovery-local `@type` memoization (see *Bounded JSON-LD traversal and type memoization*
    below).
  - Searches `@graph` objects and arrays first, matching `Product` and namespaced `.../Product`
    types; discovery and `@type` inspection each stop at 20,000 visited nodes or depth 128.
    Discovery retains earlier results; invalid or over-limit data can fall through to later
    scripts and metadata sources. Remote contexts and `@id` references are not dereferenced.
  - Extracts title (`name`), description (`description`), image (`image`), and brand (`brand`).
  - Supports both standard `Offer` and `AggregateOffer` price extraction (`offers.price`, `offers.lowPrice`, `offers.highPrice`), recording `jsonld_aggregate_offer_extracted`.
- **2. OpenGraph Cascade**:
  - Scrapes `meta[property="og:*"]` (`og:title`, `og:description`, `og:image`, `og:site_name`) and `meta[property="product:*"]` (`product:price:amount`, `product:price:currency`).
- **3. Microdata Cascade**:
  - Scrapes elements with `[itemprop="name"]`, `[itemprop="description"]`, `[itemprop="image"]`, `[itemprop="price"]`, and `[itemprop="priceCurrency"]`.
- **4. Standard HTML Fallback**:
  - Scrapes `<title>`, `<meta name="description">`, and `<link rel="icon">`.
- **Sanitization Helpers**:
  - [`clean_title`](file:///home/src/wishenka/items/parser.py#L173-L188): Removes store advertising noise and marketing suffixes (e.g. `— купить в интернет-магазине Ozon`, `на маркетплейсе Wildberries`, `объявление на Авито`).
  - `parse_decimal_price` parses localized positive prices as floats; `parse_price` is the
    legacy whole-unit helper and truncates the fraction. The preview uses the decimal helper.
  - `extract_currency` recognizes supported codes and inline labels; `normalize_currency`
    resolves the currency or falls back to `RUB`. See the pricing notes below.
  - [`derive_store_name`](file:///home/src/wishenka/items/parser.py#L363-L391): Resolves store name via priority: a matching rule with `store_name_overrides_page` (Amazon.es returns `"Amazon"`, AliExpress returns `"AliExpress"` and Temu returns `"Temu"`, ignoring `og:site_name` and brand) $\rightarrow$ OpenGraph `og:site_name` $\rightarrow$ brand $\rightarrow$ [`MarketplaceRegistry.derive_store_name`](file:///home/src/wishenka/items/marketplaces.py#L276) (configured/registered rules take precedence over static fallbacks) $\rightarrow$ `KNOWN_STORES` domain map $\rightarrow$ clean domain.

#### Amazon.es fallback extraction layer (`WISHENKA-410`)

Runs inside `HtmlMetadataExtractor` after the JSON-LD, OpenGraph and Microdata cascades and only
when `MarketplaceRegistry.get_rule(base_url)` resolves to `AmazonEsRule`. Selectors target the
desktop layout:

- **Fills empty fields only**: title, price and image are requested only when the generic
  cascade left them empty. A value found by JSON-LD, OpenGraph or Microdata is never replaced.
- **Title**: `#productTitle` text; otherwise the `<title>` text with a leading `Amazon.es:`
  prefix removed (ignored when nothing but `Amazon.es` is left). For Amazon.es the generic
  "raw `<title>` as the title" step is disabled, so the `Amazon.es: ...` prefix never reaches
  the wish title.
- **Price**: the text of `span.a-price:not(.a-text-price) span.a-offscreen` inside the first
  container that yields any candidate, searched in this order: `#corePrice_feature_div`,
  `#corePriceDisplay_desktop_feature_div`, `#apex_desktop`. Nodes under a `data-a-strike`
  ancestor (struck-through list price) are skipped and duplicates are merged.
- **Ambiguous price becomes empty**: when there is not exactly one candidate, or the single
  candidate looks like a range (`10,00 € - 20,00 €`), `price` stays `None` and the DEBUG event
  `amazon_price_ambiguous` is logged. No candidates at all logs nothing.
- **Image**: `#landingImage` `data-old-hires`, then `src`; `data:` URIs are ignored.
- **Currency**: `normalize_currency(..., default_currency=...)` takes a new keyword-only
  `default_currency` (default `RUB`). For Amazon.es the default is `EUR`. A currency stated by
  the page (JSON-LD, OpenGraph, Microdata, or a symbol or code in the price text) wins over the
  default. Other stores keep `RUB`.
- **Failure isolation**: any exception inside the fallback is logged as `amazon_fallback_skipped`
  (`WARNING`, with traceback) and the layer returns nothing instead of failing the extraction.
- **Store name**: `"Amazon"`, via the rule marker described above.

#### AliExpress strict pricing (`WISHENKA-411`)

AliExpress has no store-specific selectors or fallback layer: it uses only the generic cascade
(JSON-LD, OpenGraph, Microdata, `<title>`). What differs is the pricing policy. The extractor
reads `strict_pricing` of the rule returned by `_lookup_rule(base_url)` (a lazy
`MarketplaceRegistry.get_rule` call that returns `None` only when the import fails). Every other
store keeps the lenient behavior described in the next section. In strict mode a price is shown
only together with an explicit currency; otherwise **both** `price` and `currency` are `None`:

- **Ambiguous price**: when the JSON-LD `offers` tree carries more than one distinct actual price
  (several offers, or `lowPrice` different from `highPrice`; fields `price`, `lowPrice`,
  `highPrice`, `minPrice`, `maxPrice`), no price is taken, `strict_price_dropped` with reason
  `ambiguous_price` is logged, and the OpenGraph and Microdata price steps are skipped too, so a
  later source cannot fill in a guessed price. Title, image and description are still extracted.
- **List prices ignored**: a `priceSpecification` whose `priceType` ends with `ListPrice`,
  `StrikethroughPrice`, `SRP` or `MSRP` (case-insensitive) is removed before the price is read, and
  does not count towards ambiguity. When something was removed, `strict_list_price_ignored` is
  logged.
- **No currency guess**: the JSON-LD price is not paired with a currency recovered from the
  number, and the final currency comes from `explicit_currency(currency_raw, fallback_text=price_raw)`.
  A bare `$`, `¥` or `￥` is not resolved (these fit many currencies). The explicit `US $` form is
  USD, and explicit codes, names and unambiguous symbols (`€`, `£`, `₽`, ...) still resolve. If
  the price or the currency is missing, both are set to `None`; when a price had been parsed but the
  currency is missing, `strict_price_dropped` with reason `ambiguous_currency` is logged.
- **Helpers**: `extract_currency(raw_text, *, allow_ambiguous_symbols=True)` keeps its old
  behavior by default. With `allow_ambiguous_symbols=False` a bare ambiguous symbol returns `None`
  and `US $` becomes `USD`. `explicit_currency` is the strict-mode wrapper over it. In the default
  mode `US $` is still resolved as a plain `$`.
- **`currency: str | None`**: `ExtractedMetadata.currency` and `ItemPreviewDTO.currency` accept
  `None` (the default value is unchanged: `DEFAULT_CURRENCY`). A parsed AliExpress page can
  therefore return `price=None, currency=None`, and the preview API can return `currency: null`.
  Accepted deviation: degraded previews (`anti_bot_challenge`, `not_a_product_link`,
  `redirected_off_product`) are built without a currency argument, so they keep the default
  currency with `price=None`. The preview card template falls back to `DEFAULT_CURRENCY` when
  `preview.currency` is empty. Tracked in [WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459).
- **Logging**: both events are `DEBUG` and carry only `url_domain` and a reason code, never a
  price, a currency or a product id.

#### Temu strict pricing (`WISHENKA-412`)

`TemuRule` sets `strict_pricing = True`, so the extractor applies exactly the policy of *AliExpress
strict pricing* above (ambiguous price, ignored list prices, no currency guess, price and currency
emptied together, the same two `DEBUG` events). Temu has no selectors or fallback layer either:
only JSON-LD, OpenGraph, Microdata and `<title>` are used. There is no Temu-specific parsing code.
The raw `<title>` is still used as a title (see *Known limitations of Temu support*).

#### Miravia bound-offer strict pricing & nullable currency (`WISHENKA-413`)

`MiraviaRule` sets `strict_pricing = True`, `strict_number_format = True`,
`strict_offer_currencies = True`, and `require_bound_offer = True`. When `require_bound_offer` is
`True`, `HtmlMetadataExtractor.extract` replaces generic JSON-LD/OpenGraph/Microdata price
extraction with `_bound_offer_price(soup, base_url)`:

- **No query or fragment**: if `base_url` contains any query string or fragment, `_bound_offer_price`
  immediately drops price and currency (`None, None`) and logs `bound_offer_price_dropped` with
  `reason="query_or_fragment"`.
- **Bounded JSON-LD `Product` / `Offer` binding**: traverses `<script type="application/ld+json">`
  with a budget of `200` nodes, `depth <= 16`, and list length `<= 200` (`jsonld_budget_or_depth` /
  `jsonld_parse_error` on failure). Requires exactly one `Product` node, no unbound `Offer` nodes
  outside `Product.offers`, and every offer to be `@type == "Offer"` with `offer.get("url") == base_url`
  (`product_or_offer_unbound` / `offer_url_or_value_invalid`). `AggregateOffer` is not accepted.
- **Strict number format & single currency (`_bound_price_value`)**: ignores list/strikethrough/SRP/MSRP
  `priceSpecification` entries, requires an explicit currency (`explicit_currency`), rejects
  ambiguous 3-decimal-digit strings (`0*[1-9]\d*[.,]\d{3}`) and 4+ comma decimal digits
  (`\d+,\d{4,}`), and requires all offers and price fields to agree on a single `(number, currency)`
  pair.
- **Nullable `currency` & explicit empty currency handling**:
  - `ItemPreviewDTO.currency` is `str | None = DEFAULT_CURRENCY`. For `MiraviaRule`,
    `ItemPreviewService.fetch_preview` sets `missing_currency = None` (instead of `DEFAULT_CURRENCY`)
    on `invalid_url`, `not_a_product_link`, `redirected_off_product`, `anti_bot_challenge`, and
    fetch/HTTP/timeout fallbacks when no currency is known.
  - `CreateItemDTO.currency` uses `default_factory=_create_currency_default`, returning `None` when
    `link` matches `MiraviaRule` and `DEFAULT_CURRENCY` otherwise; `validate_currency_for_price`
    rejects `price is not None` with empty or `None` `currency`.
  - Wishlist schemas (`wishenka/wishlists/schemas.py`) and `wl_items.currency` (guarded SQLite
    migration `allow_missing_currency`, see [`doc/dev/migrations.md`](migrations.md)) accept `None`.
  - Web UI (`partials/item_preview_card.html`, `partials/item_edit_modal.html`,
    `wishenka/web/routes/items_ui.py`) and Telegram bot (`wishenka/bot/capture.py`) preserve
    explicit empty currency (`""` / `None`) for Miravia instead of silently defaulting to
    `DEFAULT_CURRENCY` (`RUB`).

#### International prices and currency

`HtmlMetadataExtractor.extract(html, base_url)` selects the first valid positive JSON-LD offer
price, including offer lists, nested offers, and `priceSpecification`. It pairs the selected price
with its offer currency; an inline currency in that price takes precedence over unrelated
OpenGraph currency metadata. If no usable JSON-LD price is found, OpenGraph and then microdata
can supply it. `price`, `lowPrice`, `minPrice`, `highPrice`, and `maxPrice` are checked in that
order. Invalid, zero, and negative offer prices are skipped.

`parse_decimal_price(value)` accepts finite positive numbers and localized price strings. It
handles decimal commas and dots, grouped thousands, and Unicode spaces. With a single separator
and exactly three trailing digits, a nonzero integer prefix is interpreted as thousands grouping;
a zero prefix is interpreted as a fractional amount. This is an intentional default where the
source does not provide locale information. `parse_price(value)` remains available for callers
that need integer units and truncates the fractional part; do not use it for a preview price.

`extract_currency(text)` recognizes codes, names, and symbols for `RUB`, `USD`, `EUR`, `KZT`,
`BYN`, `CNY`, `GBP`, `JPY`, `TRY`, `GEL`, and `AMD`. `normalize_currency` accepts a separate
currency and optional `fallback_text` containing the price. An unqualified `¥` defaults to CNY;
an explicit JPY or CNY marker disambiguates it. An unrecognized currency defaults to `RUB`.
Aliases, known stores, and recognized implicit URL suffixes are static lists in the parser and
classifier, rather than environment settings.

For example:

```python
from wishenka.items.parser import extract_currency, parse_decimal_price

assert parse_decimal_price("1.299,99 €") == 1299.99
assert parse_decimal_price("0,50 €") == 0.5
assert extract_currency("1.299,99 €") == "EUR"
assert parse_decimal_price("-EUR 25") is None
```

Preview and wish DTOs accept `int | float | None`: whole amounts remain integers and fractional
amounts pass through quick-add, edit, storage, and the gift-giver view. The existing SQLite
`wl_items.price` column has INTEGER affinity, but SQLite stores non-integral numeric values as
REAL; existing integer records remain compatible and no migration is required for SQLite. These
are major currency units, not integer minor units. Python floats and SQLite REAL use binary
floating point, so callers requiring exact decimal accounting must not treat this representation
as a fixed-point ledger. The edit form offers all supported currencies and preserves a previously
stored unknown currency as an option.

For troubleshooting, inspect `metadata_extraction_completed`, `inline_currency_extracted`,
`currency_fallback_default`, `jsonld_price_specification_extracted`, and
`jsonld_aggregate_offer_extracted` logs. Offer diagnostics contain parsed numeric values and
recognized currency, not raw merchant offer content. If a preview falls back to RUB, check the
source currency and supported aliases. If separators are ambiguous, compare the source locale
with the deterministic rules above. Run the focused regression suite with
`make test` or `.venv/bin/pytest tests/test_international_currency_parsing.py`; the latter covers
localized numbers, currency labels, JSON-LD offers, and the preview path.

#### Bounded JSON-LD traversal and type memoization

Product discovery and `@type` checking in [`wishenka/items/parser.py`](file:///home/src/wishenka/items/parser.py)
use lazy iterator frames so temporary traversal stack storage depends only on depth, never on
list or object width:

- **Product discovery (`_walk_jsonld_products`, `_find_jsonld_products`)**:
  - `_find_jsonld_products(data)` delegates to `_walk_jsonld_products(data)[0]` and preserves
    `@graph`-first order: for each `dict`, a `list` or `dict` `@graph` value is traversed first
    (logging `jsonld_graph_traversal` at `DEBUG` with `graph_items_count`), then the `dict`
    itself is evaluated, and finally its non-`@graph` values are traversed in insertion order.
  - Instead of copying `dict.items()` or pushing all siblings eagerly, traversal pushes lazy
    `("iterate", iter(...), depth)` frames and at most one deferred `("process", node, depth)`
    record per active `dict`. Across depths `0..128` plus one depth-`129` child, pending stack
    records are bounded at `<= 262`, independent of container width.
  - Non-process visits consume `1` of the `20,000`-visit budget (`"iterate"` and `"process"`
    bookkeeping consume `0`). Before every logical pop—including before a deferred `"process"`
    action—the loop stops immediately when `visited >= 20_000`. Nodes at depth `128` remain
    visitable and may enqueue depth-`129` children, which consume `1` visit and skip descending
    (`depth > 128`). Earlier results (up to `20,000` matching `dict` references) are retained; if
    `depth > 128` or pending stack frames remain at exit, `jsonld_discovery_limit` is logged at
    `DEBUG` with `visited_nodes`.
- **Lazy `@type` inspection (`_walk_product_type`, `_is_product_type`)**:
  - `_is_product_type(type_val)` delegates to `_walk_product_type(type_val)[0]`, inspecting only
    `str` values and nested `list` containers left-to-right (`dict` and other values are
    non-matching leaves).
  - Nested lists use lazy `("iterate", iter(value), depth + 1)` frames, bounding pending stack
    records to `<= 131` frames regardless of list width, and stop immediately on the first `str`
    whose stripped lowercase value is `"product"` or ends with `"/product"`.
  - Applies the same `20,000`-visit and depth-`128` limits; hitting either limit without an
    earlier match emits `jsonld_type_limit` at `DEBUG` with `visited_nodes` and records
    `visited` in `_type_limit_collector` when active.
- **Discovery-local `@type` memoization and telemetry replay**:
  - Each `_walk_jsonld_products` invocation allocates a fresh `memo` capped at `20,000` entries
    and never shares it across `<script>` blocks, invocations, or requests.
  - Scalar `@type` values (`str`, `int`, `float`, `bool`, `None`) use key
    `(type(type_val), type_val)`. `list`-valued `@type` values use `("list", id(type_val))` while
    retaining a strong reference to `type_val` inside `memo` for the duration of the walk so
    `id()` values cannot be recycled mid-traversal; non-scalar/non-list objects (such as `dict`)
    bypass memoization. Because `json.loads()` creates distinct `list` instances per JSON array,
    list-identity memoization deduplicates shared in-process `list` references rather than
    structurally equal distinct JSON arrays, and assumes inputs do not mutate during traversal.
  - Each uncached candidate retains its own `20,000`-visit `@type` budget so earlier wide types
    never starve later candidates; for fetched HTML within the configured response-size
    limit (2 MB by default), `json.loads()` yields a strict tree whose total nodes across scripts are bounded
    linearly by the response bytes.
  - On a memo miss, `_walk_jsonld_products` captures limit-hit `visited_nodes` via the
    `_type_limit_collector` `ContextVar` around `_is_product_type(type_val)`. On a memo hit whose
    first evaluation hit a limit, it replays `jsonld_type_limit` at `DEBUG` with the recorded
    `visited_nodes` without re-traversing `@type`.
- **Diagnostics and verification**:
  - `HtmlMetadataExtractor._jsonld_traversal_diagnostics(walk, data)` runs `"discovery"` or
    `"type"` and returns `(result, peak_pending)` from the live stack length for per-invocation
    bounds assertions.
  - Deterministic offline checks live in
    [`tests/test_jsonld_traversal_bounds.py`](file:///home/src/tests/test_jsonld_traversal_bounds.py)
    (`pytestmark = pytest.mark.timeout(30)`), verifying lazy `CountingList` / `CountingDict`
    reads, bounded `tracemalloc` traversal memory (`< 512 KiB`), exact `20,000`-visit and
    depth-`128` boundaries, `@graph`-first ordering, `<= 262` / `<= 131` pending-record bounds,
    discovery-local memoization, and `DEBUG` telemetry without raw payload leaks. Run with
    `.venv/bin/pytest tests/test_jsonld_traversal_bounds.py`.

### 6. Link Preview Orchestrator & Graceful Fallback [`ItemPreviewService`](file:///home/src/wishenka/items/service.py#L67-L532)

Located in [`wishenka/items/service.py`](file:///home/src/wishenka/items/service.py).

Asynchronous facade orchestrating input classification, URL cleaning, policy-aware secure fetching, anti-bot detection, and graceful degradation:
- Accepts optional `url_metadata_service`, `client`, `cache`, `routes`, and keyword-only `settings: Settings | None = None` or `policy: SSRFPolicy | None = None` in `__init__`:
  - When `settings` or `policy` is supplied, resolves `self.policy = resolve_ssrf_policy(settings=settings, policy=policy)` and logs `ssrf_policy_configured` (`DEBUG`).
  - Otherwise, inherits `url_metadata_service.policy` only when `isinstance(getattr(url_metadata_service, "policy", None), SSRFPolicy)` (preserving `MagicMock` compatibility for injected test doubles), or falls back to `resolve_ssrf_policy()`.
  - When `url_metadata_service` is `None`, creates `UrlMetadataService(timeout=DEFAULT_TIMEOUT, policy=self.policy)`.
- Wired with application `Settings` across all runtime entrypoints:
  - [`create_app`](file:///home/src/wishenka/web/app.py#L161-L289) passes `settings=settings` to [`safe_direct_route(limits=limits, settings=settings)`](file:///home/src/wishenka/web/app.py#L185) and [`ItemPreviewService(..., settings=settings)`](file:///home/src/wishenka/web/app.py#L189-L193).
  - [`preview_item_input`](file:///home/src/wishenka/web/routes/items_ui.py#L479-L481) falls back to `ItemPreviewService(settings=getattr(request.app.state, "settings", None))` when `app.state.item_preview_service` is not set.
  - [`wishenka.bot.__main__.run()`](file:///home/src/wishenka/bot/__main__.py#L63-L103) passes [`ItemPreviewService(settings=settings)`](file:///home/src/wishenka/bot/__main__.py#L85) into bot `Dependencies`.
- Invokes `UniversalInputClassifier.classify(raw_input)`:
  - For `PLAIN_TEXT`, returns manual entry preview immediately without network activity.
  - For `EXPLICIT_URL`, `IMPLICIT_URL`, and `COMPOSITE_SHARE`, first rejects a link that is `url_truncated` or for which [`sanitize_link`](file:///home/src/wishenka/items/ssrf.py#L123-L129) returns `None` (see *Rejected links* below).
  - Otherwise cleans the link with `MarketplaceRegistry.clean_url` (tracking parameters, plus rule-specific canonicalization such as Amazon.es) and applies `sanitize_link` to the result. Every `ItemPreviewDTO.url`, including success, comes from that sanitized link, as do the initial `url_domain` and `store_name`. The fetch and the cache key keep the original link, so a link with credentials is still blocked (`ssrf_blocked`).
  - **Product-link guard (`WISHENKA-411`)**: the service looks up the rule for the cleaned link. When it is a `BaseMarketplaceRule` with `requires_product_url` (AliExpress, Temu, Miravia, El Corte Inglés, PcComponentes), the source product id is `product_identity(cleaned link)`; the resulting non-product and redirect checks are described under *Product-link checks*. Other stores are unaffected. When `require_bound_offer` is `True` (Miravia) and `target_url != response_url` after redirects, `ItemPreviewService` also clears extracted `price` and `currency` to `None` and logs `bound_offer_price_cleared` (`INFO`, `reason="response_url_mismatch"`).
  - After a response (success, anti-bot, HTTP error or metadata parsing failure), `url_domain` and `store_name` are derived from the host of the final response URL after redirects, falling back to the values from the sanitized link. On success, `extracted.store_name` from the page takes priority.
- **Rejected links (`fallback_reason="invalid_url"`)**:
  - Returned before `clean_url`, the cache and any network access: `url=None`, `store_name=None`, `is_fallback=True`, and `title=classification.residual_text` (`None` for a truncated link).
  - Logs `item_preview_invalid_url` (`WARNING`) without the link, domain, residual text or exception text.
  - Applies to any uncleanable link, with or without credentials (for example `https://host:abc/x`).
- **Product-link checks (`WISHENKA-411`, AliExpress; `WISHENKA-412`, Temu)** (rules with `requires_product_url`). The text below describes AliExpress; Temu follows the same logic with its own `product_identity` (numeric id from the slug or `goods.html` form) and store name `Temu`:
  - **Non-product link (`fallback_reason="not_a_product_link"`)**: when `product_identity(cleaned link)` is `None` (home page, search, a path without a valid id, an id of the wrong length), the service returns before the cache lookup and before any network or DNS access. The DTO has `url` = the sanitized cleaned link, the store name derived from it (`AliExpress`), `title=classification.residual_text`, `is_fallback=True`, no price, and the default currency. It logs `item_preview_non_product_link` (`INFO`).
  - **Redirect off the product (`fallback_reason="redirected_off_product"`)**: after the response URL is known and before the anti-bot scan, `product_identity(response_url)` must equal the source id. The check runs on a fresh fetch and on a preview-cache hit alike (the cached final URL is compared). A redirect to the home page, a login host, `m.aliexpress.com`, a `/_____tmd_____/punish` page or another product id degrades with the cleaned source link and store name kept, `title=classification.residual_text`, and `item_preview_redirect_rejected` (`WARNING`). A redirect between the five hosts to the same id (for example `www.aliexpress.com` to `aliexpress.ru`, optionally with a trailing slash or query) is followed normally. SSRF validation still applies to every hop.
  - The off-list target is still requested and read before it is discarded, and the check does not run on the HTTP error branch (`403`, `429`, `503` after a redirect); see *Known limitations of AliExpress support*.
  - **Store name**: `AliExpress` is forced by the rule marker over `og:site_name` and brand on the five hosts; other AliExpress hosts keep the page-provided name.
  - **Temu specifics (`WISHENKA-412`)**: the identity is the numeric id only, so a redirect to the same id with another slug, a locale prefix, or between `temu.com` and `www.temu.com` is accepted, while a redirect to `m.temu.com`, another host, the home page or another id degrades with `redirected_off_product`. A link with an unsafe slug is `not_a_product_link`. `Temu` is forced as the store name on the two hosts; links on other Temu hosts have no rule and keep the generic name (page-provided or `derive_store_name`, never forced to `Temu`).
- **Anti-Bot Challenge & WAF Detection**:
  - Inspects upstream HTTP status codes: HTTP 403 Forbidden, HTTP 429 Too Many Requests, and HTTP 503 Service Unavailable.
  - Scans HTML bodies (including `200 OK` responses) against [`CHALLENGE_SIGNATURES`](file:///home/src/wishenka/items/service.py#L40-L64):
    - Cloudflare challenges: `_cf_chl_opt`, `challenge-running`, `just a moment...`, `cf-mitigated`, `turnstile`, `checking your browser`.
    - Generic WAFs: `access denied`, `waf`, `ddos-guard`.
    - Qrator anti-bot shield: `qrator`, `qrator_jsid`, `qrator-js`.
    - Russian marketplace anti-bot and CAPTCHA screens (`WISHENKA-97`): `доступ ограничен`, `доступ временно ограничен`, `почти готово`, `проверка браузера`, `подтвердите, что запросы отправляли вы, а не робот`, `smartcaptcha`, `showcaptcha` (Yandex SmartCaptcha), `firewall-container` (Avito IP firewall), `antibot-challenge`, `ozon-captcha`, `fab_chlg` (Ozon / Wildberries / Megamarket).
    - AliExpress anti-bot pages (`WISHENKA-411`): `_____tmd_____` (punish page path and element id), `x5secdata` and `baxia-dialog`. These tokens come from general descriptions of AliExpress protection and were not confirmed against a real response (see *Known limitations of AliExpress support*).
    - Temu (`WISHENKA-412`): **no Temu-specific signatures were added.** Temu protection is detected only by an HTTP `403`/`429`/`503` status or by the generic signatures above. A `200 OK` protection page without any known token is processed as a normal page and, because the raw `<title>` is used, yields a junk title with an empty price (see *Known limitations of Temu support*).
    - Miravia (`WISHENKA-413`): **no Miravia-specific signatures were added.** Protection is detected only by HTTP `403`/`429`/`503` or the generic signatures above; fallback previews keep `currency=None` and `price=None`.
    - El Corte Inglés (`WISHENKA-414`): **no El Corte Inglés-specific signatures were added.** Protection is detected only by HTTP `403`/`429`/`503` or the generic signatures above.
    - PcComponentes (`WISHENKA-415`): **no PcComponentes-specific signatures were added.** Protection is detected only by HTTP `403`/`429`/`503` or the generic signatures above.
    - Amazon robot-check pages (`WISHENKA-410`): `validatecaptcha` (the `/errors/validateCaptcha` form), `api-services-support@amazon`, `enter the characters you see below` (English) and `introduce los caracteres` (Spanish). Matching is a case-insensitive substring search over the body.
  - Intercepts challenges (both on `403`/`429`/`503` and `200 OK` HTML challenge pages) and emits `item_preview_anti_bot` and `anti_bot_challenge_detected` logs (including `status_code=200` for `200 OK` challenges), returning an `ItemPreviewDTO` with `is_fallback=True`, `fallback_reason="anti_bot_challenge"`, `store_name`, and `title=classification.residual_text` (preventing challenge page `<title>` text from leaking into wish titles).
- **Comprehensive Exception Trap**:
  - SSRF violations and disallowed schemes (`SSRFBlockedError`, `InvalidUrlSchemeError`): `fallback_reason="ssrf_blocked"`.
  - Payload overflow (`> self.policy.max_response_bytes`, default 2 MB): `fallback_reason="response_too_large"`.
  - Upstream timeout (`httpx.TimeoutException`: connect budget exhausted, or a single read, write or pool wait over its limit): `fallback_reason="timeout"`.
  - Web cassette testbench errors ([`CassetteError`](file:///home/src/wishenka/items/exceptions.py#L71) / [`CassetteMissError`](file:///home/src/wishenka/items/exceptions.py#L75)): explicitly re-raised (`except CassetteError: raise`) so unrecorded requests in offline `REPLAY` mode fail immediately instead of being masked as `fallback_reason="http_error"`.
  - Other network / HTTP errors: `fallback_reason="http_error"`.
  - A truncated or uncleanable link never reaches these handlers: `fallback_reason="invalid_url"` (see *Rejected links* above).
  - AliExpress, Temu, Miravia, El Corte Inglés, and PcComponentes product-link checks: `fallback_reason="not_a_product_link"` and `"redirected_off_product"` (see *Product-link checks* above).
- Prevents unhandled 500 errors and ensures Telegram Mini App users always retain access to a functional manual wish entry form, with the residual title and sanitized URL when available.

#### Pooled requests and preview cache

The UI endpoint `POST /web/wishlists/{wishlist_id}/items/preview` uses `WishlistReadRepo`
to load the wishlist and check membership and active status before fetching metadata. Missing,
deleted, or inaccessible lists return 404; archived lists return 409. Rejected requests do not
fetch metadata, and a successful preview does not create an item. Plain text still returns an
empty preview, while fetch failures retain the existing fallback behavior.

The request-scoped repository uses a deferred, query-only read transaction rather than
`BEGIN IMMEDIATE`, so a slow metadata fetch does not hold SQLite's writer reservation or
serialize concurrent previews on that reservation. The read transaction remains open through
the fetch and response handling, then is rolled back and its connection reset by the dependency.
In WAL mode a long-lived read snapshot can delay checkpoints; investigate checkpoint pressure
and fetch latency if the WAL grows during slow previews. This behavior adds no configuration.

The FastAPI lifespan owns one safe direct route (`safe_direct_route(limits=limits, settings=settings)`)
and one `ItemPreviewService` with a `PreviewCache` per application instance. It closes the owned
transport and clears the cache on shutdown and startup failure. Independent application instances
have independent pools, caches, and SSRF policies. Standalone `ItemPreviewService()` calls
resolve the ambient default `SSRFPolicy` and create/close their own direct transport. A per-call
route configuration bypasses the service cache; configured routes partition its keys.

The bounded in-memory cache stores copies of extracted source metadata by cleaned URL. It rebuilds
the preview with the current caller's input and residual text. A plain-text input, failure,
challenge, or fallback is never cached. Each response in a redirect chain must explicitly allow
shared caching with `Cache-Control: public`; query strings, URL credentials, `Set-Cookie`, `Vary`,
authentication challenges, and restrictive cache directives disqualify the chain. Freshness
accounts for origin age and expiry headers. Concurrent misses can still perform duplicate fetches.

Every cache hit revalidates the original and redirect destinations (`cached.urls`) via
[`validate_url`](file:///home/src/wishenka/items/fetcher.py#L70-L99) inside
`with _use_ssrf_policy(self.policy):` against the service's active DNS, CIDR, and scheme rules. If
revalidation fails (for example, a cached `http://` entry under an `https`-only policy or a host
whose IP enters `ssrf_forbidden_cidrs`), the entry is evicted from `self.cache.entries`,
`preview_cache_revalidation_evicted` is logged (`DEBUG`), and the request degrades gracefully to
`fallback_reason="ssrf_blocked"`. Outbound requests reject URL credentials and do not retain or
send cookies; opaque clients and unapproved proxy transports are rejected before dispatch. DNS
resolutions performed by [`resolve_and_validate_host`](file:///home/src/wishenka/items/ssrf.py#L559-L689)
are cached in-memory via [`DNSCache`](file:///home/src/wishenka/items/ssrf.py#L312-L371)
(`DEFAULT_DNS_CACHE_TTL_SECONDS = 60.0`, `DEFAULT_DNS_CACHE_CAPACITY = 512`), keyed by hostname and shared across ports, with per-event-loop
single-flight coalescing ([WISHENKA-94](https://pypost.atlassian.net/browse/WISHENKA-94)) and
cache-hit CIDR revalidation, while outbound connections via
[`SSRFSafeTransport`](file:///home/src/wishenka/items/ssrf.py#L912-L1087) and
[`SSRFSafeNetworkBackend`](file:///home/src/wishenka/items/ssrf.py#L698-L841) pin validated IP
addresses per request and redirect hop to prevent DNS rebinding (TOCTOU;
[WISHENKA-92](https://pypost.atlassian.net/browse/WISHENKA-92)). Both route selection and
connection-layer IP pinning use supported public APIs (`httpx.AsyncBaseTransport` and
`httpcore.AsyncConnectionPool(network_backend=...)`, implemented in
[WISHENKA-284](https://pypost.atlassian.net/browse/WISHENKA-284)).

[`tests/test_url_credentials_domain.py`](file:///home/src/tests/test_url_credentials_domain.py)
(`pytestmark = pytest.mark.timeout(30)`) covers host-only domain parsing, truncation detection and
its ordinary-text cases, store names, the `invalid_url` rejection, sanitized preview URLs, log
redaction, the bot draft and details form titles, and the quick add refusal. It uses fake markers
and forbids DNS. It does not assert the known credential limits listed under
*Privacy & Data Protection Guarantees*.

```bash
make test PYTEST_JOBS=0 PYTEST_ARGS='tests/test_url_credentials_domain.py'
```

#### Supported HTTPX / `httpcore` Dependency Matrix and Pre-Deployment Verification

`pyproject.toml` pins explicit upper and lower bounds for the outbound preview HTTP stack:

| Package    | Supported Range (`pyproject.toml`) | Verified Version | Public API Surface Used |
| ---------- | ---------------------------------- | ---------------- | ----------------------- |
| `httpx`    | `>=0.28.0,<0.29`                   | `0.28.1`         | `AsyncBaseTransport`, `AsyncByteStream`, `create_ssl_context`, `Limits`, `Request`, `Response`, exception hierarchy |
| `httpcore` | `>=1.0.0,<2.0.0`                   | `1.0.9`          | `AsyncConnectionPool(..., network_backend=...)`, `AsyncNetworkBackend`, `AnyIOBackend`, `Request`, `URL`, exception hierarchy (`_HTTPCORE_EXC_MAP`) |

**Pre-deployment dependency-change gate:** Before deploying any `httpx` or `httpcore` version
bump or lockfile update, run the compatibility-matrix and SSRF integration suite:

```bash
make test PYTEST_JOBS=0 PYTEST_ARGS='tests/test_ssrf_supported_integration.py tests/test_ssrf_dns_rebinding.py tests/test_ssrf_configurable_settings.py tests/test_preview_resource_reuse.py tests/test_preview_supported_routes.py'
```

`tests/test_ssrf_supported_integration.py` verifies installed `httpx`/`httpcore` bounds, public
parameter signatures on `httpcore.AsyncConnectionPool.__init__` and `httpx.create_ssl_context`,
`AsyncBaseTransport` / `AnyIOBackend` contracts, `_HTTPCORE_EXC_MAP` coverage, pinned-IP TCP +
TLS SNI + `safe_direct_route` + `aclose()` lifecycle, and structured rejection/mapping/close
observability events. Also run `make check` before merging or deploying dependency updates.

`tests/test_preview_resource_reuse.py` covers cache eligibility and expiry, isolation, lifecycle,
redirect validation, and connection reuse with a local HTTP server. Run it through the repository
test workflow when changing preview transport or cache behavior. Its concurrent cookie test uses
two distinct uncached origin requests and a bounded rendezvous: both must arrive before either is
released, and neither outgoing request may contain a cookie. If the rendezvous fails, check that
the preview route still uses `WishlistReadRepo` and that the test host is not overloaded.

```bash
make test PYTEST_JOBS=0 PYTEST_ARGS='tests/test_preview_resource_reuse.py'
```

`tests/test_ssrf_and_response_limits.py` also exercises IPv6 policy decisions for 6to4, Teredo,
scoped addresses, and equivalent compressed and expanded forms. Offline redirect cases use
controlled DNS and replay responses to check a safe multi-hop chain, rejection of a restricted
later hop before dispatch, and termination of a circular chain at HTTPX's redirect limit. Run the
focused regression module with:

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ssrf_and_response_limits.py -q
```

These tests do not make external network requests. If an address classification changes after a
Python upgrade, inspect the `ipaddress` policy and the configured CIDRs before updating expected
results. Browser-dependent tests in the full suite require Chromium; see
[testing.md](testing.md) for setup and troubleshooting.

### 7. Wish Items Domain Service & Piece Accounting ([`wishenka.wishlists.service`](file:///home/src/wishenka/wishlists/service.py))

Located in [`wishenka/wishlists/service.py`](file:///home/src/wishenka/wishlists/service.py) and [`wishenka/wishlists/models.py`](file:///home/src/wishenka/wishlists/models.py).

Provides transactional domain operations for item lifecycle, piece-by-piece inventory accounting, atomic reordering, safe archiving, and role-based view projection:

- **Piece Accounting Invariants on [`WishItem`](file:///home/src/wishenka/wishlists/models.py)**:
  - `reserved_quantity`: Sum of `quantity` across all reservations in `ACTIVE` or `PURCHASED` status.
  - `available_quantity`: $\max(0, \text{quantity} - \text{received\_quantity} - \text{reserved\_quantity})$.
  - `desired_quantity` / `fulfilled_quantity`: Explicit business aliases for `quantity` and `received_quantity`.
- **Item Creation ([`add_wish_item`](file:///home/src/wishenka/wishlists/service.py#L733))**:
  - Verifies parent wishlist state (mutations blocked on `ARCHIVED` or `DELETED` wishlists via [`WishlistArchivedError`](file:///home/src/wishenka/wishlists/exceptions.py#L18) and [`WishlistDeletedError`](file:///home/src/wishenka/wishlists/exceptions.py#L22)).
  - Checks actor permissions via [`WishlistAccessPolicy.can_add_or_edit_item`](file:///home/src/wishenka/wishlists/service.py#L779).
  - Validates collaborative recipient targeting: if `recipient_user_id` is specified, verifies it exists in active wishlist membership (`{owner_id} | {m.user_id for m in members}`).
  - Automatically calculates next contiguous `display_order = max([it.display_order for it in wl.items], default=-1) + 1`.
  - Emits structured event `item_created`.
- **Item Updates & Reduction Lock Invariant ([`update_wish_item`](file:///home/src/wishenka/wishlists/service.py#L930))**:
  - The in-process `ItemConcurrencyCoordinator` still wraps the check. It is an `asyncio.Lock` on that service instance. A second process does not share it, and the wish-scoped SQLite transaction is what excludes other copies.
  - Rejects mutations on archived items ([`WishlistArchivedError`](file:///home/src/wishenka/wishlists/exceptions.py#L16)).
  - Rejects a quantity below `max(1, received_quantity)` with
    `CannotReduceQuantityBelowReservedError` and `item_quantity_reduction_rejected`. The
    transaction rolls back. The exception name is retained for compatibility; its message
    references only received units.
  - On a reduction where received plus `ACTIVE`/`PURCHASED` reserved units exceed the new
    quantity, preserves promises and queues `item_quantity_overbooked` for distinct eligible
    givers, including an eligible editing co-author. These givers are excluded from the generic
    `item_updated` notice for the same edit. Delivery is asynchronous; see
    [notifications](notifications.md).
  - Computes `quantity_delta` and records modified fields list in structured event `item_updated`.
- **Receipt and promises** (same wish-scoped transaction when the configured store is attached):
  - `record_item_fulfillment` (keyword-only `wishlist_id`) adds `received_quantity`, appends a dated `ReceiptRecord` and drafts the giver notices. The cap is requested minus units already received. It is refused with `QuantityAboveRemainingError` (a `ValueError`) above the cap and `NothingRemainingError` when nothing remains. Receipt does not cancel or complete the promise and is not capped by occupied units. After a successful receipt, occupied plus received may exceed the requested quantity.
  - [`create_reservation`](file:///home/src/wishenka/wishlists/service.py#L1337) and an increase in [`update_reservation_quantity`](file:///home/src/wishenka/wishlists/service.py#L1699) use the free remainder `available_quantity` $= \max(0, \text{requested} - \text{received} - \text{occupied})$. A larger promise raises [`InsufficientQuantityError`](file:///home/src/wishenka/wishlists/exceptions.py#L48). A later promise still uses that remainder after a receipt.
- **Atomic Reordering Protocol ([`reorder_wish_items`](file:///home/src/wishenka/wishlists/service.py#L1044))**:
  - Verifies active wishlist state and caller permissions.
  - Enforces strict 1:1 active permutation integrity:
    1. Zero duplicate IDs allowed (`len(item_ids) == len(set(item_ids))`).
    2. Set equality with active items: `set(item_ids) == {it.id for it in wl.items if not it.is_archived}`.
  - Re-indexes active items contiguously: `item.display_order = order` for `order, it_id in enumerate(item_ids)`.
  - Emits structured event `items_reordered`.
- **Safe Archiving ([`archive_wish_item`](file:///home/src/wishenka/wishlists/service.py#L1130))**:
  - Sets `is_archived = True` and updates `updated_at`.
  - Preserves all active reservations in the database without modification.
  - Hides item from default listings and rejects new reservation or edit attempts.
  - Emits structured event `item_archived` (without reservation counts, preserving the no-presence-leak guarantee).
- **Restoration Semantics ([`restore_wish_item`](file:///home/src/wishenka/wishlists/service.py#L1186))**:
  - Sets `is_archived = False`.
  - Re-inserts item at the end of the active list: `display_order = max(active_orders, default=-1) + 1`.
  - Emits structured event `item_restored`.
- **Surprise Invariant Projections ([`project_wish_item`](file:///home/src/wishenka/wishlists/service.py#L121))**:
  - Strictly distinguishes recipient from gifter contexts using [`WishlistAccessPolicy.is_recipient`](file:///home/src/wishenka/wishlists/policy.py#L115). On a personal list the owner is the recipient of every wish, including a display-name-only wish. On a collaborative list the recipient is `recipient_user_id` only. A display name is never compared to a user.
  - Recipient caller receives [`WishItemRecipientViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L11-L37) with `is_recipient=True` and all reservation/buyer fields stripped. The wish card then omits `.item-giver`.
  - Non-recipient caller receives [`WishItemGifterViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L39-L73) containing `available_quantity`, `is_fully_reserved`, `is_reserved_by_me`, `my_reserved_quantity`, `my_reservation_status`, `my_reservation_id`, `my_latest_reservation_quantity`, and `my_occupying_reservation_count`. The wish-card summary paints giver controls from these fields. See [reservations.md](reservations.md#6-wish-card-giver-controls).

### 8. RESTful Wish Items Controller ([`wishenka.web.routes.items`](file:///home/src/wishenka/web/routes/items.py))

Located in [`wishenka/web/routes/items.py`](file:///home/src/wishenka/web/routes/items.py).

FastAPI APIRouter mounted at `/api/wishlists/{wishlist_id}/items` providing HTTP endpoints for item CRUD, reordering, and archiving:

- **Authentication Injections**:
  - `User = Annotated[AuthenticatedUser, Depends(get_current_user)]`: Enforces authenticated session for mutations (`POST`, `PUT`, `PATCH`).
  - `OptionalUser = Annotated[AuthenticatedUser | None, Depends(get_optional_current_user)]`: Allows anonymous access for public wishlist views while extracting caller credentials for personalized gifter badges when logged in.
- **Transactional Execution Wrapper ([`execute`](file:///home/src/wishenka/web/routes/items.py#L34-L104))**:
  - The handler uses the request `WishlistRepository`. `GET` list (`list_items`)
    and `GET` one wish (`get_item`) use `WishlistReadRepo`
    (`read_transaction`) and do not take the save lock. Shared writes
    (`add_wish_item`, reorder, archive, restore) run on `RepoWishlistOps(repo)`
    inside `WishlistRepo` (`BEGIN IMMEDIATE`).
  - When `item_id` is set, the persistent path is [`WishlistStore.execute_wish`](file:///home/src/wishenka/wishlists/store.py#L942). `update_item` (`PATCH`) passes the item id. That wish-scoped path translates a timed-out SQLite lock to [`InventoryBusyError`](file:///home/src/wishenka/wishlists/exceptions.py#L52) before a generic storage `RuntimeError`. Reservations and receipts stay on `execute_wish`.
  - Maps domain exceptions to standard HTTP error responses. The 503 body is the exception text (`The wish was busy and the attempt changed nothing`). It names no gifter.
    - [`InventoryBusyError`](file:///home/src/wishenka/wishlists/exceptions.py#L52) $\rightarrow$ **`503 Service Unavailable`** (`event="item_inventory_busy"`, plus `item_id` when the route passed one).
    - [`WishlistNotFoundError`](file:///home/src/wishenka/wishlists/exceptions.py#L12), [`WishlistDeletedError`](file:///home/src/wishenka/wishlists/exceptions.py#L20), [`ItemNotFoundError`](file:///home/src/wishenka/wishlists/exceptions.py#L32) $\rightarrow$ **`404 Not Found`** (`event="item_not_found"`).
    - [`PermissionDeniedError`](file:///home/src/wishenka/wishlists/exceptions.py#L8) $\rightarrow$ **`403 Forbidden`** (`event="item_permission_denied"`).
    - [`WishlistArchivedError`](file:///home/src/wishenka/wishlists/exceptions.py#L16), [`CannotReduceQuantityBelowReservedError`](file:///home/src/wishenka/wishlists/exceptions.py#L44), `NothingRemainingError` $\rightarrow$ **`409 Conflict`** (`event="item_conflict"`).
    - `ValueError` (whitespace titles, invalid reorder permutations, a recipient who is not a member) $\rightarrow$ **`400 Bad Request`** (`event="item_validation_error"`). The receipt route does not use this table: it maps its own closed refusals (see [gift-receipt.md](gift-receipt.md)). `NothingRemainingError` (archive or restore of a fully received wish) joins the `409` group here.

### 9. Relational Persistence & Ordering Index ([`wl_items`](file:///home/src/wishenka/wishlists/store.py))

Located in [`wishenka/wishlists/db_models.py`](file:///home/src/wishenka/wishlists/db_models.py), [`wishenka/wishlists/store.py`](file:///home/src/wishenka/wishlists/store.py), and [`wishenka/wishlists/repository.py`](file:///home/src/wishenka/wishlists/repository.py):

- **Column**: `display_order INTEGER NOT NULL DEFAULT 0` on table `wl_items`.
- **Index**: `CREATE INDEX idx_wl_items_order ON wl_items(wishlist_id, display_order)` (a plain `CREATE INDEX` run once by the `add_item_order_index` revision).
- **Schema Migration**: The column and the index are created by the Alembic revisions `add_display_order` and `add_item_order_index` (see [migrations.md](migrations.md)). `WishlistStore.initialize()` brings the database to the Alembic head on startup; a legacy database that lacks them is stamped at the matching revision and upgraded without rewriting rows. The old runtime `ALTER TABLE` is removed.
- **Deterministic Ordering**: Repository selects sort by `ORDER BY display_order ASC, id ASC`.

#### Wish-scoped inventory transaction

Inventory changes for one wish share the SQLite file across service copies. The exclusion is a wish-scoped WAL write on the wishlist engine. Redis is not part of this path. `ItemConcurrencyCoordinator` keeps an in-process `asyncio.Lock` per item on the service instance that owns it. `execute_wish` builds a fresh `WishlistService` for the loaded wish, so that lock is not shared with another process or another request. The quantity rules still run inside the SQLite transaction.

[`_configure_immediate_transactions`](file:///home/src/wishenka/wishlists/store.py#L48-L68) attaches to `engine.sync_engine`:

- On `connect`, `isolation_level = None` so the sqlite3 driver does not emit its own `BEGIN`. The same connect sets `PRAGMA foreign_keys=ON` and `PRAGMA busy_timeout=5000`. `PRAGMA journal_mode=WAL` is persistent database state and is selected once by the migration startup, not by this hook (see [migrations.md](migrations.md)).
- On `begin`, the listener sets `PRAGMA busy_timeout=5000` and then emits
  `BEGIN IMMEDIATE` when the connection is not `read_only`. This inventory
  path calls `Connection.begin()` without that flag. A one-wishlist opening
  uses `read_transaction`, so the same listener emits plain `BEGIN`.

[`_immediate`](file:///home/src/wishenka/wishlists/store.py#L1262-L1273) opens a connection, calls `await conn.begin()`, runs the work, and `COMMIT`s. Any `BaseException` rolls the transaction back when it is still open, then re-raises. A failed attempt leaves the wish at the last commit.

[`execute_wish`](file:///home/src/wishenka/wishlists/store.py#L942-L997) requires exactly one of `item_id` or `reservation_id`. Inside that transaction it:

1. Resolves `reservation_id` with `SELECT wish_item_id FROM wl_reservations WHERE id = :reservation_id` ([`_resolve_wish_item_id`](file:///home/src/wishenka/wishlists/store.py#L999-L1014)). A missing row raises `ReservationNotFoundError` before any write.
2. Loads the parent wishlist with its members, the one item, that item's reservations, and the `reservation` counter ([`_load_wish`](file:///home/src/wishenka/wishlists/store.py#L1016-L1166)). The wishlist carries `owner_id`, `is_collaborative`, and the member rows that `is_recipient`, `resolve_context`, and `submit_edit_item` read. Other wishes are not loaded.
3. Runs the domain operation on that partial service. The service has no store, so the method body runs in memory inside the open transaction.
4. Persists changed rows only ([`_persist_wish`](file:///home/src/wishenka/wishlists/store.py#L1168-L1219)): the item row when its state changed, reservations that are new or changed, and the reservation counter when it changed. It does not call `_write`. Unchanged rows, other wishes, members, favorites, and view history stay untouched.

The configured `WishlistService` sends these methods through `execute_wish` via
`_transactional`: `create_reservation`, `update_wish_item`, and
`record_item_fulfillment` (by `item_id`); `cancel_reservation`,
`update_reservation_quantity`, `mark_reservation_purchased`, and
`revert_reservation_to_active` (by `reservation_id`). Shared names in
`_SHARED_REPOSITORY_METHODS` forward through `WishlistStore.run_repository`.
`get_wish_item` and `list_wish_items` are one-wishlist openings and forward
through `run_repository_read`. `update_wishlist_settings` and
`transfer_ownership` still use the snapshot `execute`. `is_favorite` is a
read opening and does not.

`SQLITE_BUSY` after `busy_timeout` is recognized on the driver error, its
`orig`, or its cause (`sqlite_errorcode` low byte `SQLITE_BUSY`, or the text
`database is locked` / `database is busy`).
[`_raise_for_storage_error`](file:///home/src/wishenka/wishlists/store.py#L167-L205)
logs `wishlist_inventory_busy` and raises `InventoryBusyError`. The default
text is `The wish was busy and the attempt changed nothing`. A non-busy
`SQLAlchemyError` logs `wishlist_inventory_rolled_back` at `ERROR` only when
the wish key is present (`item_id`, `reservation_id`, or `operation` on that
helper) and becomes `RuntimeError` (`Wishlist storage operation failed`).
[`WishlistStore.execute`](file:///home/src/wishenka/wishlists/store.py#L1221)
calls the helper with no `item_id`, `reservation_id`, or `operation`. That
branch logs `wishlist_store_error` at `ERROR`. A full-snapshot `execute`
omits the id and the operation. A `WishlistError` or `ValueError` from the
domain method is rolled back, logged as `wishlist_inventory_rolled_back` at
`WARNING`, and re-raised unchanged. `wishlist_inventory_committed` is written
only after `COMMIT`.

### 10. TMA HTMX Wish Items UI Controller & Partials ([`wishenka.web.routes.items_ui`](file:///home/src/wishenka/web/routes/items_ui.py))

Located in [`wishenka/web/routes/items_ui.py`](file:///home/src/wishenka/web/routes/items_ui.py) with templates in [`wishenka/web/templates/`](file:///home/src/wishenka/web/templates/).

Provides server-rendered HTML views and HTMX partials mounted at `/web/wishlists/{wishlist_id}` for the Telegram Mini App:

- **Wishlist Detail View ([`wishlist_detail.html`](file:///home/src/wishenka/web/templates/wishlist_detail.html))**:
  - Served at `GET /web/wishlists/{wishlist_id}` ([`view_wishlist_detail`](file:///home/src/wishenka/web/routes/items_ui.py#L108)).
  - Computes `can_edit_wishlist = WishlistAccessPolicy.can_add_or_edit_item(ctx, wl)` (`True` only for `OWNER`, `ADMIN`, or `MEMBER` when `wishlist.status == WishlistStatus.ACTIVE`).
  - Conditionally renders `#quick-add-bar` and the per-card `.btn-edit-item` button only when `can_edit_wishlist` is true, completely isolating guests, gifters, and archived wishlists from mutation controls.
- **Universal Quick Add Bar ([`partials/item_quick_add.html`](file:///home/src/wishenka/web/templates/partials/item_quick_add.html), [`partials/item_quick_add_input.html`](file:///home/src/wishenka/web/templates/partials/item_quick_add_input.html))**:
  - Fixed bottom bar (`.quick-add-container` in [`miniapp.css`](file:///home/src/wishenka/web/static/miniapp.css#L313) with `bottom: var(--quick-add-keyboard-offset, 0px)`, `env(safe-area-inset-bottom)`, and `44px` minimum touch targets). `trackQuickAddViewport()` in [`app.js`](file:///home/src/wishenka/web/static/app.js#L299) updates `--quick-add-keyboard-offset` from `window.visualViewport` (`resize` and `scroll`) so the bar stays visible above the mobile virtual keyboard.
  - Input `#quick-add-input` is defined once in `partials/item_quick_add_input.html` (included with `oob=false` in `partials/item_quick_add.html` and `oob=true` in `partials/item_oob_resets.html`) and triggers `hx-post="/web/wishlists/{{ wishlist.id }}/items/preview"` with `hx-trigger="input changed delay:500ms, paste"`, rendering into `#quick-add-preview-target`.
  - Button `#btn-quick-details` («Подробнее») triggers `hx-get="/web/wishlists/{{ wishlist.id }}/items/new"` with `hx-include="#quick-add-form"` to open the creation bottom-sheet modal prepopulated with current input or scraped metadata.
  - Button `#btn-quick-add` («Добавить») submits `#quick-add-form` to `POST /web/wishlists/{{ wishlist.id }}/items/quick` (`hx-target="#items-list"`, `hx-swap="beforeend"`).
- **Live URL Preview Card ([`partials/item_preview_card.html`](file:///home/src/wishenka/web/templates/partials/item_preview_card.html))**:
  - Rendered by [`preview_item_input`](file:///home/src/wishenka/web/routes/items_ui.py#L143) (`POST /web/wishlists/{wishlist_id}/items/preview`).
  - If `UniversalInputClassifier.classify(raw_input)` returns `InputType.PLAIN_TEXT`, returns an empty `200 OK` body without network calls.
  - For URLs, calls `ItemPreviewService.fetch_preview(raw_input)` and renders product thumbnail, store badge (`preview.store_name`), cleaned title, price/currency, hidden `<input>` fields (`link`, `price`, `currency`, `image_url`, `store_name`, `title`), and a dismiss button (`✕`).
  - When `preview.is_fallback` is true (or `preview.title` is missing), renders a graceful fallback state preserving the sanitized URL and store badge while providing an inline text input for manual title entry.
  - For `invalid_url`, `preview.url` is `None`, so the card has no hidden `link` field and no store badge.
- **Quick add title fallback ([`quick_add_item`](file:///home/src/wishenka/web/routes/items_ui.py))**:
  - A submitted `title` is used as typed. If it is empty, the whole `raw_input` becomes the title, **except** when `classify(raw_input).url_truncated` is true.
  - In that case the request is refused with the existing empty-title response: `400`, localized `web.item.empty_title` in `#list-notice`, `ui_item_quick_add_validation_error` with `reason="empty_title"`. Nothing is stored and the typed text stays in the quick-add input.
  - A typed title is saved as before; without a submitted `link` field, the item has no link.
  - The raw-input fallback is otherwise unchanged and can still save credentials ([WISHENKA-397](https://pypost.atlassian.net/browse/WISHENKA-397)).
- **HTMX Out-of-Band (`hx-swap-oob`) DOM Updates ([`partials/item_oob_resets.html`](file:///home/src/wishenka/web/templates/partials/item_oob_resets.html))**:
  - Centralized in [`_render_item_oob_resets`](file:///home/src/wishenka/web/routes/items_ui.py#L209) (`wishenka/web/routes/items_ui.py`), which renders `partials/item_oob_resets.html` with boolean/ID flags (`clear_preview`, `reset_quick_add`, `delete_empty_placeholder`, `close_modal`, `delete_card_id`) instead of hardcoded HTML literals in Python routes.
  - Upon item creation in [`quick_add_item`](file:///home/src/wishenka/web/routes/items_ui.py#L499) (`POST /web/wishlists/{wishlist_id}/items/quick`) or [`submit_new_item`](file:///home/src/wishenka/web/routes/items_ui.py#L734) (`POST /web/wishlists/{wishlist_id}/items/new`), `_render_created_item_response` returns `201 Created` containing the rendered [`partials/item_card.html`](file:///home/src/wishenka/web/templates/partials/item_card.html) alongside four OOB swap fragments from `_render_item_oob_resets`:
    1. `<div id="quick-add-preview-target" hx-swap-oob="innerHTML"></div>` (clears preview card).
    2. `<input type="text" id="quick-add-input" ... value="" hx-swap-oob="true" />` (included from `partials/item_quick_add_input.html` with `oob=true`, clearing the value while keeping HTMX attributes).
    3. `<div id="empty-items-placeholder" hx-swap-oob="delete"></div>` (removes empty list banner).
    4. `<div id="item-modal-container" hx-swap-oob="innerHTML"></div>` (closes creation modal if open).
  - `edit_item_ui`, `archive_item_ui`, and `restore_item_ui` also delegate their OOB resets (`close_modal`, `delete_card_id`, `delete_empty_placeholder`) to `_render_item_oob_resets`.
- **Detailed Creation & Edit BottomSheet Modal ([`partials/item_edit_modal.html`](file:///home/src/wishenka/web/templates/partials/item_edit_modal.html))**:
  - Served in creation mode (`is_edit=False`) by [`get_new_item_modal`](file:///home/src/wishenka/web/routes/items_ui.py#L638) (`GET /web/wishlists/{wishlist_id}/items/new`) and submitted to [`submit_new_item`](file:///home/src/wishenka/web/routes/items_ui.py#L734) (`POST /web/wishlists/{wishlist_id}/items/new`). On `400 Bad Request` validation errors (form parsing/empty title or domain `ValueError`), [`_render_item_modal_error`](file:///home/src/wishenka/web/routes/items_ui.py#L172) (`is_edit=False`) re-renders `partials/item_edit_modal.html` with `HX-Retarget: #item-modal-container` and `HX-Reswap: innerHTML`, preserving all user-submitted fields and collaborative recipient options/selection while displaying a localized `[role="alert"]` banner.
  - Served in edit mode (`is_edit=True`) by [`get_edit_item_modal`](file:///home/src/wishenka/web/routes/items_ui.py#L891) (`GET /web/wishlists/{wishlist_id}/items/{item_id}/edit`).
  - Sets the quantity input and stepper minimum to `max(1, received_quantity)` without
    rendering a reservation-based minimum or booking hint.
  - Enforces **HTTP 409 Error Recovery**: if [`submit_edit_item`](file:///home/src/wishenka/web/routes/items_ui.py#L543) (`POST /web/wishlists/{wishlist_id}/items/{item_id}/edit`) catches `CannotReduceQuantityBelowReservedError`, it re-renders `partials/item_edit_modal.html` with status `409 Conflict`, displaying a localized error alert while preserving all user-submitted form fields (`submitted_form`).
  - Enforces **HTTP 503 retry**: the same handler saves through `execute_wish`. `InventoryBusyError` re-renders that modal with status `503 Service Unavailable` and the sentence `The wish was busy, the edit was not saved, and it can be submitted again.` The modal stays open, the submitted fields stay filled, and the sentence names no gifter. A busy lower-quantity edit is this 503, not an unhandled 500. The log event is `ui_item_edit_busy` with `wishlist_id` and `item_id`.
  - Enforces **Surprise Invariant & XSS Safety**: never exposes `item.reservations` or gifter identities (`user_id`, `username`, `first_name`), and relies on Jinja2 auto-escaping across all templates (`partials/item_card.html`, `partials/item_edit_modal.html`, `partials/item_preview_card.html`).
  - Supports **Safe Archiving & Restoration**: [`archive_item_ui`](file:///home/src/wishenka/web/routes/items_ui.py#L717) (`POST /web/wishlists/{wishlist_id}/items/{item_id}/archive`) archives the item while keeping reservations and emits `hx-swap-oob="delete"` for `#item-card-{item_id}` plus `hx-swap-oob="innerHTML"` for `#item-modal-container`. [`restore_item_ui`](file:///home/src/wishenka/web/routes/items_ui.py#L776) (`POST /web/wishlists/{wishlist_id}/items/{item_id}/restore`) restores the item and returns the rendered `partials/item_card.html`.

### 11. VCR-Compatible Marketplace Web Cassette Testbench ([`wishenka.items.cassettes`](file:///home/src/wishenka/items/cassettes.py))

Located in [`wishenka/items/cassettes.py`](file:///home/src/wishenka/items/cassettes.py) with versioned reference YAML cassettes in [`tests/cassettes/marketplaces/`](file:///home/src/tests/cassettes/marketplaces) and regression coverage in [`tests/test_marketplace_cassettes.py`](file:///home/src/tests/test_marketplace_cassettes.py) (`WISHENKA-97`).

Provides an offline-first, VCR-compatible YAML HTTP recording, sanitization, and replay engine built on `httpx.AsyncBaseTransport` and `PyYAML` without external network access during regular test runs:

- **Execution Modes ([`CassetteMode`](file:///home/src/wishenka/items/cassettes.py#L88), [`resolve_cassette_mode`](file:///home/src/wishenka/items/cassettes.py#L96))**:
  - `CassetteMode.REPLAY` (`"replay"`, default): offline playback; a missing interaction logs
    `cassette_miss` and raises `CassetteMissError`. It does not seed the shared DNS cache. The
    CLI `--verify` uses a private fixture-only preview fetcher, so verification needs no DNS.
  - `CassetteMode.RECORD` (`"record"`): Replays existing interactions on hit; on miss, dispatches the request through `inner_transport` (defaulting to [`SSRFSafeTransport`](file:///home/src/wishenka/items/ssrf.py#L912-L1087)), sanitizes the interaction, appends it to the cassette, and saves the YAML file.
  - `CassetteMode.REFRESH` (`"refresh"`): Always fetches fresh responses through `inner_transport`, sanitizes request and response data, replaces matching interactions in the cassette, and saves the YAML file.
  - Mode resolution checks the explicit `mode` parameter first and falls back to the `WISHENKA_CASSETTE_MODE` environment variable (defaulting to `"replay"`).
- **Data Models & VCR YAML Schema**:
  - [`CassetteRequest(method, uri, headers, body)`](file:///home/src/wishenka/items/cassettes.py#L175): Immutable dataclass (`frozen=True, slots=True`) representing a sanitized HTTP request.
  - [`CassetteResponse(status_code, reason_phrase, headers, body, http_version)`](file:///home/src/wishenka/items/cassettes.py#L209): Immutable dataclass storing decoded response body (`body.string` in YAML), status code/message, and sanitized headers.
  - [`CassetteInteraction(request, response, marketplace, scenario, recorded_at)`](file:///home/src/wishenka/items/cassettes.py#L261): Single request/response interaction pair.
  - [`Cassette(version=1, marketplace, scenario, interactions)`](file:///home/src/wishenka/items/cassettes.py#L332): Loads (`Cassette.load(path)`), saves (`cassette.save(path)`), matches (`cassette.find_interaction(method, uri)`), and updates (`cassette.add_interaction(interaction, replace=...)`) YAML files.
  - [`load_marketplace_cassette(marketplace, scenario, cassettes_dir=...)`](file:///home/src/wishenka/items/cassettes.py#L486): Loads `<marketplace>_<scenario>.yaml` from [`DEFAULT_CASSETTES_DIR`](file:///home/src/wishenka/items/cassettes.py#L29) (`tests/cassettes/marketplaces/`).
- **Mandatory Header, Cookie, and URI Sanitization**:
  - [`sanitize_headers(headers)`](file:///home/src/wishenka/items/cassettes.py#L116): Case-insensitively strips all headers in [`SENSITIVE_HEADER_NAMES`](file:///home/src/wishenka/items/cassettes.py#L35) (`authorization`, `proxy-authorization`, `cookie`, `set-cookie`, `set-cookie2`, `x-api-key`, `x-auth-token`, `x-csrf-token`, `x-xsrf-token`, `cf-connecting-ip`, `x-forwarded-for`, `x-real-ip`, `x-client-ip`, `x-device-id`, `x-session-id`) and any header name containing [`SENSITIVE_HEADER_SUBSTRINGS`](file:///home/src/wishenka/items/cassettes.py#L55) (`cookie`, `token`, `secret`, `auth`, `session`, `api-key`, `apikey`).
  - [`sanitize_uri(uri)`](file:///home/src/wishenka/items/cassettes.py#L142): Normalizes URLs via [`clean_url`](file:///home/src/wishenka/items/marketplaces.py#L29) (stripping `utm_*`, `from=share*`, `clid`, `targetUrl`, `promo`, etc.), removes `user:pass@` netloc credentials, and strips query parameters matching [`SENSITIVE_QUERY_KEYS`](file:///home/src/wishenka/items/cassettes.py#L65) (`token`, `access_token`, `refresh_token`, `id_token`, `api_key`, `apikey`, `session`, `session_id`, `sessionid`, `auth`, `auth_token`, `key`, `secret`, `password`, `passwd`, `signature`, `sig`) or containing sensitive substrings.
  - [`sanitize_interaction(interaction)`](file:///home/src/wishenka/items/cassettes.py#L300): Applied automatically on `Cassette` initialization, `add_interaction`, `from_dict`, and `to_dict`/`save` so secrets can never be written to disk.
- **Transport & Client Context Manager**:
  - `CassetteTransport` implements the async transport interface and matches requests by method
    and normalized URI. Recording and refresh use a separate direct path. Response body headers
    are normalized for replay; sensitive request and response fields are removed before saving.
  - `cassette_client(...)` remains a standalone cassette HTTP client; it is not an approved
    preview client. For preview integration, `cassette_replay_routes(cassette)` copies fixtures
    into an explicit non-network `PreviewTransportConfig`. Normal preview still validates DNS.
    Recording and refresh use a separate pinned direct path and reject custom recorder transports.
- **Reference Marketplace Cassette Catalog (`tests/cassettes/marketplaces/`)**:
  - Contains 39 reference YAML cassettes: 10 sanitized cassettes covering the top-5 Russian marketplaces and 29 synthetic cassettes (Amazon.es, AliExpress, Temu, Miravia, El Corte Inglés, PcComponentes, MediaMarkt, Decathlon, IKEA, Zara, Zalando, LEGO, and Apple with 2 each, plus Carrefour with 3), across `product` (`product_1p` / `product_3p` for Carrefour) and `antibot` scenarios for 19 stores:
    - **Ozon**: `ozon_product.yaml` (`200 OK` JSON-LD `Product` + OpenGraph), `ozon_antibot.yaml` (`403 Forbidden` Cloudflare / «Доступ ограничен»).
    - **Wildberries**: `wildberries_product.yaml` (`200 OK` JSON-LD `@graph` + `AggregateOffer`), `wildberries_antibot.yaml` (`403 Forbidden` Qrator / `qrator_jsid` / «Проверка браузера»).
    - **Yandex Market**: `yandex_market_product.yaml` (`200 OK` OpenGraph + JSON-LD), `yandex_market_antibot.yaml` (`200 OK` Yandex SmartCaptcha `<title>Почти готово...</title>` / `smartcaptcha`).
    - **Avito**: `avito_product.yaml` (`200 OK` Microdata + OpenGraph), `avito_antibot.yaml` (`200 OK` Avito IP firewall `<title>Доступ ограничен: проблема с IP</title>` / `firewall-container`).
    - **Megamarket**: `megamarket_product.yaml` (`200 OK` JSON-LD `@graph` + `AggregateOffer`), `megamarket_antibot.yaml` (`503 Service Unavailable` DDoS-Guard / «Проверка браузера»).
    - **Amazon.es** (`WISHENKA-410`, synthetic): `amazon_es_product.yaml` (`200 OK`, request `https://www.amazon.es/dp/B0ABCD1234`, desktop markup with `#productTitle`, price block and `#landingImage`), `amazon_es_antibot.yaml` (`503 Service Unavailable` robot-check page with `/errors/validateCaptcha`). Both are hand-written, not recorded from the live site (header comment in each file), because real Amazon.es responses could not be captured. The `200 OK` captcha variant is built inline in `tests/test_amazon_es_support.py`, not stored as a cassette. Do not run `--mode refresh` on them blindly: a refresh replaces the synthetic content with whatever Amazon.es serves to the shared fetcher.
    - **AliExpress** (`WISHENKA-411`, synthetic): `aliexpress_product.yaml` (`200 OK`, request `https://www.aliexpress.com/item/1005005123456789.html?sku_id=12000032123456`, OpenGraph plus JSON-LD `Product` with `Offer` price `23.99` / `USD`), `aliexpress_antibot.yaml` (`403 Forbidden`, request `https://www.aliexpress.com/item/1005005123456789.html`, "Captcha Interception" page with an `x5secdata` token). Both are hand-written, not recorded from the live site (header comment in each file). The request URIs are the canonical form, because the preview service requests the canonical link and the cassette matches on the request URI. The `200 OK` challenge pages (`x5secdata`, `_____tmd_____`, `baxia-dialog`), the `503` page and all redirect cases are built inline in `tests/test_aliexpress_support.py`, not stored as cassettes. Do not run `--mode refresh` on them blindly; recording a real cassette from a dirty AliExpress link would also produce a URI the service never requests (see *Known limitations of AliExpress support*).
    - **Temu** (`WISHENKA-412`, synthetic): `temu_product.yaml` (`200 OK`, request `https://www.temu.com/x-g-601099512345678.html?sku_id=17592186044416`, OpenGraph plus JSON-LD `Product` with `Offer` price `14.99` / `USD`), `temu_antibot.yaml` (`403 Forbidden`, request `https://www.temu.com/slug-g-601099512345678.html`). Both are hand-written, not recorded from the live site (header comment in each file; the real site is bot-protected). The request URIs are the canonical form, because the preview service requests the canonical link and the cassette matches on the request URI. All redirect, `200 OK` protection-page and preview-cache cases are built inline in `tests/test_temu_support.py`, not stored as cassettes. Do not run `--mode refresh` on them blindly; recording a real cassette from a dirty Temu link would also produce a URI the service never requests (see *Known limitations of Temu support*).
    - **Miravia** (`WISHENKA-413`, synthetic): `miravia_product.yaml` (`200 OK`, request `https://miravia.es/es/p/x-i1234567890-s9876543210.html`, OpenGraph plus JSON-LD `Product` with `Offer` `url` matching the request URI, `price` `"14.99"`, `priceCurrency` `"EUR"`), `miravia_antibot.yaml` (`403 Forbidden`, request `https://www.miravia.es/p/slug-i1234567890.html`). Both are hand-written synthetic fixtures, not recorded from the live site. All redirect, query-denylist, `200 OK` protection-page, and currency-null cases are built inline in `tests/test_miravia_support.py` and `tests/test_miravia_currency_repro.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of Miravia support*).
    - **El Corte Inglés** (`WISHENKA-414`, synthetic): `elcorteingles_product.yaml` (`200 OK`, request `https://www.elcorteingles.es/electronica/A54773733-auriculares/`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"199.99"`, `priceCurrency` `"EUR"`), `elcorteingles_antibot.yaml` (`403 Forbidden`, request `https://www.elcorteingles.es/electronica/A54773733-auriculares/`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site is bot-protected). All redirect, variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_elcorteingles_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of El Corte Inglés support*).
    - **PcComponentes** (`WISHENKA-415`, synthetic): `pccomponentes_product.yaml` (`200 OK`, request `https://www.pccomponentes.com/portatil-alurin-flex-advance-amd-ryzen-5-7430`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"599.99"`, `priceCurrency` `"EUR"`), `pccomponentes_antibot.yaml` (`403 Forbidden`, request `https://www.pccomponentes.com/portatil-alurin-flex-advance-amd-ryzen-5-7430`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site is Cloudflare-protected). All redirect, `/configurador/<id>`, variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_pccomponentes_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of PcComponentes support*).
    - **MediaMarkt** (`WISHENKA-416`, synthetic): `mediamarkt_product.yaml` (`200 OK`, request `https://www.mediamarkt.es/es/product/_ok-owm-6143-d-6-kg-169976364.html`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"229.99"`, `priceCurrency` `"EUR"`), `mediamarkt_antibot.yaml` (`403 Forbidden`, request `https://www.mediamarkt.es/es/product/_ok-owm-6143-d-6-kg-169976364.html`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site is Cloudflare/Akamai-protected). All redirect, `/product/<slug>-<id>.html`, Mirakl offer/variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_mediamarkt_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of MediaMarkt support*).
    - **Decathlon** (`WISHENKA-417`, `WISHENKA-483`, synthetic): `decathlon_product.yaml` (`200 OK`, request `https://www.decathlon.es/es/p/tienda-campana-trekking-mt900/_/R-p-301558`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"199.99"`, `priceCurrency` `"EUR"`), `decathlon_antibot.yaml` (`403 Forbidden`, request `https://www.decathlon.es/es/p/tienda-campana-trekking-mt900/_/R-p-301558`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site uses enterprise WAF/anti-bot protection); no new cassettes were added in `WISHENKA-483` (still 39 YAML cassettes total). All redirect, `/p/<slug>/_/R-p-<id>`, `/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>`, `/p/<slug>/<id>`, variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_decathlon_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of Decathlon support*).
    - **IKEA** (`WISHENKA-418`, synthetic): `ikea_product.yaml` (`200 OK`, request `https://www.ikea.com/es/es/p/billy-libreria-blanco-00263850/`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"59.99"`, `priceCurrency` `"EUR"`), `ikea_antibot.yaml` (`403 Forbidden`, request `https://www.ikea.com/es/es/p/billy-libreria-blanco-00263850/`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site uses enterprise WAF/anti-bot protection). All redirect (including `ingka.page.link`), variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_ikea_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of IKEA support*).
    - **Zara** (`WISHENKA-419`, synthetic): `zara_product.yaml` (`200 OK`, request `https://www.zara.com/es/es/camisa-lino-p01234567.html`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"29.95"`, `priceCurrency` `"EUR"`), `zara_antibot.yaml` (`403 Forbidden`, request `https://www.zara.com/es/es/camisa-lino-p01234567.html`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site uses enterprise WAF/anti-bot protection). All redirect (including `go.zara`), variant-allowlist (`v1` retained, `v2` stripped), Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_zara_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of Zara support*).
    - **Zalando** (`WISHENKA-420`, synthetic): `zalando_product.yaml` (`200 OK`, request `https://www.zalando.es/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"79.95"`, `priceCurrency` `"EUR"`), `zalando_antibot.yaml` (`403 Forbidden`, request `https://www.zalando.es/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site may apply WAF/anti-bot protection). All redirect (including `zln.do`), variant/offer-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_zalando_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of Zalando support*).
    - **LEGO** (`WISHENKA-423`, synthetic): `lego_product.yaml` (`200 OK`, request `https://www.lego.com/es-es/product/the-lord-of-the-rings-rivendell-10316`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"499,99"`, `priceCurrency` `"EUR"`), `lego_antibot.yaml` (`403 Forbidden`, request `https://www.lego.com/es-es/product/the-lord-of-the-rings-rivendell-10316`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site may apply WAF/anti-bot protection). All redirect (including `lego.build`), variant/offer-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_lego_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of LEGO support*).
    - **Apple** (`WISHENKA-424`, synthetic): `apple_product.yaml` (`200 OK`, request `https://www.apple.com/es/shop/product/MTJV3ZM/A/airpods-pro-2`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"279,00"`, `priceCurrency` `"EUR"`), `apple_antibot.yaml` (`403 Forbidden`, request `https://www.apple.com/es/shop/product/MTJV3ZM/A/airpods-pro-2`, `"Access Denied"`). Both are hand-written synthetic fixtures, not recorded from the live site (the real site may apply WAF/anti-bot protection). All redirect (including `apple.co`), configurator/variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_apple_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of Apple support*).
    - **Carrefour** (`WISHENKA-425`, synthetic): `carrefour_product_1p.yaml` (`200 OK`, request `https://www.carrefour.es/supermercado/aceite-de-oliva-virgen-extra-carbonell-1-l/R-521004268/p`, OpenGraph plus JSON-LD `Product` with `Offer` `price` `"9,49"`, `priceCurrency` `"EUR"`, `seller` `"Carrefour"`), `carrefour_product_3p.yaml` (`200 OK`, request `https://www.carrefour.es/bodega/aperol-licores/R-VC4AECOMM-432352b/p`, OpenGraph `og:site_name` `"Bodega Directa SL"` plus JSON-LD `Product` with `Offer` `price` `"14,95"`, `priceCurrency` `"EUR"`, `seller` `"Bodega Directa SL"`), `carrefour_antibot.yaml` (`403 Forbidden`, request `https://www.carrefour.es/supermercado/aceite-de-oliva-virgen-extra-carbonell-1-l/R-521004268/p`, `"Access Denied"`). All three are hand-written synthetic fixtures, not recorded from the live site (the real site may apply WAF/anti-bot protection). All redirect, 1P/3P & variant-allowlist, Spanish EUR pricing, and `200 OK` protection-page cases are built inline in `tests/test_carrefour_support.py`. Do not run `--mode refresh` on them blindly (see *Known limitations of Carrefour support*).
- **CLI Audit & Recording Utility (`python -m wishenka.items.cassettes`)**:
  - `--verify` (or `--mode replay`): Verifies all `*.yaml` cassettes in `--cassettes-dir` offline through `ItemPreviewService.fetch_preview`, asserting that `product` cassettes resolve with `is_fallback=False` and `antibot` cassettes degrade gracefully with `is_fallback=True`.
  - `--mode record|refresh --url <url> --output <path>` records or refreshes a cassette
    through the validated, pinned direct transport with automatic sanitization. Optional
    `--marketplace` and `--scenario` specify the fixture metadata.
  - `--mode record|refresh [--cassettes-dir <dir>]`: Batch-refreshes all existing YAML cassettes in the target directory.

---

## Domain Exceptions & Hierarchy

Located in [`wishenka/items/exceptions.py`](file:///home/src/wishenka/items/exceptions.py) and [`wishenka/wishlists/exceptions.py`](file:///home/src/wishenka/wishlists/exceptions.py).

```text
WishlistError
  ├── ItemError
  │     ├── InvalidItemDataError
  │     ├── CassetteError
  │     │     └── CassetteMissError
  │     └── ItemParsingError
  │           ├── ResponseBodyTooLargeError
  │           └── SSRFError
  │                 ├── SSRFBlockedError
  │                 └── InvalidUrlSchemeError
  ├── ItemNotFoundError
  ├── CannotReduceQuantityBelowReservedError
  ├── InventoryBusyError
  ├── WishlistNotFoundError
  ├── WishlistArchivedError
  ├── WishlistDeletedError
  ├── PermissionDeniedError
  └── WishRefusalError
        ├── QuantityInvalidError
        ├── QuantityAboveRemainingError
        ├── NothingRemainingError
        └── WishArchivedError
```

### Exception Reference

| Exception | Base Class | Key Attributes | HTTP Status | Trigger Condition |
| --- | --- | --- | :---: | --- |
| [`ItemError`](file:///home/src/wishenka/items/exceptions.py#L10) | `WishlistError` | None | `400` | Base exception for all item domain errors. |
| [`InvalidItemDataError`](file:///home/src/wishenka/items/exceptions.py#L14) | `ItemError` | None | `400` | Validation failures in item payloads (e.g. quantity $< 1$ or $> 1000$). |
| [`CassetteError`](file:///home/src/wishenka/items/exceptions.py#L71) | `ItemError` | None | N/A | Base exception for web cassette loading, structure, or mode errors; explicitly re-raised by `ItemPreviewService` and `UrlMetadataService`. |
| [`CassetteMissError`](file:///home/src/wishenka/items/exceptions.py#L75) | `CassetteError` | `method`, `uri`, `cassette_path` | N/A | Requested `(method, sanitized_uri)` interaction is missing from the loaded cassette in offline `CassetteMode.REPLAY`. |
| [`ItemParsingError`](file:///home/src/wishenka/items/exceptions.py#L18) | `ItemError` | None | `400` | Base exception for parsing, URL extraction, and network fetch limits. |
| [`SSRFError`](file:///home/src/wishenka/items/exceptions.py#L22) | `ItemParsingError` | None | `400` | Base exception for SSRF blocks and URL security violations. |
| [`SSRFBlockedError`](file:///home/src/wishenka/items/exceptions.py#L26) | `SSRFError` | `ip_address`, `host`, `reason` | `400` | Host or IP resolves to private, loopback, link-local, cloud metadata, reserved, or configured `ssrf_forbidden_cidrs` range (or triggers URL credentials / unsafe backend / UDS blocks). |
| [`InvalidUrlSchemeError`](file:///home/src/wishenka/items/exceptions.py#L43) | `SSRFError` | `scheme` | `400` | URL scheme is disallowed by the active `SSRFPolicy.allowed_schemes` (default `http` and `https`). |
| [`ResponseBodyTooLargeError`](file:///home/src/wishenka/items/exceptions.py#L56) | `ItemParsingError` | `content_length`, `max_allowed` | `400` | Response exceeds configured `ssrf_max_response_bytes` / `max_bytes` limit (default 2 MB / `2,097,152` bytes). |
| [`ItemNotFoundError`](file:///home/src/wishenka/wishlists/exceptions.py#L36) | `WishlistError` | None | `404` | Target `item_id` does not exist or does not belong to the specified wishlist. |
| [`CannotReduceQuantityBelowReservedError`](file:///home/src/wishenka/wishlists/exceptions.py#L44) | `WishlistError` | None | `409` | A schema-valid quantity is below `received_quantity`; the legacy exception name is retained. |
| [`InventoryBusyError`](file:///home/src/wishenka/wishlists/exceptions.py#L52) | `WishlistError` | None | `503` | `SQLITE_BUSY` after `busy_timeout`. The transaction rolled back and the wish is unchanged. The message names no gifter. |
| [`WishlistNotFoundError`](file:///home/src/wishenka/wishlists/exceptions.py#L10) | `WishlistError` | None | `404` | Parent wishlist ID does not exist. |
| [`WishlistArchivedError`](file:///home/src/wishenka/wishlists/exceptions.py#L18) | `WishlistError` | None | `409` | Attempting to mutate an item in an archived wishlist or edit an archived item. |
| [`WishlistDeletedError`](file:///home/src/wishenka/wishlists/exceptions.py#L22) | `WishlistError` | None | `404` | Parent wishlist is marked as deleted. |
| [`PermissionDeniedError`](file:///home/src/wishenka/wishlists/exceptions.py#L26) | `WishlistError` | None | `403` | Caller lacks `can_add_or_edit_item` privilege for the wishlist. |
| [`WishRefusalError`](file:///home/src/wishenka/wishlists/exceptions.py#L62) | `WishlistError` | `reason` | per subclass | Base of the closed set of receipt refusals; `reason` is the stable machine code. |
| [`QuantityInvalidError`](file:///home/src/wishenka/wishlists/exceptions.py#L68) | `WishRefusalError`, `ValueError` | `reason` | `400` | Received quantity is below one (receipt route code `quantity_invalid`). |
| [`QuantityAboveRemainingError`](file:///home/src/wishenka/wishlists/exceptions.py#L77) | `WishRefusalError`, `ValueError` | `reason`, `remaining_quantity` | `409` | Received quantity exceeds what remains to be received (`quantity_above_remaining`). |
| [`NothingRemainingError`](file:///home/src/wishenka/wishlists/exceptions.py#L89) | `WishRefusalError` | `reason`, `remaining_quantity` (always 0) | `409` | The wish is fully received, so nothing is left to receive or restore (`nothing_remaining`). |
| [`WishArchivedError`](file:///home/src/wishenka/wishlists/exceptions.py#L99) | `WishRefusalError` | `reason` | `409` | A receipt is recorded on an archived wish (`wish_archived`). |

---

## Domain Models and DTOs

| Model / DTO | Location | Description |
| --- | --- | --- |
| [`InputType`](file:///home/src/wishenka/items/models.py#L7-L13) | `wishenka.items.models` | Enum: `plain_text`, `explicit_url`, `implicit_url`, `composite_share`. |
| [`ItemPriority`](file:///home/src/wishenka/items/models.py#L16-L21) | `wishenka.items.models` | Enum: `low`, `medium`, `high`. |
| [`InputClassificationResult`](file:///home/src/wishenka/items/models.py#L40-L49) | `wishenka.items.models` | Result dataclass with `input_type`, `normalized_url`, `residual_text`, `raw_input`, `url_truncated` (default `False`). |
| [`ExtractedMetadata`](file:///home/src/wishenka/items/models.py#L34-L46) | `wishenka.items.models` | Raw parsed fields: `title`, `description`, `image_url`, `price`, `currency` (`str \| None`, default `DEFAULT_CURRENCY`; `None` only for strict-pricing stores, `WISHENKA-411`), `store_name`, `store_icon_url`, `raw_html_title`. |
| [`ItemPreviewDTO`](file:///home/src/wishenka/items/schemas.py#L11-L24) | `wishenka.items.schemas` | Pydantic DTO for client preview rendering, including `is_fallback` and `fallback_reason`. `currency` is `str \| None` (default `DEFAULT_CURRENCY`); the API may return `currency: null` for a parsed AliExpress page without an unambiguous currency. |
| [`MarketplaceRule`](file:///home/src/wishenka/items/marketplaces.py#L83-L97) | `wishenka.items.marketplaces` | Runtime-checkable Protocol for marketplace URL cleaning and store resolution. |
| [`CassetteMode`](file:///home/src/wishenka/items/cassettes.py#L88-L93) | `wishenka.items.cassettes` | `StrEnum` for web cassette execution mode: `replay` (default), `record`, `refresh`. |
| [`CassetteRequest`](file:///home/src/wishenka/items/cassettes.py#L175-L205) | `wishenka.items.cassettes` | Frozen dataclass representing a sanitized HTTP request (`method`, `uri`, `headers`, `body`). |
| [`CassetteResponse`](file:///home/src/wishenka/items/cassettes.py#L209-L257) | `wishenka.items.cassettes` | Frozen dataclass representing a sanitized HTTP response (`status_code`, `reason_phrase`, `headers`, `body`, `http_version`). |
| [`CassetteInteraction`](file:///home/src/wishenka/items/cassettes.py#L261-L297) | `wishenka.items.cassettes` | Frozen dataclass pairing `CassetteRequest` and `CassetteResponse` with `marketplace`, `scenario`, and `recorded_at`. |
| [`Cassette`](file:///home/src/wishenka/items/cassettes.py#L332-L483) | `wishenka.items.cassettes` | In-memory VCR-compatible YAML cassette container with `load`, `save`, `find_interaction`, and `add_interaction`. |
| [`CassetteTransport`](file:///home/src/wishenka/items/cassettes.py#L498-L685) | `wishenka.items.cassettes` | `httpx.AsyncBaseTransport` implementing offline replay, fail-closed `CassetteMissError`, and sanitized recording/refresh. |
| [`CreateItemDTO`](file:///home/src/wishenka/items/schemas.py#L26-L49) | `wishenka.items.schemas` | Pydantic DTO for creating items: non-whitespace title, $1 \le \text{quantity} \le 1000$, optional `recipient_user_id` and `recipient_name`. |
| [`UpdateItemDTO`](file:///home/src/wishenka/items/schemas.py#L51-L74) | `wishenka.items.schemas` | Pydantic DTO for updating items: non-whitespace title, $1 \le \text{quantity} \le 1000$, optional recipient overrides. |
| [`ReorderItemsDTO`](file:///home/src/wishenka/items/schemas.py#L76-L82) | `wishenka.items.schemas` | Pydantic DTO for atomic reordering containing `item_ids: list[int]`. |
| [`WishItemRecipientViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L11-L37) | `wishenka.wishlists/schemas` | Surprise Invariant view for the recipient: omits all reservation status and gifter details. |
| [`WishItemGifterViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L39-L73) | `wishenka.wishlists/schemas` | View for gifters and non-recipient collaborators: includes `available_quantity`, `is_fully_reserved`, `my_reserved_quantity`, `my_reservation_id`, `my_latest_reservation_quantity`, and `my_occupying_reservation_count`. The wish card reads these fields. |

---

## Business Invariants & Operational Rules

### 1. Piece Accounting & Reduction Lock Invariant

- **Quantity Bounds**: $1 \le \text{quantity} \le 1000$. Enforced at schema level ([`CreateItemDTO`](file:///home/src/wishenka/items/schemas.py#L37), [`UpdateItemDTO`](file:///home/src/wishenka/items/schemas.py#L62)) and domain level.
- **Occupied units**: `reserved_quantity` sums reservation `quantity` in `ACTIVE` or `PURCHASED`.
- **Free remainder for a promise**:
  $$\text{available\_quantity} = \max(0, \text{quantity} - \text{received\_quantity} - \text{reserved\_quantity})$$
  A new promise or a larger one that would make this remainder negative raises `InsufficientQuantityError`. The earlier promise stays as it was.
- **Receipt cap**: `record_item_fulfillment` adds received units up to requested minus units already received. It does not close the promise and is not limited by occupied units. After a successful receipt, occupied plus received may exceed the requested quantity. A later promise still uses the free remainder.

- **Receipt guards and record**: `record_item_fulfillment` also refuses a non-member
  (`PermissionDeniedError`), a deleted list (`WishlistDeletedError`), an archived list
  (`WishlistArchivedError`), an archived wish (`WishArchivedError`), a quantity below one
  (`QuantityInvalidError`) and a wish with nothing remaining (`NothingRemainingError`), and writes
  one dated row in `wl_receipts` in the same transaction. The author check is now plain list
  membership (owner, admin or member). The HTTP route is
  `POST /api/wishlists/{wishlist_id}/items/{item_id}/receipts`. See
  [gift-receipt.md](gift-receipt.md). The receipt dialog, the owner card and the «Подаренные»
  section (WISHENKA-24) are Mini App routes that call this service method; see
  [gift-receipt.md](gift-receipt.md#mini-app-ui-wishenka-24).
- **Quantity floor**: The editor may set quantity to `max(1, received_quantity)` or higher.
  The REST API rejects values outside 1–1000 with HTTP 422 during DTO validation. For a
  schema-valid value below `received_quantity`, the service raises
  `CannotReduceQuantityBelowReservedError`, the API returns HTTP 409, and the wish-scoped
  transaction rolls back. Open promises do not affect this floor.
- **Busy lock**: these checks run inside the wish-scoped `BEGIN IMMEDIATE` transaction. If the write lock is still held when `busy_timeout` (5000 ms) expires, the store raises `InventoryBusyError`, rolls back, and changes nothing. Item `execute` and the edit modal answer that with HTTP 503 and name no gifter.

### 2. Reordering Protocol & 1:1 Active Permutation Integrity

- **Contiguous Zero-Indexed Ordering**: Item positions in a wishlist are defined by `display_order` ($0, 1, 2, \dots$).
- **Auto-Increment on Creation**: Newly created items receive `display_order = max(active_display_orders, default=-1) + 1`.
- **1:1 Active Permutation**: When invoking `PUT /api/wishlists/{wishlist_id}/items/reorder`:
  1. The payload `item_ids` must contain no duplicates (`len(item_ids) == len(set(item_ids))`).
  2. The set of `item_ids` must match **exactly** the set of all active items belonging to that wishlist. Active means `WishItem.is_active`: not archived and not fully received:
     $$\text{set}(item\_ids) == \{i.id \mid i \in \text{items}, \neg i.is\_archived \land i.received < i.quantity\}$$
  3. If any active item is missing, or an extra/archived item ID is provided, the operation raises `ValueError` (HTTP 400 Bad Request) and logs `item_reorder_invalid`.
  4. On success, items are contiguously re-indexed to $0, 1, \dots, N-1$ matching the list order.

### 3. Safe Archiving & Restore Semantics

- **Non-Destructive Soft-Delete**: Archiving an item (`POST /api/wishlists/{wishlist_id}/items/{item_id}/archive`) marks `is_archived = True`.
- **Reservation Preservation**: Active and purchased reservations on the archived item remain intact in the database. Gifters who committed to a gift do not lose their reservation history or booking records.
- **Booking & Mutation Freeze**: Archived items cannot be booked or edited; attempting to modify an archived item raises [`WishlistArchivedError`](file:///home/src/wishenka/wishlists/exceptions.py#L18) (HTTP 409 Conflict).
- **Listing Exclusion**: Archived items are hidden from default item listings (`include_archived=False`) and excluded from active reordering permutations. Fully received wishes are hidden from both modes (`include_archived=True` returns every wish that is not fully received).
- **Tail Restoration**: Restoring an item (`POST /api/wishlists/{wishlist_id}/items/{item_id}/restore`) unsets `is_archived = False` and sets its `display_order` to `max(active_orders, default=-1) + 1`, appending it cleanly to the end of the active list.

- **Received units**: the active-list predicate is `WishItem.is_active` (not archived and
  `received_quantity < quantity`), shared by the list view, reorder, restore tail order and the
  public projection. Archiving a partly received wish moves only its unreceived part to the
  archive (`is_in_archive`: archived and not fully received); the received part stays in the
  gifted read (`GET /api/wishlists/{wishlist_id}/gifted`). `archive_wish_item` of a fully
  received wish and `restore_wish_item` with nothing remaining raise `NothingRemainingError`
  (HTTP 409 on the archive and restore routes). Partly received wishes log INFO
  `wish_archived_partial` or `wish_restored_partial`; the refusal logs WARNING
  `wish_archive_refused`. Legacy archived rows that were fully received are cleared by the
  migration `add_gift_receipts`. In the Mini App (`items_ui.py`), a stale archive or restore of a
  fully received wish is a 409 with `X-Receipt-Refusal: nothing_remaining` and an out-of-band
  body (`_nothing_remaining_response`); the archive confirmation dialog gets a note about the
  received part (`has_received`), the archive section shows «Осталось N», and the stale reorder
  400 carries `X-Reorder-Refusal: stale_order`. See [gift-receipt.md](gift-receipt.md).

### 4. Collaborative Wishlist Targeting & Surprise Invariant

- **Target Recipients**: In collaborative wishlists, an item can be designated for a specific recipient via `recipient_user_id` or descriptive `recipient_name`.
- **Membership Check**: `recipient_user_id` must belong to the wishlist's active members (`owner_id` or enrolled members). Non-member recipient IDs are rejected with `ValueError` (HTTP 400 Bad Request).
- **Dual-Role Projections ([`project_wish_item`](file:///home/src/wishenka/wishlists/service.py#L121))**:
  - **Recipient View ([`WishItemRecipientViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L11))**: Returned when [`WishlistAccessPolicy.is_recipient`](file:///home/src/wishenka/wishlists/policy.py#L115) is true. On a personal list the owner is the recipient of every wish, including a display-name-only wish. On a collaborative list the caller is the recipient only when `recipient_user_id` equals `telegram_id`. A display name is never compared to a user. The DTO omits `available_quantity`, `is_fully_reserved`, and all reservation details, and the wish card omits `.item-giver`.
  - **Gifter View ([`WishItemGifterViewDTO`](file:///home/src/wishenka/wishlists/schemas.py#L39))**: Returned to every other caller. Displays `available_quantity`, whether the item is fully reserved, and the caller's occupying promises (`is_reserved_by_me`, `my_reserved_quantity`, `my_reservation_status`, `my_reservation_id`, `my_latest_reservation_quantity`, `my_occupying_reservation_count`). The card summary uses the combined quantity for `Забронировано вами (N)` and the latest row for `Изменить`, `Куплено`, and `Вернуть в бронь`. See [reservations.md](reservations.md#6-wish-card-giver-controls).

---

## REST API Reference

All endpoints are mounted at `/api/wishlists/{wishlist_id}/items`.

| Method | Endpoint Path | Auth Required | Request Body | Response DTO | Status Codes | Description |
| :---: | :--- | :---: | :--- | :--- | :---: | :--- |
| `POST` | `/api/wishlists/{wishlist_id}/items` | **Yes** | [`CreateItemDTO`](file:///home/src/wishenka/items/schemas.py#L26) | Recipient or Gifter DTO | `201`, `400`, `403`, `404`, `409` | Create new wish item with auto-incremented `display_order`. |
| `GET` | `/api/wishlists/{wishlist_id}/items` | Optional | None | `list[Recipient or Gifter DTO]` | `200`, `404` | List items sorted by `display_order ASC`. Query param `include_archived=bool`. |
| `PUT` | `/api/wishlists/{wishlist_id}/items/reorder` | **Yes** | [`ReorderItemsDTO`](file:///home/src/wishenka/items/schemas.py#L76) | `list[Recipient or Gifter DTO]` | `200`, `400`, `403`, `404`, `409` | Atomically reorder active items enforcing 1:1 permutation integrity. |
| `GET` | `/api/wishlists/{wishlist_id}/items/{item_id}` | Optional | None | Recipient or Gifter DTO | `200`, `404` | Retrieve single item projected for the caller. |
| `PATCH` | `/api/wishlists/{wishlist_id}/items/{item_id}` | **Yes** | [`UpdateItemDTO`](file:///home/src/wishenka/items/schemas.py#L51) | Recipient or Gifter DTO | `200`, `400`, `403`, `404`, `409`, `503` | Update item properties through `execute_wish`. Reduction lock is 409. A busy lock is 503 and names no gifter. |
| `POST` | `/api/wishlists/{wishlist_id}/items/{item_id}/archive` | **Yes** | None | Recipient or Gifter DTO | `200`, `403`, `404`, `409` | Safely archive item, preserving reservations and blocking new bookings. |
| `POST` | `/api/wishlists/{wishlist_id}/items/{item_id}/restore` | **Yes** | None | Recipient or Gifter DTO | `200`, `403`, `404`, `409` | Restore archived item, placing it at the end of the active list. |

---

## HTMX Web UI Endpoints Reference (`/web/wishlists/{wishlist_id}`)

All HTMX UI endpoints are defined in [`wishenka/web/routes/items_ui.py`](file:///home/src/wishenka/web/routes/items_ui.py) and mounted at `/web/wishlists/{wishlist_id}`.

| Method | Endpoint Path | Handler | Auth | Request Payload | HTML Response / OOB Swaps | Status Codes | Description |
| :---: | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| `GET` | `/web/wishlists/{wishlist_id}` | [`view_wishlist_detail`](file:///home/src/wishenka/web/routes/items_ui.py#L108) | Optional | None | [`wishlist_detail.html`](file:///home/src/wishenka/web/templates/wishlist_detail.html) | `200`, `404` | Renders main TMA wishlist page; shows `#quick-add-bar` and edit buttons only when `can_edit_wishlist=True`. |
| `POST` | `/web/wishlists/{wishlist_id}/items/preview` | [`preview_item_input`](file:///home/src/wishenka/web/routes/items_ui.py#L143) | **Yes** | Form: `raw_input` | [`partials/item_preview_card.html`](file:///home/src/wishenka/web/templates/partials/item_preview_card.html) or empty string (`PLAIN_TEXT`) | `200`, `404`, `409` | Classifies universal input; renders live URL preview card or graceful fallback (`is_fallback=True`). |
| `POST` | `/web/wishlists/{wishlist_id}/items/quick` | [`quick_add_item`](file:///home/src/wishenka/web/routes/items_ui.py#L499) | **Yes** | Form: `raw_input`, `title`, `link`, `price`, `currency`, `image_url`, `store_name`, `description`, `quantity`, `priority`, `category`, `recipient_user_id`, `recipient_name` | [`partials/item_card.html`](file:///home/src/wishenka/web/templates/partials/item_card.html) + OOB resets (`#quick-add-preview-target`, `#quick-add-input`, `#empty-items-placeholder`, `#item-modal-container`) | `201`, `400`, `404`, `409` | Quick-adds wish item from Quick Add Bar and resets UI via `hx-swap-oob`. |
| `GET` | `/web/wishlists/{wishlist_id}/items/new` | [`get_new_item_modal`](file:///home/src/wishenka/web/routes/items_ui.py#L638) | **Yes** | Query: `raw_input`, `title`, `link`, `price`, `currency`, `image_url`, `description`, `quantity`, `priority`, `category` | [`partials/item_edit_modal.html`](file:///home/src/wishenka/web/templates/partials/item_edit_modal.html) (`is_edit=False`, `min_quantity=1`) | `200`, `404`, `409` | Opens detailed item creation BottomSheet modal prepopulated from Quick Add or preview card. |
| `POST` | `/web/wishlists/{wishlist_id}/items/new` | [`submit_new_item`](file:///home/src/wishenka/web/routes/items_ui.py#L734) | **Yes** | Form: `title`, `link`, `price`, `currency`, `quantity`, `description`, `image_url`, `priority`, `category`, `recipient_user_id`, `recipient_name` | [`partials/item_card.html`](file:///home/src/wishenka/web/templates/partials/item_card.html) + OOB resets (or `partials/item_edit_modal.html` with `HX-Retarget: #item-modal-container` + `HX-Reswap: innerHTML` via `_render_item_modal_error` on `400`; OOB `#list-notice` on `404`/`409` archived) | `201`, `400`, `404`, `409` | Creates wish item from detailed creation modal; preserves form state and collaborative recipient options/selection on `400`. |
| `GET` | `/web/wishlists/{wishlist_id}/items/{item_id}/edit` | [`get_edit_item_modal`](file:///home/src/wishenka/web/routes/items_ui.py#L438) | **Yes** | None | [`partials/item_edit_modal.html`](file:///home/src/wishenka/web/templates/partials/item_edit_modal.html) (`is_edit=True`, `min_quantity=max(1, received_quantity)`) | `200`, `404`, `409` | Opens detailed edit modal enforcing Reduction Lock and Surprise Invariant. |
| `POST` | `/web/wishlists/{wishlist_id}/items/{item_id}/edit` | [`submit_edit_item`](file:///home/src/wishenka/web/routes/items_ui.py#L543) | **Yes** | Form: `title`, `link`, `price`, `currency`, `quantity`, `description`, `image_url`, `priority`, `category`, `recipient_user_id`, `recipient_name` | [`partials/item_card.html`](file:///home/src/wishenka/web/templates/partials/item_card.html) + OOB close `#item-modal-container` (or `partials/item_edit_modal.html` with `HX-Retarget: #item-modal-container` + `HX-Reswap: innerHTML` on 400/409/503; OOB `#list-notice` on 404/409 archived) | `200`, `400`, `404`, `409`, `503` | Saves through `execute_wish`. Quantity below received units returns 409. A busy lock returns 503, keeps the modal open, and names no gifter. |
| `POST` | `/web/wishlists/{wishlist_id}/items/{item_id}/archive` | [`archive_item_ui`](file:///home/src/wishenka/web/routes/items_ui.py#L717) | **Yes** | None | OOB delete `#item-card-{item_id}` + OOB close `#item-modal-container` (or OOB `#list-notice` + modal close on 404/409) | `200`, `404`, `409` | Safely archives item while preserving gifter reservations and removes card from DOM. |
| `POST` | `/web/wishlists/{wishlist_id}/items/{item_id}/restore` | [`restore_item_ui`](file:///home/src/wishenka/web/routes/items_ui.py#L776) | **Yes** | None | [`partials/item_card.html`](file:///home/src/wishenka/web/templates/partials/item_card.html) | `200`, `404`, `409` | Restores archived item to the tail of the active list and renders updated card partial. |

### WISHENKA-15 additions: ordering, archive confirmation

| Method | Endpoint Path | Handler | Request | Response | Description |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/web/wishlists/{wishlist_id}/items/reorder` | `reorder_items_ui` | Form: `item_ids` (repeated) | `partials/items_list.html` | Persists full manual order; `400` if not an exact permutation of active items. |
| `POST` | `/web/wishlists/{wishlist_id}/items/{item_id}/move?direction=up\|down` | `move_item_ui` | Query: `direction` | `partials/items_list.html` | Swaps item with its neighbour; no-op at the list edges. |
| `GET` | `/web/wishlists/{wishlist_id}/items/{item_id}/archive-confirm` | `archive_confirm_ui` | None | `partials/item_archive_modal.html` | Confirmation modal; warns about active reservations when `warn_on_delete_reserved` is set. |

Notes: `Wishlist.warn_on_delete_reserved` (bool, default `True`, `wl_lists.warn_on_delete_reserved`)
is persisted by the store; the column is created by the Alembic revision `add_warn_on_delete_reserved` (see [migrations.md](migrations.md)). Archive and
restore responses include an OOB swap of `#archived-items-section`. Events: `ui_items_reordered`,
`ui_item_moved`, `ui_items_reorder_rejected`, `ui_item_archive_confirm_opened`, `ui_item_archived`,
`ui_item_restored`. See [miniapp.md](miniapp.md) section 9.8 for the UI behaviour.

---

## API / Usage

### 1. Classifying User Inputs

Use [`UniversalInputClassifier.classify`](file:///home/src/wishenka/items/classifier.py#L56-L140) to parse raw user text into structured input types:

```python
from wishenka.items.classifier import UniversalInputClassifier
from wishenka.items.models import InputType

# Case A: Plain text note
result = UniversalInputClassifier.classify("Хочу теплый вязаный шарф")
assert result.input_type == InputType.PLAIN_TEXT
assert result.residual_text == "Хочу теплый вязаный шарф"
assert result.normalized_url is None

# Case B: Implicit marketplace domain
result = UniversalInputClassifier.classify("ozon.ru/product/nastolnaya-igra-123456")
assert result.input_type == InputType.IMPLICIT_URL
assert result.normalized_url == "https://ozon.ru/product/nastolnaya-igra-123456"

# Case C: Mobile composite share text
result = UniversalInputClassifier.classify(
    "Глянь какую кружку нашел https://market.yandex.ru/product/998877 синяя"
)
assert result.input_type == InputType.COMPOSITE_SHARE
assert result.normalized_url == "https://market.yandex.ru/product/998877"
assert result.residual_text == "Глянь какую кружку нашел синяя"

# Case D: link cut inside its credentials
result = UniversalInputClassifier.classify("https://user:pa ss@shop.example.com/item")
assert result.url_truncated is True
assert result.residual_text is None

# Use sanitize_link before showing or storing a single link
from wishenka.items.ssrf import sanitize_link

assert sanitize_link("https://user:secret@example.com/item") == "https://example.com/item"
assert sanitize_link("https://user:secret@/item") is None
```

### 2. Marketplace URL Sanitization & Rule Matching

Use [`clean_url`](file:///home/src/wishenka/items/marketplaces.py#L29) or [`MarketplaceRegistry`](file:///home/src/wishenka/items/marketplaces.py#L162) to strip marketing parameters and resolve stores:

```python
from wishenka.items.marketplaces import MarketplaceRegistry, clean_url

# Stripping marketing and tracking parameters
dirty_url = (
    "https://www.ozon.ru/product/aerogrill-100200/?"
    "utm_source=tg&utm_medium=share&from=share_android&sku=123"
)
cleaned = clean_url(dirty_url)
# Cleaned URL preserves essential query params while removing trackers:
assert cleaned == "https://www.ozon.ru/product/aerogrill-100200/?sku=123"

# Resolving store name via MarketplaceRegistry
store = MarketplaceRegistry.derive_store_name("https://wb.ru/catalog/123/detail.aspx")
assert store == "Wildberries"

# Looking up specific marketplace rule
rule = MarketplaceRegistry.get_rule("market.yandex.ru")
assert rule is not None
assert rule.store_name == "Яндекс Маркет"

# Loading external YAML/JSON rules and hot-reloading on file changes
MarketplaceRegistry.configure("config/marketplace_rules.yaml")
MarketplaceRegistry.reload_if_changed()
MarketplaceRegistry.reset_to_defaults()
```

### 3. Generating Link Previews with SSRF & Anti-Bot Fallback

Instantiate [`ItemPreviewService(...)`](file:///home/src/wishenka/items/service.py#L70-L79) (optionally passing `settings=Settings(...)` or `policy=SSRFPolicy(...)` at initialization rather than on `fetch_preview`/`.preview(...)`), then call [`ItemPreviewService.fetch_preview`](file:///home/src/wishenka/items/service.py#L113-L524) (or alias [`.preview(...)`](file:///home/src/wishenka/items/service.py#L103-L111)):

```python
from wishenka.config import Settings
from wishenka.items.service import ItemPreviewService

service = ItemPreviewService(settings=Settings())

# 1. Successful public preview scrape
preview = await service.fetch_preview("https://example.com/product/aerogrill")
if not preview.is_fallback:
    print(f"Title: {preview.title}")
    print(f"Price: {preview.price} {preview.currency}")
    print(f"Image: {preview.image_url}")
    print(f"Store: {preview.store_name}")
else:
    # 2. Handled degradation (SSRF, Oversized Payload, Anti-Bot, Timeout)
    print(f"Graceful degradation: {preview.fallback_reason}")
    print(f"Manual entry title: {preview.title or 'Enter title manually'}")

# Example: Anti-bot challenge (e.g. Cloudflare Turnstile, Qrator, or 403 Forbidden)
bot_preview = await service.fetch_preview("https://ozon.ru/product/protected-item-123")
if bot_preview.is_fallback:
    assert bot_preview.fallback_reason == "anti_bot_challenge"
    assert bot_preview.store_name == "Ozon"
    assert bot_preview.url == "https://ozon.ru/product/protected-item-123"

# Example: SSRF attempt degrades smoothly to fallback
ssrf_preview = await service.fetch_preview("http://169.254.169.254/latest/meta-data")
assert ssrf_preview.is_fallback is True
assert ssrf_preview.fallback_reason == "ssrf_blocked"
```

### 4. Cascading Metadata Parsing with JSON-LD `@graph` and `AggregateOffer`

Use [`HtmlMetadataExtractor.extract`](file:///home/src/wishenka/items/parser.py#L424-L631):

```python
from wishenka.items.parser import HtmlMetadataExtractor

html_content = """
<!DOCTYPE html>
<html>
<head>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "name": "Category Listing"
            },
            {
                "@type": "Product",
                "name": "Электрогриль Tefal — купить в интернет-магазине Ozon",
                "image": "https://cdn.example.com/grill.jpg",
                "offers": {
                    "@type": "AggregateOffer",
                    "lowPrice": "4990",
                    "highPrice": "6500",
                    "priceCurrency": "RUB"
                }
            }
        ]
    }
    </script>
</head>
<body></body>
</html>
"""

metadata = HtmlMetadataExtractor.extract(html_content, base_url="https://ozon.ru/product/grill")
assert metadata.title == "Электрогриль Tefal"  # Noise suffix cleanly stripped
assert metadata.price == 4990  # Extracted from lowPrice in AggregateOffer
assert metadata.currency == "RUB"
assert metadata.store_name == "Ozon"
```

### 5. Direct HTML Fetching with SSRF and Size Bounds

Use [`UrlMetadataService`](file:///home/src/wishenka/items/fetcher.py#L280-L522) and [`validate_url`](file:///home/src/wishenka/items/fetcher.py#L70-L99) for lower-level safe fetching:

```python
from wishenka.config import Settings
from wishenka.items.exceptions import ResponseBodyTooLargeError, SSRFBlockedError
from wishenka.items.fetcher import UrlMetadataService, validate_url

settings = Settings(ssrf_max_response_bytes=512 * 1024, ssrf_allowed_schemes=("https",))
fetcher = UrlMetadataService(settings=settings)
await validate_url("https://example.com/product/123", settings=settings)

# Safe high-level extraction (never raises, returns ExtractedMetadata)
metadata = await fetcher.fetch_and_extract("https://example.com/product/123")
print(metadata.title, metadata.price, metadata.store_name)

# Low-level fetching with explicit security exception handling
try:
    html_text, effective_url = await fetcher._fetch_html("https://127.0.0.1:8080/admin")
except SSRFBlockedError as exc:
    print(f"Blocked SSRF target: {exc.host} ({exc.ip_address}) - reason: {exc.reason}")
except ResponseBodyTooLargeError as exc:
    print(f"Payload exceeded {exc.max_allowed} bytes (actual: {exc.content_length})")
```

### 6. Direct IP, Hostname Validation, Policy Resolution, and DNS Cache Management

Use [`SSRFPolicy`](file:///home/src/wishenka/items/ssrf.py#L49-L77), [`get_default_ssrf_policy`](file:///home/src/wishenka/items/ssrf.py#L196-L211), [`resolve_ssrf_policy`](file:///home/src/wishenka/items/ssrf.py#L227-L242), [`redact_url_credentials`](file:///home/src/wishenka/items/ssrf.py#L112-L120), [`is_ip_safe`](file:///home/src/wishenka/items/ssrf.py#L284-L296), [`resolve_and_validate_host`](file:///home/src/wishenka/items/ssrf.py#L559-L689), [`DNSCache`](file:///home/src/wishenka/items/ssrf.py#L312-L371), and [`clear_dns_cache`](file:///home/src/wishenka/items/ssrf.py#L390-L392):

```python
import ipaddress
from wishenka.config import Settings
from wishenka.items.exceptions import SSRFBlockedError
from wishenka.items.ssrf import (
    DEFAULT_DNS_CACHE_CAPACITY,
    DEFAULT_DNS_CACHE_TTL_SECONDS,
    DNSCache,
    SSRFPolicy,
    clear_dns_cache,
    get_default_ssrf_policy,
    is_ip_safe,
    redact_url_credentials,
    resolve_and_validate_host,
    resolve_ssrf_policy,
)

# Policy resolution & credential redaction
default_policy = get_default_ssrf_policy()
strict_policy = resolve_ssrf_policy(
    settings=Settings(ssrf_forbidden_cidrs=("93.184.216.0/24",))
)
assert redact_url_credentials("https://user:secret@example.com/item") == "https://example.com/item"

# Direct IP checks (ambient default policy + optional custom forbidden_networks)
assert is_ip_safe("93.184.216.34") is True  # Public IP (example.com)
assert is_ip_safe("93.184.216.34", forbidden_networks=strict_policy.forbidden_networks) is False
assert is_ip_safe("127.0.0.1", forbidden_networks=()) is False  # Baseline loopback always blocked
assert is_ip_safe("10.0.0.1") is False  # RFC 1918 Private
assert is_ip_safe("169.254.169.254") is False  # Cloud metadata / Link-local
assert is_ip_safe("100.64.0.1") is False  # CGNAT
assert is_ip_safe("::ffff:127.0.0.1") is False  # IPv6-mapped IPv4 loopback

# Asynchronous DNS resolution check (caches validated public IPs for 60s TTL,
# revalidates cached hits against active forbidden_networks, and isolates
# single-flight coalescing per (hostname, active_networks); ports share both)
resolved_ips = await resolve_and_validate_host("example.com", port=443)
assert len(resolved_ips) > 0

# Clear the process-local DNS cache when needed (e.g. lifecycle resets or isolated tests)
clear_dns_cache()

# Standalone DNSCache instance with custom capacity and TTL
custom_cache = DNSCache(
    capacity=DEFAULT_DNS_CACHE_CAPACITY,
    ttl=DEFAULT_DNS_CACHE_TTL_SECONDS,
)
custom_cache.put("Shop.Example.COM.", ["93.184.216.34"])
assert custom_cache.get("shop.example.com") == ["93.184.216.34"]

try:
    await resolve_and_validate_host("localhost", port=80)
except SSRFBlockedError as exc:
    print(f"Hostname blocked: {exc.host} resolves to {exc.ip_address}")
```

### 7. Managing Wish Items and Piece Accounting via Domain Service

Shared wish methods (`create_wishlist`, `add_wish_item`, `reorder_wish_items`,
`archive_wish_item`, `restore_wish_item`) run on `RepoWishlistOps` inside
`WishlistStore.run_repository`. On `WishlistService.in_memory()` those names
log `wishlist_repository_path_required` and raise `WishlistNotFoundError`.
Reservation, quantity, and receipt methods still run their bodies when the
service has no store, and a store-backed service sends them through
`execute_wish`. See [Shared wishlist rule set](wishlists.md#shared-wishlist-rule-set).

The sample below uses a store-backed service for reservation, quantity, and
receipt calls, which go through `execute_wish`. It creates, reorders, archives,
and restores wishes with `RepoWishlistOps` inside `run_repository`. Each shared
call returns the object from that transaction. Piece checks that follow a wish
mutation read the reservation returned by `execute_wish`, or the aggregate
loaded by a later repository call.

```python
from wishenka.auth.models import AuthenticatedUser
from wishenka.items.models import ItemPriority
from wishenka.wishlists.exceptions import (
    CannotReduceQuantityBelowReservedError,
    WishlistArchivedError,
)
from wishenka.wishlists.repo_ops import RepoWishlistOps
from wishenka.wishlists.service import WishlistService, project_wish_item
from wishenka.wishlists.store import WishlistStore

store = WishlistStore("sqlite+aiosqlite:///:memory:")
await store.initialize()
# Reservation, quantity, and receipt methods on this service use execute_wish.
service = WishlistService(store)
owner = AuthenticatedUser(telegram_id=101, first_name="Alice", username="alice")
gifter = AuthenticatedUser(telegram_id=202, first_name="Bob", username="bob")

# 1. Create a wishlist and an item with piece quantity = 5
async def seed(repo):
    ops = RepoWishlistOps(repo)
    wishlist = await ops.create_wishlist(owner_id=owner.telegram_id, title="Birthday Wishlist")
    item1 = await ops.add_wish_item(
        actor=owner,
        wishlist_id=wishlist.id,
        title="Board Game Sets",
        quantity=5,
        price=2500,
        priority=ItemPriority.HIGH,
    )
    item2 = await ops.add_wish_item(
        actor=owner,
        wishlist_id=wishlist.id,
        title="Wireless Headphones",
        quantity=1,
        price=12000,
    )
    return wishlist, item1, item2

wishlist, item1, item2 = await store.run_repository(seed)
assert item1.display_order == 0
assert item1.desired_quantity == 5
assert item1.available_quantity == 5
assert item2.display_order == 1

# 2. Gifter reserves 2 units of item1 (wish transaction, not the repository path)
reservation = await service.create_reservation(item_id=item1.id, user=gifter, quantity=2)
assert reservation.wish_item.reserved_quantity == 2
assert reservation.wish_item.available_quantity == 3

# 3. Open promises do not set the minimum: reducing to 1 is allowed and over-books the item.
reduced = await service.update_wish_item(item_id=item1.id, actor=owner, quantity=1)
assert reduced.quantity == 1
assert reduced.reserved_quantity == 2  # The open promise remains intact.

# Restore quantity for the following examples.
restored_qty = await service.update_wish_item(item_id=item1.id, actor=owner, quantity=3)
assert restored_qty.available_quantity == 1

# Received units do set the minimum, even though the exception retains its legacy name.
await service.update_wish_item(item_id=item2.id, actor=owner, quantity=3)
await service.record_item_fulfillment(item_id=item2.id, actor=owner, received_quantity=2)
try:
    await service.update_wish_item(item_id=item2.id, actor=owner, quantity=1)
except CannotReduceQuantityBelowReservedError as exc:
    print(f"Reduction blocked: {exc}")

# 4. Atomic Reordering: Swap item2 and item1
async def reorder(repo):
    return await RepoWishlistOps(repo).reorder_wish_items(
        wishlist_id=wishlist.id,
        actor=owner,
        item_ids=[item2.id, item1.id],
    )

reordered = await store.run_repository(reorder)
assert reordered[0].id == item2.id
assert reordered[0].display_order == 0
assert reordered[1].id == item1.id
assert reordered[1].display_order == 1

# 5. Safe Archiving: Soft-deletes item1 while preserving the reservation
async def archive(repo):
    return await RepoWishlistOps(repo).archive_wish_item(
        wishlist_id=wishlist.id,
        item_id=item1.id,
        actor=owner,
    )

archived_view = await store.run_repository(archive)
assert archived_view.is_archived is True

async def load(repo):
    return await RepoWishlistOps(repo).get_wishlist_by_id(wishlist.id)

loaded = await store.run_repository(load)
stored_item1 = next(it for it in loaded.items if it.id == item1.id)
# Reservations remain safely intact:
assert len([r for r in stored_item1.reservations if r.status.value == "active"]) == 1

# Editing archived item is rejected (execute_wish)
try:
    await service.update_wish_item(item_id=item1.id, actor=owner, title="New Title")
except WishlistArchivedError:
    print("Archived item cannot be modified")

# 6. Restoration: Unarchives and appends item1 to the end of the active list
async def restore(repo):
    return await RepoWishlistOps(repo).restore_wish_item(
        wishlist_id=wishlist.id,
        item_id=item1.id,
        actor=owner,
    )

restored_view = await store.run_repository(restore)
assert restored_view.is_archived is False
assert restored_view.display_order == 1  # item2 is 0, so restored item takes 1

# 7. Surprise Invariant Projections
loaded = await store.run_repository(load)
stored_item1 = next(it for it in loaded.items if it.id == item1.id)
recipient_view = project_wish_item(stored_item1, current_user=owner)
assert recipient_view.is_recipient is True
assert not hasattr(recipient_view, "available_quantity")  # Zero reservation leakage

gifter_view = project_wish_item(stored_item1, current_user=gifter)
assert gifter_view.is_recipient is False
assert gifter_view.available_quantity == 1
assert gifter_view.is_reserved_by_me is True
assert gifter_view.my_reserved_quantity == 2
await store.dispose()
```

### 8. Invoking the REST API via HTTP Client

Using `httpx.AsyncClient` to perform CRUD operations against `/api/wishlists/{wishlist_id}/items`:

```python
import httpx

headers = {"Authorization": "Bearer <alice-session-token>"}

async with httpx.AsyncClient(base_url="https://api.wishenka.app") as client:
    # 1. Create item
    res = await client.post(
        "/api/wishlists/42/items",
        headers=headers,
        json={
            "title": "Mechanical Keyboard",
            "quantity": 2,
            "price": 15000,
            "priority": "high",
            "category": "Electronics",
        },
    )
    assert res.status_code == 201
    created_item = res.json()
    item_id = created_item["id"]

    # 2. List items
    res = await client.get("/api/wishlists/42/items", headers=headers)
    assert res.status_code == 200
    items = res.json()

    # 3. Update item
    res = await client.patch(
        f"/api/wishlists/42/items/{item_id}",
        headers=headers,
        json={"price": 14000, "description": "Cherry MX Blue switches"},
    )
    assert res.status_code == 200

    # 4. Reorder items (must supply exact active ID permutation)
    active_ids = [it["id"] for it in items]
    reversed_ids = list(reversed(active_ids))
    res = await client.put(
        "/api/wishlists/42/items/reorder",
        headers=headers,
        json={"item_ids": reversed_ids},
    )
    assert res.status_code == 200

    # 5. Archive item
    res = await client.post(
        f"/api/wishlists/42/items/{item_id}/archive",
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["is_archived"] is True

    # 6. Restore item
    res = await client.post(
        f"/api/wishlists/42/items/{item_id}/restore",
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["is_archived"] is False
```

### 9. Offline Replay, Recording, and CLI Audit with Marketplace Web Cassettes

The preview service accepts explicitly approved routes, not an injected HTTPX client. A direct
route is owned by the caller; close its transport after all previews complete:

```python
from wishenka.items.fetcher import PreviewTransportConfig, safe_direct_route
from wishenka.items.service import ItemPreviewService

route = safe_direct_route()
routes = PreviewTransportConfig(default=route, mounts={})
try:
    preview = await ItemPreviewService(routes=routes).fetch_preview("https://example.com/item")
finally:
    await route.transport.aclose()
```

For fixture-backed preview integration, load a cassette and supply its replay routes:

```python
from wishenka.items.cassettes import cassette_replay_routes, load_marketplace_cassette
from wishenka.items.service import ItemPreviewService

cassette = load_marketplace_cassette("ozon", "product")
routes = cassette_replay_routes(cassette)
target = cassette.interactions[0].request.uri
preview = await ItemPreviewService(routes=routes).fetch_preview(target)
```

The normal preview path validates DNS even for replay routes. Use the CLI `--verify` for fully
offline verification: its private fixture-only fetcher runs the preview and recorded redirect
chain without network or global DNS-cache changes. Missing interactions raise `CassetteMissError`.

CLI commands for offline cassette verification and controlled recording/refresh:

```bash
# Verify all 20 reference marketplace cassettes offline (product + antibot for 10 stores)
python -m wishenka.items.cassettes --verify

# Record or refresh a single marketplace cassette with automatic header/cookie/URI sanitization
python -m wishenka.items.cassettes \
  --mode refresh \
  --url "https://ozon.ru/product/besprovodnye-naushniki-sony-wh-1000xm5-123456789/" \
  --output tests/cassettes/marketplaces/ozon_product.yaml \
  --marketplace ozon \
  --scenario product

# Refresh all existing YAML cassettes in tests/cassettes/marketplaces/
python -m wishenka.items.cassettes --mode refresh
```

---

## Configuration & Security Constants

### Wishlist inventory lock

Set on the wishlist engine in [`_configure_immediate_transactions`](file:///home/src/wishenka/wishlists/store.py#L48-L68). There is no separate environment variable and no Redis client for this lock.

| Setting | Value | Where |
| --- | --- | --- |
| `PRAGMA journal_mode` | `WAL` | migration startup (`upgrade_to_head_sync`), once per database file; not set by `connect` |
| `PRAGMA foreign_keys` | `ON` | `connect` |
| `PRAGMA busy_timeout` | `5000` ms | `connect` and `begin`, before `BEGIN` or `BEGIN IMMEDIATE` |
| `isolation_level` | `None` | `connect`, so sqlite3 does not emit its own `BEGIN` |

### Network & Security Settings

Configurable SSRF defaults and validation live in [`wishenka/config.py`](file:///home/src/wishenka/config.py) (`Settings`), with policy enforcement and network constants in [`wishenka/items/ssrf.py`](file:///home/src/wishenka/items/ssrf.py), [`wishenka/items/fetcher.py`](file:///home/src/wishenka/items/fetcher.py), [`wishenka/items/marketplaces.py`](file:///home/src/wishenka/items/marketplaces.py), [`wishenka/items/service.py`](file:///home/src/wishenka/items/service.py), [`wishenka/items/cassettes.py`](file:///home/src/wishenka/items/cassettes.py), [`wishenka/web/app.py`](file:///home/src/wishenka/web/app.py), [`wishenka/web/routes/items_ui.py`](file:///home/src/wishenka/web/routes/items_ui.py), and [`wishenka/bot/__main__.py`](file:///home/src/wishenka/bot/__main__.py):

- **Environment Variable & `.env` Parsing (`SettingsConfigDict(env_prefix="WISHENKA_", env_file=".env", extra="ignore")`)**:
  - `ssrf_max_response_bytes` (`WISHENKA_SSRF_MAX_RESPONSE_BYTES`): `int = Field(default=DEFAULT_SSRF_MAX_RESPONSE_BYTES, ge=1)`. Pre-validator `_validate_ssrf_max_response_bytes` rejects `bool` and `float` before Pydantic `int` parsing, failing fast with `pydantic.ValidationError` on `0`, negative values, blanks, or non-integer strings.
  - `ssrf_allowed_schemes` (`WISHENKA_SSRF_ALLOWED_SCHEMES`): `Annotated[tuple[str, ...], NoDecode] = DEFAULT_SSRF_ALLOWED_SCHEMES`. Suppressing `pydantic-settings` auto-JSON decoding with `NoDecode` allows [`_parse_env_string_tuple`](file:///home/src/wishenka/config.py#L38-L65) to accept **both** JSON arrays (`'["https"]'`) and comma-separated strings (`'https'`, `'http, https'`), as well as Python string iterables. Validator [`_validate_ssrf_allowed_schemes`](file:///home/src/wishenka/config.py#L143-L163) rejects blank strings, empty comma segments (e.g. `"http, "`), internal whitespace, `"/"`, `":"`, non-strings, empty sequences (`()` / `'[]'`), and schemes outside `SUPPORTED_SSRF_SCHEMES = frozenset({"http", "https"})`, normalizing to lowercase and deduplicating in order.
  - `ssrf_forbidden_cidrs` (`WISHENKA_SSRF_FORBIDDEN_CIDRS`): `Annotated[tuple[str, ...], NoDecode] = DEFAULT_SSRF_FORBIDDEN_CIDRS`. Accepts **both** JSON arrays (`'["93.184.216.0/24"]'`) and comma-separated strings (`'93.184.216.0/24, 2001:db8::/32'`), plus Python string iterables. Validator [`_validate_ssrf_forbidden_cidrs`](file:///home/src/wishenka/config.py#L165-L183) rejects blank strings (`""`, `"   "`), empty comma segments (`"10.0.0.0/8, "`), entries containing whitespace, non-strings, and invalid CIDR syntax (`ipaddress.ip_network(item, strict=False)`), canonicalizing via `str(network)` and deduplicating in order. Empty sequences (`()` / `'[]'`) are accepted and represent zero additional configured CIDRs; baseline IP safety invariants in `is_ip_safe` remain unconditional.
- **Propagation**: `Settings` compiles to [`SSRFPolicy`](file:///home/src/wishenka/items/ssrf.py#L49-L77) and flows through [`create_app`](file:///home/src/wishenka/web/app.py#L185-L193), [`preview_item_input`](file:///home/src/wishenka/web/routes/items_ui.py#L479-L481) fallback, [`wishenka.bot.__main__.run()`](file:///home/src/wishenka/bot/__main__.py#L85), [`safe_direct_route`](file:///home/src/wishenka/items/fetcher.py#L218-L232), [`validate_url`](file:///home/src/wishenka/items/fetcher.py#L70-L99), [`UrlMetadataService`](file:///home/src/wishenka/items/fetcher.py#L280-L522), [`ItemPreviewService`](file:///home/src/wishenka/items/service.py#L67-L532), and [`SSRFSafeTransport`](file:///home/src/wishenka/items/ssrf.py#L912-L1087). Zero-argument callers resolve the ambient `get_default_ssrf_policy()` (cached per env/`.env` snapshot) or active `_active_policy_var`. `wishenka/config.py` imports no internal `wishenka.*` modules and emits no logs, keeping startup validation fail-fast and dependency-cycle free.

| Setting / Env Var / Constant | Default Value | Description |
| --- | --- | --- |
| `ssrf_max_response_bytes` / `WISHENKA_SSRF_MAX_RESPONSE_BYTES` / `MAX_RESPONSE_BYTES` | `2 * 1024 * 1024` (2 MB / `2,097,152` bytes) | Maximum permitted response size (`>= 1` integer) before aborting via `ResponseBodyTooLargeError`. |
| `ssrf_allowed_schemes` / `WISHENKA_SSRF_ALLOWED_SCHEMES` / `ALLOWED_SCHEMES` | `("http", "https")` / `frozenset({"http", "https"})` | Non-empty allowlist of URL schemes (JSON array or CSV string), bounded by `SUPPORTED_SSRF_SCHEMES`. |
| `SUPPORTED_SSRF_SCHEMES` | `frozenset({"http", "https"})` | Closed set of schemes accepted by `Settings` and `SSRFPolicy` validation. |
| `ssrf_forbidden_cidrs` / `WISHENKA_SSRF_FORBIDDEN_CIDRS` / `FORBIDDEN_NETWORKS` | 20 default IPv4/IPv6 CIDRs (`DEFAULT_SSRF_FORBIDDEN_CIDRS`) | Configurable CIDR blocklist (JSON array or CSV string); merged with unconditional baseline IP safety checks. |
| `DEFAULT_DNS_CACHE_TTL_SECONDS` | `60.0` (60 seconds) | Monotonic TTL for cached SSRF-validated DNS resolutions in `DNSCache`. |
| `DEFAULT_DNS_CACHE_CAPACITY` | `512` | Maximum normalized hostnames in `DNSCache` before LRU eviction. |
| `DEFAULT_TIMEOUT` | `httpx.Timeout(4.0, connect=2.0)` | `connect=2.0s` is the shared budget of one TCP connection across all pinned IPs (TLS handshake: same limit, counted separately). `4.0s` limits each read, write or pool wait. No total deadline. |
| `CONNECT_ATTEMPT_DELAY_SECONDS` | `0.25` | Delay before the next pinned IP is tried while earlier attempts are pending (`wishenka/items/dialer.py`; not configurable). |
| `MAX_PARALLEL_CONNECT_ATTEMPTS` | `4` | Maximum unfinished attempts per connection (`wishenka/items/dialer.py`; not configurable). |
| `DEFAULT_HEADERS` | iOS Safari Mobile UA, Ru/En Accept | Standard headers maximizing storefront compatibility. |
| Preview cache | 256 entries, 300 seconds maximum TTL | Per application instance; LRU eviction, origin freshness, and active `SSRFPolicy` hit revalidation apply. |
| Preview connection pool | 20 connections, 10 keep-alive, 5 seconds idle expiry | Lifespan-owned outbound transport; per application instance. |
| `TRACKING_QUERY_PREFIXES` | `("utm_",)` | Default prefixes stripped from URL queries (`DEFAULT_TRACKING_PREFIXES`). |
| `TRACKING_QUERY_KEYS` | Set of 13 ad click / affiliate keys | Default query keys stripped (`DEFAULT_TRACKING_KEYS`: `targeturl`, `clid`, `src`, `promo`, `track`, `_ref`, `ref`, `fbclid`, `gclid`, `yclid`, `dclid`, `sub_id`, `_bqv_`). |
| `marketplace_rules_path` / `WISHENKA_MARKETPLACE_RULES_PATH` | `None` | Optional path to external YAML or JSON marketplace & tracking rules file. When `None`, built-in defaults are used. |
| `marketplace_rules_hot_reload_enabled` / `WISHENKA_MARKETPLACE_RULES_HOT_RELOAD_ENABLED` | `True` | Enables background stat-polling hot-reload in FastAPI `lifespan` when `marketplace_rules_path` is set. |
| `marketplace_rules_reload_interval_seconds` / `WISHENKA_MARKETPLACE_RULES_RELOAD_INTERVAL_SECONDS` | `5.0` | Polling interval in seconds (`float > 0`) for [`watch_marketplace_rules`](file:///home/src/wishenka/web/app.py#L133-L155). |
| `CHALLENGE_SIGNATURES` | List of 23 anti-bot / WAF markers | Substrings scanned case-insensitively in HTML responses (Cloudflare, Qrator, DDoS-Guard, Yandex SmartCaptcha, Avito IP firewall, Ozon/WB/Megamarket challenges). |
| `WISHENKA_CASSETTE_MODE` | `"replay"` (default), `"record"`, `"refresh"` | Environment variable controlling `resolve_cassette_mode` when no explicit `mode` argument is supplied. |
| `DEFAULT_CASSETTES_DIR` | `tests/cassettes/marketplaces` | Default directory containing versioned marketplace YAML cassettes. |
| `SENSITIVE_HEADER_NAMES` / `SENSITIVE_HEADER_SUBSTRINGS` | Set of 16 names + 7 substrings | Headers stripped by `sanitize_headers` before persisting cassettes (`Authorization`, `Cookie`, `Set-Cookie`, `X-Api-Key`, `X-Csrf-Token`, client IP headers, etc.). |
| `SENSITIVE_QUERY_KEYS` | Set of 18 query parameter names | Query keys stripped by `sanitize_uri` (`token`, `access_token`, `api_key`, `session_id`, `password`, `signature`, etc.). |

### Forbidden Network CIDRs (`DEFAULT_SSRF_FORBIDDEN_CIDRS` / `FORBIDDEN_NETWORKS`)

The following 20 subnets comprise [`DEFAULT_SSRF_FORBIDDEN_CIDRS`](file:///home/src/wishenka/config.py#L14-L35) (and [`FORBIDDEN_NETWORKS`](file:///home/src/wishenka/items/ssrf.py#L44-L46)). They can be extended or replaced via `WISHENKA_SSRF_FORBIDDEN_CIDRS`, while baseline `ipaddress` safety checks in [`is_ip_safe`](file:///home/src/wishenka/items/ssrf.py#L284-L296) (`not ip.is_global`, `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, `is_unspecified`, plus recursive `ip.ipv4_mapped` unwrapping) remain **unconditionally enforced** even when `ssrf_forbidden_cidrs` is set to `()` or `'[]'`:
- `0.0.0.0/8` (Current network)
- `10.0.0.0/8` (Private RFC 1918)
- `100.64.0.0/10` (Shared Address Space / CGNAT)
- `127.0.0.0/8` (IPv4 Loopback)
- `169.254.0.0/16` (IPv4 Link-Local / AWS/GCP/Azure Metadata)
- `172.16.0.0/12` (Private RFC 1918)
- `192.0.0.0/24` (IETF Protocol Assignments)
- `192.0.2.0/24` (TEST-NET-1)
- `192.168.0.0/16` (Private RFC 1918)
- `198.18.0.0/15` (Network Benchmark Tests)
- `198.51.100.0/24` (TEST-NET-2)
- `203.0.113.0/24` (TEST-NET-3)
- `224.0.0.0/4` (IPv4 Multicast)
- `240.0.0.0/4` (Reserved)
- `255.255.255.255/32` (Broadcast)
- `::/128` (IPv6 Unspecified)
- `::1/128` (IPv6 Loopback)
- `fc00::/7` (IPv6 Unique Local Address / ULA)
- `fe80::/10` (IPv6 Link-Local Unicast)
- `ff00::/8` (IPv6 Multicast)

### External Marketplace Rules Configuration & Hot-Reload Lifecycle

[`wishenka/config.py`](file:///home/src/wishenka/config.py#L130-L132) exposes three `Settings` fields (`env_prefix="WISHENKA_"`):

- `marketplace_rules_path: str | None = None` (`WISHENKA_MARKETPLACE_RULES_PATH`)
- `marketplace_rules_hot_reload_enabled: bool = True` (`WISHENKA_MARKETPLACE_RULES_HOT_RELOAD_ENABLED`)
- `marketplace_rules_reload_interval_seconds: float = Field(default=5.0, gt=0)` (`WISHENKA_MARKETPLACE_RULES_RELOAD_INTERVAL_SECONDS`)

In [`create_app`](file:///home/src/wishenka/web/app.py#L254-L305) (`lifespan`):

1. On startup, calls `MarketplaceRegistry.configure(settings.marketplace_rules_path)`.
2. If `settings.marketplace_rules_path` is set and `settings.marketplace_rules_hot_reload_enabled` is `True`, starts background task `app.state.marketplace_rules_task` (`name="marketplace_rules_reloader"`) running [`watch_marketplace_rules`](file:///home/src/wishenka/web/app.py#L133-L155), which sleeps for `interval_seconds` and calls `await asyncio.to_thread(MarketplaceRegistry.reload_if_changed)`.
3. If `settings.marketplace_rules_path` is set and `marketplace_rules_hot_reload_enabled` is `False`, logs `marketplace_rules_watcher_disabled` (`reason="disabled_by_setting"`).
4. On shutdown, cancels `app.state.marketplace_rules_task` via `_stop_task` (which logs `marketplace_rules_watcher_stopped` on `asyncio.CancelledError`) and calls `MarketplaceRegistry.reset_to_defaults()`.

Example YAML configuration (`version: 1`):

```yaml
version: 1
tracking:
  prefixes: ["utm_"]
  keys: ["clid", "fbclid", "gclid", "yclid", "ref"]
  value_rules:
    - key: "from"
      match: "contains"  # "exact" | "prefix" | "contains"
      values: ["share"]
marketplaces:
  - name: "Ozon"
    domains: ["ozon.ru", "ozon.by", "ozon.kz"]
    icon_url: null
```

### Structured Audit and Operational Logging

All events are logged via structured extra dictionaries under logger names `"wishenka.items"` (URL parsing, SSRF policy, and preview pipeline), `"wishenka.web"` (web startup SSRF metadata), `"wishenka.wishlists"` (domain service lifecycle), `"wishenka.wishlists.store"` (wish-scoped inventory commit, busy, and rollback), `"wishenka.web.dependencies"` (shared-repository `wishlist_inventory_busy`, `event` only), `"wishenka.web.items"` (REST API layer), and `"wishenka.web.items_ui"` (TMA HTMX UI layer):

#### 1. Wish Items Lifecycle & Accounting Events (`wishenka.wishlists`, `wishenka.wishlists.store`, `wishenka.web.items`)

| Event Name | Level | Key Context Fields | Trigger Condition |
| :--- | :---: | :--- | :--- |
| `item_created` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `recipient_user_id`, `quantity`, `display_order`, `has_recipient` | Wish item successfully added to wishlist with auto-incremented `display_order`. |
| `item_updated` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `updated_fields`, `quantity`, `quantity_delta` | Wish item properties updated within reduction limits. |
| `item_archived` | `INFO` | `wishlist_id`, `item_id`, `actor_id` | Item safely soft-deleted while retaining all active reservations. |
| `item_restored` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `display_order`, `new_display_order` | Archived item restored and appended to the tail of the active list. |
| `items_reordered` | `INFO` | `wishlist_id`, `actor_id`, `item_count`, `count`, `item_ids` | Active items display order atomically permuted. |
| `item_quantity_reduction_rejected` | `WARNING` | `wishlist_id`, `item_id`, `actor_id`, `requested_quantity`, `received_quantity`, `reason` | Quantity is below received units. |
| `item_quantity_overbooked` | `WARNING` | `wishlist_id`, `item_id`, `actor_id`, `quantity`, `quantity_delta`, `notified_givers_count` | Quantity reduction leaves the wish over-booked. Restrict access to this diagnostic event: the count can reveal promise activity. |
| `wishlist_inventory_committed` | `INFO` | `item_id`, `operation`, `reservations_written` | `WishlistStore.execute_wish` after `COMMIT`. No row dump, title, or gifter identity. A failed attempt does not emit this event. |
| `wishlist_inventory_busy` | `WARNING` | Store save: `item_id` or `reservation_id`, `operation`. Shared repository: `event` only | `SQLITE_BUSY` after `busy_timeout` became `InventoryBusyError`. The wish is unchanged. No gifter id or name. A full-snapshot `execute` with no wish key omits the id. `get_wishlist_repository` (`wishenka.web.dependencies`) logs the same event once after the connection closes. That path raises `InventoryBusyError` and is not `wishlist_store_error`. |
| `wishlist_inventory_rolled_back` | `WARNING` | `error_type`, `item_id` or `reservation_id`, `operation` | Domain refusal (`WishlistError` or `ValueError`, including a quantity or membership check). The exception is re-raised. Driver text and gifter identity are omitted. |
| `wishlist_inventory_rolled_back` | `ERROR` | `error_type`, `item_id` or `reservation_id`, `operation` | Non-busy `SQLAlchemyError` only when the wish key is present (`item_id`, `reservation_id`, or `operation`). Re-raised as `RuntimeError` (`Wishlist storage operation failed`). |
| `wishlist_store_error` | `ERROR` | none | [`WishlistStore.execute`](file:///home/src/wishenka/wishlists/store.py#L1221) calls `_raise_for_storage_error` with no `item_id`, `reservation_id`, or `operation`. A full-snapshot `execute` omits the id and the operation. That branch logs this event for a non-busy `SQLAlchemyError`, then raises `RuntimeError` (`Wishlist storage operation failed`). |
| `item_inventory_busy` | `WARNING` | `operation`, `item_id` when the route is wish-scoped | `items.py` `execute` mapped `InventoryBusyError` to HTTP 503. The response body is the busy sentence and names no gifter. |
| `item_reorder_invalid` | `WARNING` | `wishlist_id`, `actor_id`, `reason` | Permutation integrity violation: duplicate IDs or set mismatch against active items. |
| `item_access_denied` | `WARNING` | `wishlist_id`, `actor_id`, `action`, `role`, `item_id` | Unauthorized actor denied permission to create, edit, reorder, archive, or restore items. |
| `item_not_found` | `WARNING` | `operation`, `item_id`, `actor_id` | HTTP route caught `ItemNotFoundError` or `WishlistNotFoundError` (returns 404). |
| `item_permission_denied` | `WARNING` | `operation` | HTTP route caught `PermissionDeniedError` (returns 403). |
| `item_conflict` | `WARNING` | `operation` | HTTP route caught `CannotReduceQuantityBelowReservedError` or `WishlistArchivedError` (returns 409). |
| `item_validation_error` | `WARNING` | `operation` | HTTP route caught `ValueError` on whitespace titles or invalid reorder permutations (returns 400). |

#### 2. Input Parsing, Preview & SSRF Telemetry Events (`wishenka.items`)

| Event Name | Level | Key Context Fields | Trigger Condition |
| :--- | :---: | :--- | :--- |
| `marketplace_url_cleaned` | `INFO` | `url_domain`, `removed_params_count`, `removed_keys` | Stripped marketing tracking parameters from URL before fetch. `url_domain` is `null` when no host can be determined. The Temu rule (`WISHENKA-412`) logs it with `url_domain="temu"` (kept `goods_id` not listed as removed); the Miravia rule (`WISHENKA-413`) logs it with `url_domain="miravia"` for stripped `utm_*`, `gclid`, and `fbclid` keys; the El Corte Inglés rule (`WISHENKA-414`) logs it with `url_domain="elcorteingles"` for stripped non-allowlisted or duplicate keys. |
| `marketplace_rule_matched` | `DEBUG` | `store_name`, `url_domain` | Target URL matched a registered marketplace rule. |
| `amazon_fallback_applied` | `DEBUG` | `url_domain`, `filled_fields` (subset of `title`, `price`, `image`) | Amazon.es fallback layer ran for an Amazon.es page. Emitted on every Amazon.es extraction, with an empty `filled_fields` when nothing was filled. No values are logged. |
| `amazon_price_ambiguous` | `DEBUG` | `candidates_count`, `is_range` | Amazon.es price skipped: several candidates or a single price range. Not emitted when there is no candidate. |
| `amazon_fallback_skipped` | `WARNING` | — (traceback attached) | Unexpected exception inside the Amazon.es fallback; the layer is skipped and extraction continues. |
| `strict_price_dropped` | `DEBUG` | `url_domain`, `reason` (`ambiguous_price` or `ambiguous_currency`) | Strict pricing (AliExpress, `WISHENKA-411`; Temu, `WISHENKA-412`; Miravia, `WISHENKA-413`; El Corte Inglés, `WISHENKA-414`) emptied price and currency: several distinct offer prices, or a price without an explicit currency. No values are logged. |
| `strict_list_price_ignored` | `DEBUG` | `url_domain`, `reason="list_price_ignored"` | Strict pricing removed a list, strikethrough, SRP or MSRP `priceSpecification` before reading the price. No values are logged. |
| `bound_offer_price_dropped` | `DEBUG` | `url_domain`, `reason` (`query_or_fragment`, `jsonld_budget_or_depth`, `jsonld_parse_error`, `product_or_offer_unbound`, `offer_url_or_value_invalid`) | Bound-offer pricing (`require_bound_offer=True`, Miravia `WISHENKA-413`) rejected price/currency extraction. No values are logged. |
| `bound_offer_price_cleared` | `INFO` | `url_domain`, `reason="response_url_mismatch"` | `ItemPreviewService` cleared bound-offer `price` and `currency` because `target_url != response_url` after redirects (`WISHENKA-413`). |
| `marketplace_rules_loaded` | `INFO` | `rules_path`, `marketplaces_count`, `tracking_prefixes_count`, `tracking_keys_count`, `tracking_value_rules_count` | Initial external marketplace & tracking rules file loaded into active snapshot. |
| `marketplace_rules_reloaded` | `INFO` | `rules_path`, `marketplaces_count`, `tracking_prefixes_count`, `tracking_keys_count`, `tracking_value_rules_count` | External marketplace & tracking rules file hot-reloaded after `stat` change. |
| `marketplace_rules_load_failed` | `ERROR` | `rules_path`, `error_type` | Initial load of external rules file failed; falls back to built-in defaults. |
| `marketplace_rules_reload_failed` | `ERROR` | `rules_path`, `error_type` | Hot-reload or `stat()` failed; preserves last valid `MarketplaceRulesSnapshot`. |
| `marketplace_rules_watcher_started` | `INFO` | `rules_path`, `interval_seconds` | Background hot-reload watcher task started in FastAPI `lifespan` (`wishenka.web`). |
| `marketplace_rules_watcher_disabled` | `INFO` | `rules_path`, `reason` | `marketplace_rules_path` is set but `marketplace_rules_hot_reload_enabled=False` (`wishenka.web`). |
| `marketplace_rules_watcher_stopped` | `INFO` | — | Background hot-reload watcher exited on cancellation (`wishenka.web`). |
| `marketplace_rules_watcher_error` | `ERROR` | `error_type` | Unexpected exception in `watch_marketplace_rules` (`logger.exception`, `wishenka.web`). |
| `jsonld_graph_traversal` | `DEBUG` | `graph_items_count` | Entering a `list` or `dict` JSON-LD `@graph` container during discovery (scalar item count only). |
| `jsonld_parse_skipped` | `DEBUG` | — | Malformed or excessively nested JSON-LD was skipped. |
| `jsonld_type_limit` | `DEBUG` | `visited_nodes` | Product `@type` inspection reached `depth > 128` or `20,000` visited nodes (also replayed on discovery-local memo hits). |
| `jsonld_discovery_limit` | `DEBUG` | `visited_nodes` | Product discovery reached `depth > 128` or `20,000` visited nodes with pending stack frames remaining. |
| `jsonld_aggregate_offer_extracted` | `DEBUG` | `url_domain`, `offer_price`, `low_price`, `high_price` | Extracted price from Schema.org `AggregateOffer`. |
| `metadata_extraction_started` | `DEBUG` | `url_domain`, `parser_stage="start"` | Commenced HTML parsing and metadata extraction. |
| `metadata_stage_resolved` | `DEBUG` | `url_domain`, `parser_stage` (`json_ld`, `opengraph`) | Intermediate parsing stage successfully resolved fields. |
| `metadata_extraction_completed` | `INFO` | `url_domain`, `duration_ms`, `has_title`, `has_price`, `has_image` | HTML extraction completed; fields resolved. |
| `item_preview_anti_bot` | `WARNING` | `status_code`, `url_domain`, `input_type`, `duration_ms`, `fallback_reason` | Intercepted anti-bot gate (`403`, `429`, `503`, or `200 OK` HTML matching `CHALLENGE_SIGNATURES` including Russian marketplace anti-bot screens). |
| `item_preview_non_product_link` | `INFO` | `url_domain`, `input_type`, `fallback_reason="not_a_product_link"` | AliExpress or Temu link on an in-scope host without a product id (for Temu also an unsafe slug); returned before cache and network (`WISHENKA-411`, `WISHENKA-412`). |
| `item_preview_redirect_rejected` | `WARNING` | `url_domain`, `response_domain`, `input_type`, `fallback_reason="redirected_off_product"` | The final URL after redirects does not identify the same AliExpress or Temu product (`WISHENKA-411`, `WISHENKA-412`). Domains only, no links or ids. |
| `anti_bot_challenge_detected` | `INFO` | `status_code`, `url_domain`, `input_type`, `duration_ms`, `fallback_reason` | Telemetry signal for anti-bot degradation monitoring (`status_code=200` on `200 OK` HTML challenges). |
| `cassette_loaded` | `DEBUG` | `cassette_path`, `marketplace`, `scenario`, `interactions_count` | YAML cassette file loaded and parsed from disk. |
| `cassette_saved` | `DEBUG` | `cassette_path`, `marketplace`, `scenario`, `interactions_count` | Sanitized YAML cassette persisted to disk. |
| `cassette_replay_hit` | `DEBUG` | `method`, `uri`, `status_code`, `mode`, `marketplace`, `scenario` | Incoming request matched a recorded interaction in `REPLAY` or `RECORD` mode. |
| `cassette_miss` | `WARNING` | `method`, `uri`, `cassette_path`, `marketplace`, `scenario` | Unrecorded request encountered in offline `REPLAY` mode before raising `CassetteMissError` (`uri` is sanitized via `sanitize_uri`). |
| `cassette_recorded` | `INFO` | `method`, `uri`, `status_code`, `mode`, `marketplace`, `scenario`, `cassette_path` | New interaction fetched, sanitized, and recorded in `RECORD` mode. |
| `cassette_refreshed` | `INFO` | `method`, `uri`, `status_code`, `mode`, `marketplace`, `scenario`, `cassette_path` | Existing interaction re-fetched, sanitized, and overwritten in `REFRESH` mode. |
| `item_preview_plain_text` | `DEBUG` | `input_type`, `duration_ms` | Non-URL text input processed without network calls. |
| `input_classified` | `DEBUG` | `input_type`, `url_domain`, `has_residual` | Input classified. `url_domain` is the `extract_domain` host, `null` for plain text, a truncated link or an undetermined host (see the known limits below). |
| `item_preview_invalid_url` | `WARNING` | `input_type`, `duration_ms`, `fallback_reason="invalid_url"` | Link cut inside its credentials or impossible to clean; rejected before cache and fetch. No link, domain or exception text; truncation is not distinguished. |
| `ssrf_policy_loaded` | `DEBUG` | `component`, `source` (`"default_settings"`), `max_response_bytes`, `allowed_schemes`, `forbidden_cidr_count` | Ambient default `SSRFPolicy` loaded/reloaded from `Settings()` when env/`.env` snapshot initializes or changes. |
| `ssrf_policy_configured` | `DEBUG` | `component` (`"SSRFSafeTransport"`, `"UrlMetadataService"`, `"ItemPreviewService"`), `source` (`"settings"`, `"policy"`, `"max_bytes_override"`), `max_response_bytes`, `allowed_schemes`, `forbidden_cidr_count` | Component initialized with an explicit `Settings`, `SSRFPolicy`, or `max_bytes` override. |
| `preview_cache_lookup` | `DEBUG` | `cache_outcome` (`hit`, `miss`) | Cache lookup without logging its URL or key. |
| `preview_cache_revalidation_evicted` | `DEBUG` | `url_domain`, `destination_count` | Cached `PreviewCache` entry evicted after failing active `SSRFPolicy` revalidation (`validate_url`). |
| `item_preview_success` | `INFO` | `url_domain`, `duration_ms`, `input_type`, `is_fallback=False` | Successful link preview retrieval (HTTP 200). |
| `item_preview_ssrf_blocked` | `WARNING` | `url`, `url_domain`, `host`, `ip`, `reason`, `forbidden_cidr_count`, `input_type`, `duration_ms`, `fallback_reason="ssrf_blocked"` | SSRF attempt caught during preview generation (credential-redacted `url`); returns fallback. |
| `item_preview_invalid_scheme` | `WARNING` | `url`, `url_domain`, `scheme`, `allowed_schemes`, `reason="invalid_scheme"`, `input_type`, `duration_ms`, `fallback_reason="ssrf_blocked"` | Disallowed URL scheme caught against active `SSRFPolicy` (credential-redacted `url`); returns fallback. |
| `item_preview_response_too_large` | `WARNING` | `url`, `url_domain`, `content_length`, `max_allowed`, `reason="response_too_large"`, `input_type`, `duration_ms`, `fallback_reason="response_too_large"` | Oversized payload exceeding active `max_bytes` caught during preview generation (credential-redacted `url`); returns fallback. |
| `item_preview_timeout` | `WARNING` | `url_domain`, `duration_ms`, `fallback_reason="timeout"` | `httpx.TimeoutException`: connect budget exhausted, TLS handshake timeout, or a single read, write or pool wait over its limit. |
| `item_preview_http_error` | `WARNING` | `status_code`, `url_domain`, `duration_ms`, `fallback_reason="http_error"` | Upstream HTTP $\ge 400$ error handled safely. |
| `item_preview_network_error` | `WARNING` | `url_domain`, `duration_ms`, `fallback_reason="http_error"` | Network transport error handled safely. |
| `item_metadata_parsing_error` | `ERROR` | `url_domain`, `duration_ms`, `fallback_reason="http_error"` | Unexpected HTML parsing failure during extraction. |
| `ssrf_blocked` | `WARNING` | `host`, `ip`, `reason`, `forbidden_cidr_count`, `cache_revalidation`, `url`, `scheme`, `allowed_schemes`, `path` (variant-dependent) | Low-level SSRF rejection on `validate_url`, redirect hook, DNS lookup, `DNSCache` revalidation (`cache_revalidation=True`), or transport (`reason`: `"forbidden_ip"`, `"credentials"`, `"invalid_scheme"`, `"uds"`, `"missing_host"`). Credential-redacted `url` is included for `"invalid_scheme"`/`"missing_host"`; `"credentials"` logs `host` only. |
| `ssrf_transport_rejected` | `WARNING` | `reason` (`"proxy"` / `"uds"`) | `SSRFSafeTransport.__init__` rejected an unsupported `proxy` or `uds` configuration (fail closed, without logging URL credentials). |
| `ssrf_httpcore_exception_mapped` | `DEBUG` | `source_exception`, `mapped_exception` | `_map_httpcore_exceptions` translated a public `httpcore` transport/protocol/timeout exception to its `httpx` equivalent. |
| `ssrf_transport_closed` | `DEBUG` | — | `SSRFSafeTransport.aclose()` closed the underlying `httpcore.AsyncConnectionPool`. |
| `payload_size_violation` | `WARNING` | `url`, `content_length` or `streamed_bytes`, `max_allowed`, `reason` | `Content-Length` (`"content_length_exceeded"`) or streaming chunks (`"stream_chunk_overflow"`) exceed configured `self.max_bytes` (credential-redacted `url`). |
| `fetch_and_extract_fallback` | `WARNING` | `url`, `error` | `UrlMetadataService.fetch_and_extract` caught fetch/parse failure and returned fallback `ExtractedMetadata`. `url` is sanitized; for an uncleanable link it is `[invalid-url]` and `error` is the exception class name. |
| `dns_cache_hit` | `DEBUG` | `host`, `port` (current call), `ip_count`, `forbidden_cidr_count` | Unexpired SSRF-validated IP list returned from `DNSCache` after active-policy CIDR revalidation. The result may have been resolved for another port. |
| `dns_cache_miss` | `DEBUG` | `host`, `port` (initiator) | Cold or expired hostname with no unfinished check to join: the caller creates the shared resolution task. |
| `dns_single_flight_coalesced` | `DEBUG` | `host`, `port` (joining call) | Concurrent request joined an already in-flight DNS resolution on the same event loop. |
| `dns_cache_expired` | `DEBUG` | `host` | Cached DNS entry's monotonic TTL elapsed and was lazily removed on lookup. |
| `dns_cache_evicted` | `DEBUG` | `evicted_host`, `capacity` | Least-recently-used DNS cache entry evicted to stay within `capacity`. |
| `dns_resolution_start` | `DEBUG` | `host` (raw input), `clean_host`, `port` (initiator, used for the DNS query) | Starting asynchronous DNS resolution. |
| `dns_resolution_success` | `DEBUG` | `host`, `resolved_ips` | Successfully resolved hostname to safe IPs. |
| `dns_resolution_failed` | `INFO` | `host`, `error` | Host failed to resolve (NXDOMAIN, gaierror). |
| `ssrf_pinned_cache_miss` | `DEBUG` | `host`, `port`, `policy_source` (`"pinned"` / `"ambient"`), `forbidden_cidr_count` | Defense-in-depth fallback resolution when `_pinned_ips_var` has no entry for `(host, port)`. |
| `ssrf_no_validated_ips` | `WARNING` | `host`, `port` | `connect_tcp` aborted because no validated IP addresses are available. |
| `ssrf_pinned_connect_failed` | `DEBUG` | `host`, `ip`, `port`, `error` | A started attempt failed or was cut off by the budget (`error="connect budget exhausted"`). Not logged for attempts cancelled because another one won or the caller was cancelled. |
| `ssrf_all_pinned_connects_failed` | `WARNING` | `host`, `port`, `attempted_count`, `error`, `budget_exhausted` (only when `true`) | No connection to `host:port`: all addresses failed, the budget ran out, or an attempt raised an unexpected exception. `attempted_count` counts started attempts, not the host's addresses. |
| `ssrf_surplus_connection_close_failed` | `DEBUG` | `error` | Closing a surplus stream failed (`wishenka/items/dialer.py`); the connection result is unchanged. |
| `ssrf_request_dispatch` | `DEBUG` | `url`, `host`, `scheme`, `pinned_ip_count` | Outbound request verified, IPs pinned, and request dispatched. |
| `url_fetch_success` | `INFO` | `url`, `effective_url`, `bytes` | Successfully streamed and decoded response body. |

##### Matching DNS Records

A `port` field names the port of the call that produced the record, not a property of the cached or shared result. `dns_resolution_success`, `dns_resolution_failed` and `ssrf_blocked` carry no port.

- `host` is not spelled the same way everywhere. Search by name ignoring case, trailing dots and square brackets. For an IDN name search both the Unicode and the Punycode spelling (the pre-check and the connect-time lookup can differ, WISHENKA-405):
  - `dns_cache_hit`, `dns_cache_miss` and `dns_single_flight_coalesced`: brackets stripped, original case and trailing dots kept;
  - `dns_resolution_start`: `host` is the raw input; `clean_host` is a separate field with brackets stripped;
  - `dns_cache_expired` (`host`) and `dns_cache_evicted` (`evicted_host`): the normalized name;
  - `dns_resolution_failed` and, for domain names, `dns_resolution_success`: brackets stripped, in the spelling of the check's creator;
  - `ssrf_blocked` from the resolver or cache revalidation, and `dns_resolution_success` for an IP literal: the raw input;
  - `ssrf_blocked` for credentials or a disallowed scheme: the host as parsed from the URL (`request.url.host` in the transport), not the raw input.
- `dns_cache_hit` has only the current call's port, and `dns_single_flight_coalesced` only the joining call's port. The port of the DNS query is in the earlier `dns_cache_miss` and `dns_resolution_start` for the same name.
- With different forbidden-network sets, one name can have two checks. `dns_cache_miss` and `dns_single_flight_coalesced` do not name the set, so a join cannot always be matched to its check. The same applies to `dns_cache_hit`: it does not say which check filled the entry (its `forbidden_cidr_count` describes the current caller).
- If a private preview created the check, its `dns_cache_miss` and `dns_resolution_start` are suppressed. A public call, also on another port, can then log `dns_cache_hit` or `dns_single_flight_coalesced` with no record of the DNS query. This is the current behaviour; whether to change it is part of the open decision (WISHENKA-404).

#### 3. TMA HTMX Wish Item UI Events (`wishenka.web.items_ui`)

| Event Name | Level | Key Context Fields | Trigger Condition |
| :--- | :---: | :--- | :--- |
| `ui_item_quick_add_preview` | `INFO` | `wishlist_id`, `actor_id`, `user_id`, `input_type`, `domain`, `store_name`, `is_fallback`, `duration_ms` | Universal input classified (`PLAIN_TEXT` or URL) and live preview card or fallback rendered. For URLs, `domain` comes only from the sanitized `preview.url` (`null` for `invalid_url`). |
| `ui_item_quick_add_success` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `user_id`, `has_link`, `price`, `quantity` | Wish item created via Quick Add Bar or creation modal with HTMX OOB resets. |
| `ui_item_edit_opened` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `user_id`, `mode`, `received_quantity` (edit only), `is_collaborative` | Detailed item creation (`mode="create"`) or edit (`mode="edit"`) BottomSheet modal opened. |
| `ui_reduction_lock_rejected` | `WARNING` | `wishlist_id`, `item_id`, `actor_id`, `user_id`, `requested_quantity`, `received_quantity` | Edit submission rejected with HTTP 409 due to quantity below received units. |
| `ui_item_edit_busy` | `WARNING` | `wishlist_id`, `item_id` | Edit modal returned HTTP 503. The sentence names no gifter. |
| `ui_item_edit_validation_error` | `WARNING` | `stage`, `status_code`, `wishlist_id`, `item_id`, `actor_id`, `user_id` | Edit modal form or domain validation failed (HTTP 400). User-entered strings are omitted. |
| `ui_item_quick_add_validation_error` | `WARNING` | `reason`, `status_code`, `wishlist_id`, `actor_id`, `user_id` | Quick-add submission failed validation (HTTP 400). User-entered strings are omitted. `reason="empty_title"` includes the refusal of a truncated link with an empty title. |
| `ui_modal_domain_error` | `WARNING` | `operation`, `error_type`, `status_code`, `wishlist_id`, `item_id`, `actor_id`, `user_id` | Modal/UI route encountered `WishlistArchivedError` (409) or missing/forbidden resource (404) and returned an OOB `#list-notice`. |
| `ui_item_edit_saved` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `user_id`, `quantity`, `has_recipient` | Wish item attributes and collaborative recipient targeting saved via edit modal. |
| `ui_item_archived` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `user_id` | Wish item safely archived via HTMX UI while preserving gifter reservations. |
| `ui_item_restored` | `INFO` | `wishlist_id`, `item_id`, `actor_id`, `user_id` | Archived wish item restored to the active list via HTMX UI. |

#### 4. Web Application Startup SSRF Metadata (`wishenka.web`)

Inside [`create_app`](file:///home/src/wishenka/web/app.py#L209-L220) lifespan, `"Wishenka web application starting up"` (`INFO` on logger `wishenka.web`) logs bounded SSRF configuration metadata alongside application runtime fields:
- `ssrf_max_response_bytes`: configured `settings.ssrf_max_response_bytes` integer limit.
- `ssrf_allowed_schemes`: `list(settings.ssrf_allowed_schemes)` (e.g. `["http", "https"]` or `["https"]`).
- `ssrf_forbidden_cidr_count`: `len(settings.ssrf_forbidden_cidrs)` (bounded scalar count; full CIDR lists and application secrets are never dumped).

### Privacy & Data Protection Guarantees

In accordance with security requirements:
- **Zero Capability Token Leaks**: Wishlist capability tokens (`public_token`, `invite_token`) are strictly omitted from item logs and exceptions.
- **Credential handling**: Outbound requests reject URL userinfo and authorization headers.
  On the preview path, only `ItemPreviewDTO.url` always comes from
  [`sanitize_link`](file:///home/src/wishenka/items/ssrf.py#L123-L129) output of the input link.
  The domain and store name come from it until there is a response. On success, anti-bot,
  HTTP-error and metadata parsing failure outcomes, they come from the final response URL after
  redirects (host only), and on success `extracted.store_name` from the page takes priority. The
  web route logs the domain of `ItemPreviewDTO.url`; `input_classified`
  logs only the `extract_domain` host. A truncated or uncleanable link is rejected as
  `invalid_url`. SSRF and size warning logs redact
  the URL with [`redact_url_credentials`](file:///home/src/wishenka/items/ssrf.py#L112-L120).
  **This does not stop credentials from being saved, shown or logged in every case**; see the
  known limits below.
- **Known limits of credential handling**:
  - Credentials can still be saved or shown as titles and links
    ([WISHENKA-397](https://pypost.atlassian.net/browse/WISHENKA-397)):
    - web quick add with an empty `title` uses the raw input (except a detected truncated link);
    - the bot draft stores the classifier's or the raw link, not the sanitized one, and the
      details form takes the link from the raw input when none is passed;
    - the direct link fields (web quick add `link`, create and edit modals, REST create and
      update, bot draft link edit) do not remove credentials;
    - `residual_text` can keep credentials of schemeless or foreign-scheme links
      (`u:p@host.com`, `ftp://u:p@host.com`) and of a second link in the same message.
  - A dotted username in a schemeless or foreign-scheme link can be taken for the domain
    ([WISHENKA-397](https://pypost.atlassian.net/browse/WISHENKA-397)).
    `john.de:pass@host.com`, `john.de@host.com` and `ftp://john.de:pass@host.com` yield
    `normalized_url` `https://john.de` and store name `john.de`, so the username is logged as the
    domain and fetched (including a DNS lookup). In the forms with a password, such as the first,
    `:pass@host.com` also stays in the residual title.
  - Some truncated forms are not detected, for example `https://john smith@host.com` or
    `https://john.doe:12 34@host.com`. The name can reach logs, the store name and DNS, and the
    password tail can reach the title
    ([WISHENKA-398](https://pypost.atlassian.net/browse/WISHENKA-398)).
  - The web preview and details form do not cap input length, and the classifier's regular
    expressions backtrack quadratically on long input
    ([WISHENKA-399](https://pypost.atlassian.net/browse/WISHENKA-399)).
  - Exception text logged by `item_preview_network_error` and `item_metadata_parsing_error` has
    not been audited ([WISHENKA-400](https://pypost.atlassian.net/browse/WISHENKA-400)).
  - Accepted without a ticket: formally valid forms such as `https://u:12/w@host` are ordinary
    links (`u` is the domain and the password stays in the link); secrets in query parameters are
    not removed; previously saved links and store names are not rewritten.
- **Bounded Policy Telemetry**: Startup and policy logs emit scalar bounds (`ssrf_forbidden_cidr_count`, `forbidden_cidr_count`, `max_response_bytes`, `allowed_schemes`) rather than dumping full CIDR lists.
- **No Payload Leaks**: Raw HTML bodies, full upstream responses, and long user notes are never dumped into logs.
- **Tracking Parameter Value Isolation**: URL tracking removal logs list sanitized key names only (`removed_keys=["utm_source"]`), strictly omitting query parameter values that might contain sensitive affiliate IDs or campaign tokens.
- **No Internal IP Leak to Clients**: Client-facing DTOs (`ItemPreviewDTO`) receive generic `fallback_reason="ssrf_blocked"`; internal IP details remain isolated to server audit logs.
- **No gifter on a busy wish**: `InventoryBusyError`, the HTTP 503 detail, the edit-modal sentence, and `wishlist_inventory_busy` / `wishlist_inventory_rolled_back` / `item_inventory_busy` / `ui_item_edit_busy` omit gifter ids and names.
- **Clean Domains**: Domains are extracted without ports or query parameters (`url_domain`) for clean metric aggregation.

---

## Troubleshooting

### Garbled text or missing structured product metadata

- **Symptom**: A preview contains replacement characters, incorrect Cyrillic text, or misses a
  product present in JSON-LD.
- **Cause**: A legacy charset declaration may be wrong or an undeclared page may be ambiguous.
  Invalid JSON-LD and products beyond the fixed traversal limits (`20,000` visited nodes or
  depth `128` in discovery or `@type` inspection; pending dictionary processing stops once
  `20,000` discovery visits are reached) are skipped.
- **Resolution**: Compare the response bytes, `Content-Type` charset and early meta declarations
  in a controlled environment; avoid logging page contents. At `DEBUG` level, inspect
  `jsonld_parse_skipped`, `jsonld_graph_traversal`, `jsonld_discovery_limit`, and
  `jsonld_type_limit` (which also replays on discovery-local memo hits without logging raw
  `@type` tokens or node values). Users can edit fields manually. Run
  `.venv/bin/pytest tests/test_encoding_nested_graph.py tests/test_jsonld_traversal_bounds.py`
  for offline encoding and bounded-traversal regressions (covering `_jsonld_traversal_diagnostics`
  and `262`/`131` pending-record bounds); expanding the encoding calibration corpus remains
  tracked in WISHENKA-117.

### 1. SSRF Blocked Targets (`fallback_reason="ssrf_blocked"`)

- **Symptom**: `ItemPreviewDTO` returns with `is_fallback=True` and `fallback_reason="ssrf_blocked"`.
- **Cause**: The input URL points to an IP or domain resolving to localhost (`127.0.0.1`, `::1`), private networks (`10.x`, `172.16.x`, `192.168.x`), cloud metadata (`169.254.169.254`), CGNAT (`100.64.x`), or a custom range configured in `WISHENKA_SSRF_FORBIDDEN_CIDRS` (including after a `DNSCache` or `PreviewCache` hit revalidation against a stricter active policy).
- **Resolution**: This is the intended security defense. Check server logs under `event="ssrf_blocked"` or `event="item_preview_ssrf_blocked"` for the destination host, resolved IP, `reason`, `forbidden_cidr_count`, and `cache_revalidation=True` (when a warm `DNSCache` hit was rejected by the active policy; `PreviewCache` evictions log `preview_cache_revalidation_evicted` at `DEBUG`). Verify `WISHENKA_SSRF_FORBIDDEN_CIDRS` in `.env` or environment variables (note that baseline `ipaddress` protections in `is_ip_safe` remain enforced even if `WISHENKA_SSRF_FORBIDDEN_CIDRS='[]'`). Note that `DNSCache` never caches negative results (`SSRFBlockedError`, `socket.gaierror`, or empty IP lists), so fixing an upstream DNS record takes effect immediately on the next request (or after at most `DEFAULT_DNS_CACHE_TTL_SECONDS = 60.0` seconds if a previous public IP entry was cached; call `clear_dns_cache()` in tests or interactive sessions to flush immediately). If a host fails DNS resolution or all pinned IPs fail to connect, inspect `dns_resolution_failed`, `ssrf_no_validated_ips`, and `ssrf_all_pinned_connects_failed` (in `DEBUG`, `ssrf_policy_loaded`, `ssrf_policy_configured`, `dns_cache_hit`, `dns_cache_miss`, `dns_single_flight_coalesced`, `dns_cache_expired`, `dns_cache_evicted`, and `ssrf_pinned_connect_failed` trace policy resolution, DNS caching, and per-IP failover attempts).

### 2. Disallowed URL Schemes or Invalid SSRF Startup Config (`fallback_reason="ssrf_blocked"` / `ValidationError`)

- **Symptom**: `fallback_reason="ssrf_blocked"` is returned for links using schemes like `ftp://`, `file://`, `data:`, or `http://` when `WISHENKA_SSRF_ALLOWED_SCHEMES` is restricted to `https`; or application startup / `Settings()` raises `pydantic.ValidationError` on invalid `WISHENKA_SSRF_*` values.
- **Cause**: Runtime requests are checked against `SSRFPolicy.allowed_schemes` (default `("http", "https")`, configurable via `WISHENKA_SSRF_ALLOWED_SCHEMES`). Startup configuration fails fast if `WISHENKA_SSRF_MAX_RESPONSE_BYTES` is non-integer/`bool`/`float`/`< 1`, if `WISHENKA_SSRF_ALLOWED_SCHEMES` is empty/malformed/outside `{"http", "https"}`, or if `WISHENKA_SSRF_FORBIDDEN_CIDRS` contains blank strings, trailing empty comma items (e.g. `"10.0.0.0/8, "`), or invalid CIDR blocks.
- **Resolution**: Check `item_preview_invalid_scheme` / `ssrf_blocked` (`reason="invalid_scheme"`, `allowed_schemes`) and `wishenka.web` startup `ssrf_allowed_schemes` metadata. Ensure `WISHENKA_SSRF_ALLOWED_SCHEMES` and `WISHENKA_SSRF_FORBIDDEN_CIDRS` are either valid JSON string arrays (e.g. `'["https"]'`) or comma-separated strings without trailing commas (e.g. `'https'` or `'http, https'`). Users can still complete item creation manually when a URL falls back.

### 3. Response Body Exceeds Configured Size Limit (`fallback_reason="response_too_large"`)

- **Symptom**: `ItemPreviewDTO` returns with `is_fallback=True` and `fallback_reason="response_too_large"`.
- **Cause**: The target URL serves a response body larger than the configured ceiling (`ssrf_max_response_bytes` / `WISHENKA_SSRF_MAX_RESPONSE_BYTES`, defaulting to 2 MB / `2,097,152` bytes, or an explicit `UrlMetadataService(max_bytes=...)` override).
- **Resolution**: Check server logs for `event="payload_size_violation"` and `event="item_preview_response_too_large"` (`max_allowed`, `content_length` / `streamed_bytes`, and `reason="content_length_exceeded"` or `"stream_chunk_overflow"`). Adjust `WISHENKA_SSRF_MAX_RESPONSE_BYTES` if larger legitimate HTML documents must be parsed; otherwise the preview degrades gracefully to manual entry, protecting the worker from OOM failures. To verify all configurable SSRF settings, env formats, fail-fast validation, cache revalidation, and observability contracts offline, run `.venv/bin/pytest tests/test_ssrf_configurable_settings.py` (uses `pytestmark = pytest.mark.timeout(30)` in [`tests/test_ssrf_configurable_settings.py`](file:///home/src/tests/test_ssrf_configurable_settings.py#L53)).

### 3a. Link Rejected Before Fetch (`fallback_reason="invalid_url"`)

- **Symptom**: The preview has no URL or store name (a truncated link has no title either), and
  `item_preview_invalid_url` is logged. Quick add with an empty title may answer `400`.
- **Cause**: The link cannot be cleaned (no host, invalid port, unparsable) or was cut inside its
  credentials. The truncation rule also has false positives that give the same result, for
  example `<a href="https://shop.ru">mail@x.ru</a>`, `https://intranet:8080 ... a@mail.ru`, or a
  link with a password followed by an e-mail address. A punctuation mark attached to a port
  without a path, as in `(https://shop.ru:443),`, also makes the link uncleanable.
- **Resolution**: Paste only the link, without credentials, or type a title in the preview card.
  The log omits the link on purpose, so reproduce with synthetic values.

### 3b. AliExpress Link Is Not a Product Page or Redirects Away (`fallback_reason="not_a_product_link"` / `"redirected_off_product"`)

- **Symptom**: An AliExpress link gives `is_fallback=True` with an empty price and the user's residual text as the title. `item_preview_non_product_link` (`INFO`) or `item_preview_redirect_rejected` (`WARNING`) is logged.
- **Cause**: `not_a_product_link`: the link is on one of the five in-scope hosts but has no `/item/<id>.html` or `/i/<id>.html` path with an id of 8 to 20 digits (home page, search, a short or very long id); no request was made. `redirected_off_product`: the request was redirected to a page whose product id differs from the source (home, login, `m.aliexpress.com`, the punish page, another product).
- **Resolution**: Expected degradation. Ask the user for a full product link (`https://www.aliexpress.com/item/<id>.html`), or enter title and price manually. Short links (`a.aliexpress.com/...`) and `m.` links are out of scope ([WISHENKA-460](https://pypost.atlassian.net/browse/WISHENKA-460)).

### 3c. Temu Link Is Not a Product Page or Redirects Away (`fallback_reason="not_a_product_link"` / `"redirected_off_product"`)

- **Symptom**: A Temu link gives `is_fallback=True` with an empty price and the user's residual text as the title. `item_preview_non_product_link` (`INFO`) or `item_preview_redirect_rejected` (`WARNING`) is logged.
- **Cause**: `not_a_product_link`: the link is on `temu.com` / `www.temu.com` but is not `/[<locale>/]<slug>-g-<id>.html` or `[/<locale>]/goods.html?goods_id=<id>` with an id of 8 to 20 ASCII digits (home page, search, short id, a locale outside `xx` / `xx-yy[y]`, a slug with unsafe characters, `..`, a malformed `%XX` or more than 200 characters); no request was made. `redirected_off_product`: the request was redirected to a page whose product id differs from the source, or to a host other than the two in scope (for example `m.temu.com`).
- **Resolution**: Expected degradation. Ask the user for a full product link (`https://www.temu.com/<slug>-g-<id>.html`), or enter title and price manually. Links on other Temu hosts (`m.`, share and app-link hosts) are out of scope and keep the generic behavior (no Temu rule; the store name is what `derive_store_name` gives, the host after one leading `www.` is stripped, for example `m.temu.com`, and never `Temu`). Locale shapes outside the regex: [WISHENKA-464](https://pypost.atlassian.net/browse/WISHENKA-464).

### 3d. Miravia Link Is Not a Product Page or Redirects Away (`fallback_reason="not_a_product_link"` / `"redirected_off_product"`)

- **Symptom**: A Miravia link gives `is_fallback=True` with `price=None`, `currency=None`, and the user's residual text as the title. `item_preview_non_product_link` (`INFO`) or `item_preview_redirect_rejected` (`WARNING`) is logged.
- **Cause**: `not_a_product_link`: the link is on `miravia.es` / `www.miravia.es` (without ports or credentials) but does not match 1 to 3 safe path segments ending in `-i<id>[-s<sku>].html` (6–20 ASCII digit product id, optional 1–20 digit SKU id), or has disallowed query characters or query length `> 2048`; no request was made. `redirected_off_product`: the request redirected to a page whose `(product_id, sku_id, kept_query, fragment)` identity differs from the source, or to a host outside `{miravia.es, www.miravia.es}`.
- **Resolution**: Expected degradation. Ask the user for a direct Miravia product link (`https://www.miravia.es/p/<slug>-i<id>.html`) or enter title, price, and currency manually.

### 4. Anti-Bot Challenge Fallbacks (Cloudflare / Qrator / WAF / Turnstile / SmartCaptcha / Avito Firewall / 200 OK & 403 / 503)
- **Symptom**: `ItemPreviewDTO` returns with `is_fallback=True` and `fallback_reason="anti_bot_challenge"`.
- **Cause**: The remote store (e.g. Ozon, Wildberries, Yandex Market, Avito, Megamarket) uses anti-scraping mitigation returning HTTP 403, 429, 503, or `200 OK` HTML/JavaScript challenge pages (`_cf_chl_opt`, `turnstile`, `qrator`, `ddos-guard`, `smartcaptcha`, `showcaptcha`, `firewall-container`, `доступ ограничен`, `почти готово`, `проверка браузера`).
- **Resolution**: This is the expected design behavior. The frontend receives the fallback preview populated with the sanitized URL, the recognized store name, and the user's residual text (never leaking challenge page titles like `"Почти готово..."` or `"Доступ ограничен: проблема с IP"`), prompting the user to confirm or edit title and price manually. Dedicated official store APIs or headless rendering sidecars can be attached via [WISHENKA-55](https://pypost.atlassian.net/browse/WISHENKA-55).
- **Amazon.es**: Amazon answers automated requests with a robot-check page, either `503` or `200 OK` containing `/errors/validateCaptcha`. Both degrade to the fallback preview with the canonical `https://www.amazon.es/dp/<ASIN>` link and store name `Amazon`. A normal page whose body contains a broad signature (`waf`, `turnstile`, `access denied`) is also treated as a challenge; see *Known limitations of Amazon.es support*.

- **AliExpress** (`WISHENKA-411`): `x5secdata`, `_____tmd_____` and `baxia-dialog` in a `200 OK` body, or a `403`/`429`/`503` status, degrade to the fallback preview with the canonical `https://www.aliexpress.com/item/<id>.html` link and store name `AliExpress`. The three tokens are unverified (see *Known limitations of AliExpress support*).

- **Temu** (`WISHENKA-412`): `403`/`429`/`503` and the generic signatures degrade to the fallback preview with the canonical Temu link and store name `Temu`. No Temu-specific token exists, so a `200 OK` protection page without a known token (and without a redirect off the product) is processed as a normal page: the card gets a junk title and an empty price with `is_fallback=False`. Resolution: edit title and price manually; adding verified signatures requires a real captured response ([WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)).

- **Miravia** (`WISHENKA-413`): `403`/`429`/`503` and the generic signatures degrade to the fallback preview with the cleaned Miravia link, store name `Miravia`, `price=None`, and `currency=None`. No Miravia-specific token exists, so a `200 OK` protection page without a known token (and without a redirect off the product) is processed as a normal page (junk title, empty price/currency).

### Cassette Miss During Offline Replay (`CassetteMissError`)
- **Symptom**: Running marketplace cassette tests (`pytest tests/test_marketplace_cassettes.py` or `python -m wishenka.items.cassettes --verify`) raises `CassetteMissError: No recorded interaction for GET <uri> in cassette <path>` and logs `event="cassette_miss"`.
- **Cause**: The request URL (after `sanitize_uri` / `clean_url` normalization) or HTTP method does not match any `request.uri` recorded in the loaded YAML cassette, or URL normalization rules in `clean_url` changed. In `CassetteMode.REPLAY`, `CassetteTransport` is fail-closed and `ItemPreviewService.fetch_preview` / `UrlMetadataService.fetch_and_extract` explicitly re-raise `CassetteError` rather than converting it to `fallback_reason="http_error"`.
- **Resolution**: Inspect the `uri` and `cassette_path` attributes on `CassetteMissError` (or the `cassette_miss` warning log). Verify that new query parameters were either added to `TRACKING_QUERY_KEYS` / `SENSITIVE_QUERY_KEYS` if they are tracking/secret tokens, or refresh the cassette intentionally in an environment with network access using `python -m wishenka.items.cassettes --mode refresh --url "<url>" --output <cassette.yaml>` and inspect `git diff` to confirm no cookies or sensitive headers were persisted.

### 5. Tracking Parameters and Affiliate Link Cleaning
- **Symptom**: User pastes a link containing heavy tracking tokens (`utm_source`, `from=share_android`, `clid`), and the resulting item preview URL has those removed.
- **Cause**: [`clean_url`](file:///home/src/wishenka/items/marketplaces.py#L33-L77) automatically strips marketing parameters to prevent session bloat and tracker leakage.
- **Resolution**: Intended behavior. If a specific e-commerce platform requires an atypical query parameter to display the product properly, update the external rules file (`WISHENKA_MARKETPLACE_RULES_PATH`) or register an updated [`MarketplaceRule`](file:///home/src/wishenka/items/marketplaces.py#L80) in [`MarketplaceRegistry`](file:///home/src/wishenka/items/marketplaces.py#L205).

### 5a. External Marketplace Rules Load or Hot-Reload Failure
- **Symptom**: Updated marketplace domains or tracking parameters from `WISHENKA_MARKETPLACE_RULES_PATH` do not take effect, and `marketplace_rules_load_failed`, `marketplace_rules_reload_failed`, or `marketplace_rules_watcher_error` appears in logs.
- **Cause**: The configured file is missing, unreadable, empty, contains YAML/JSON syntax errors, or fails `MarketplaceRulesFileConfig` validation (for example, `extra="forbid"` unknown keys, blank tokens, or `version != 1`). On hot-reload failure, `MarketplaceRulesManager` preserves the last valid `MarketplaceRulesSnapshot` and records `_last_failed_stat` to avoid repeated error log spam until the file changes again.
- **Resolution**: Inspect `rules_path` and `error_type` in the error log, fix the YAML/JSON file against `MarketplaceRulesFileConfig`, and save it (updating its `stat` signature) so the next `watch_marketplace_rules` poll or `MarketplaceRegistry.reload()` applies the corrected rules.

### 5b. Known limitations of Amazon.es support (`WISHENKA-410`)
- **Selectors are unverified against live markup**: the fallback selectors and both Amazon.es cassettes are synthetic. The shared fetcher sends an iPhone User-Agent and `Accept-Language: ru-RU`, so Amazon.es may serve the mobile layout or another locale that the desktop selectors do not match; the fields then stay empty (safe degradation to manual entry). Tracked in [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445).
- **Broad `waf` signature**: `CHALLENGE_SIGNATURES` is matched as a plain substring of the whole body, so a real product page that contains `waf` (for example "waffle") can be classified as a challenge and degrade to the fallback preview. Pre-existing; tracked in [WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444).
- **Non-canonical forms**: only `/dp/<ASIN>` and `/gp/product/<ASIN>` paths are canonicalized. Forms such as `/gp/offer-listing/...`, `/gp/aw/d/...` and short links (`amzn.eu`, `amzn.to`) get the generic cleanup only, and the ASIN case is not normalized. Tracked in [WISHENKA-446](https://pypost.atlassian.net/browse/WISHENKA-446).
- **Price in INFO log**: `metadata_extraction_completed` logs the resolved price at `INFO` for all stores (pre-existing). Tracked in [WISHENKA-448](https://pypost.atlassian.net/browse/WISHENKA-448).
- **Other Amazon domains** (`.fr`, `.it`, `.de`, `.com`, ...) and the `m.` and `smile.` subdomains of `amazon.es` are out of scope and unchanged. Cassette tooling still normalizes URIs with the generic `clean_url` ([WISHENKA-453](https://pypost.atlassian.net/browse/WISHENKA-453)).

### 5c. Known limitations of AliExpress support (`WISHENKA-411`)
- **Canonical host `.com` for all five hosts**: `ru.aliexpress.com`, `aliexpress.ru` and `www.aliexpress.ru` links are canonicalized to `https://www.aliexpress.com/item/<id>.html`, and that string is both stored and fetched. Price, currency and title come from `.com` with whatever geolocation `.com` serves to the server, and if the `.ru` catalog differs the stored link may point to another or a missing product. The redirect check compares only the numeric id, so a `.com` to `.ru` hop with the same id is accepted. Tracked in [WISHENKA-454](https://pypost.atlassian.net/browse/WISHENKA-454).
- **Unverified anti-bot signatures**: `_____tmd_____`, `x5secdata` and `baxia-dialog` were not confirmed against real responses and are matched as substrings of the whole body. A real challenge with other markers is processed as a normal page; a legitimate page embedding one token degrades to manual entry. Tracked in [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455).
- **No markup fallback; junk title possible**: there is no AliExpress selector or embedded-JSON layer, so a page without JSON-LD/OpenGraph/Microdata gives empty fields. The raw `<title>` is still used as a title for AliExpress (it is suppressed only for Amazon.es), so a shell page can write a junk title such as `AliExpress` into the card (`is_fallback` stays `False`). Tracked in [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456).
- **Off-list redirect target is fetched**: redirects are followed and SSRF-validated per hop, but the product identity is compared only after the chain is read, so an off-list target is requested and then discarded. The HTTP error branch (`403`/`429`/`503` after a redirect) has no identity check and labels the store from the response URL. Tracked in [WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457).
- **Strict pricing only for AliExpress**: other stores keep the `$`/`¥` guess and the first-offer or `lowPrice` pick. Tracked in [WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458).
- **`currency` null and default currency in the form**: a parsed page may return `currency: null`, degraded previews keep the default currency with `price=None`, and the preview card falls back to `DEFAULT_CURRENCY`, so a price typed manually is pre-set to `RUB`. Tracked in [WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459).
- **Non-canonical forms**: only `sku_id`/`skuId` carries a variant, so a `skuAttr` link loses its variant and the default offer is fetched. Short links (`a.aliexpress.com`, `s.click.aliexpress.com`), `m.`/`a.`/`es.`/`fr.` hosts, `www.ru.aliexpress.com` and ids shorter than 8 or longer than 20 digits get the generic behavior or manual entry; a port in a product link is silently dropped. Tracked in [WISHENKA-460](https://pypost.atlassian.net/browse/WISHENKA-460).
- **Synthetic fixtures and request headers**: both AliExpress cassettes are hand-written and no real AliExpress response was ever verified; the shared fetcher sends an iPhone User-Agent and `Accept-Language: ru-RU`, which may change the layout, language and currency served. Tracked in [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445).
- **Test gaps**: no test covers the preview-cache path with AliExpress, a redirect followed by `403`/`429`/`503`, the junk-title shell page, a legitimate page containing a new signature token, or id-length and port edges. Tracked in [WISHENKA-461](https://pypost.atlassian.net/browse/WISHENKA-461).
- **Shared with Amazon.es**: the broad `waf`/`turnstile`/`access denied` signatures ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444)), the price logged at `INFO` by `metadata_extraction_completed` ([WISHENKA-448](https://pypost.atlassian.net/browse/WISHENKA-448)), the lazy parser to marketplaces imports including `_lookup_rule` ([WISHENKA-450](https://pypost.atlassian.net/browse/WISHENKA-450)), repeated `get_rule` calls per request ([WISHENKA-451](https://pypost.atlassian.net/browse/WISHENKA-451)), hard-coded hosts, regexes and signatures ([WISHENKA-452](https://pypost.atlassian.net/browse/WISHENKA-452)), and cassette tooling using the generic `clean_url` ([WISHENKA-453](https://pypost.atlassian.net/browse/WISHENKA-453)).
- **Tests**: `tests/test_aliexpress_support.py` (offline, module-level `pytest.mark.timeout(15)`) covers hosts, canonical forms, strict pricing, store name, service wiring, redirects, anti-bot (inline `200 OK` and `503` cases), the cassettes, compatibility guards for other stores and the log events.

### 5d. Known limitations of Temu support (`WISHENKA-412`)
- **Unverified link assumptions; manual live check before release**: no real Temu link or response was captured (the site is bot-protected). Three assumptions are not verified: that `sku_id` is the variant key (the rule keeps only numeric `sku_id` / `skuId`), that the locale segment looks like `xx` or `xx-yy[y]` (and is safe to drop from the slug form), and that `goods.html?goods_id=<id>` resolves to the product. Before release, check manually (real browser or a captured response, outside CI) that a cleaned slug link opens the product, that `sku_id` selects the variant and that the `goods.html` link resolves. Tracked in [WISHENKA-463](https://pypost.atlassian.net/browse/WISHENKA-463).
- **Locale shapes outside the regex degrade to manual entry**: a locale such as `zh-hans`, nested segments or an FQDN host (`temu.com.`) is not a product link. Tracked in [WISHENKA-464](https://pypost.atlassian.net/browse/WISHENKA-464).
- **Different slugs for one id do not collapse**: the user's slug is kept, so two links to the same product with different slugs give two canonical strings (they have the same `product_identity`). The kept slug was chosen over rewriting to an empty-slug `/-g-<id>.html`, which is unverified and could become a dead link.
- **No Temu anti-bot signatures; junk title; no markup fallback**: see the Temu bullet in section 6 (anti-bot). A `200 OK` protection page without a known token gives a junk raw `<title>` and an empty price, and there is no Temu selector or embedded-JSON layer (the raw `<title>` is suppressed only for Amazon.es). Tracked in [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456); the signature exposure is shared with [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455) (tokens added for AliExpress only) and [WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444).
- **Off-list redirect target is fetched**: the identity check runs after the redirect chain is read, and the HTTP error branch (`403`/`429`/`503` after a redirect) has no identity check. Tracked in [WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457).
- **Strict pricing only for AliExpress and Temu**: other stores keep the `$`/`¥` guess. Tracked in [WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458).
- **`currency` null and default currency in the form**: same behavior as AliExpress (see 5c). Tracked in [WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459).
- **Input-validation defects in the committed AliExpress and Amazon.es canonicalizers**: they use `\d` and `$`, so non-ASCII digits and a trailing `%0A` can pass, and the Amazon.es `th` / `psc` values are not validated. `TemuRule` is not affected (it uses `[0-9]`, `fullmatch` and `\Z`). Tracked in [WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462).
- **Shared helper duplication**: resolved in [WISHENKA-465](https://pypost.atlassian.net/browse/WISHENKA-465) via `BaseMarketplaceRule` declarative flags (`exact_domain_match`, `allowed_hosts`), shared protected helpers (`_parse_allowed_url`, `_filter_variant_params`, `_log_url_cleaned`), and single-pass `_identify` -> `clean_url` across `AmazonEsRule`, `AliExpressRule`, `TemuRule`, and `MiraviaRule` (remaining `_temu_slug_is_safe` rename tracked in [WISHENKA-471](https://pypost.atlassian.net/browse/WISHENKA-471)).
- **Test gaps**: the same set as for AliExpress (junk-title shell page, redirect followed by `403`/`429`/`503`, locale shapes, no real response). Tracked in [WISHENKA-461](https://pypost.atlassian.net/browse/WISHENKA-461).
- **Shared with the other built-in rules**: the broad `waf`/`turnstile`/`access denied` signatures ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444)), the price logged at `INFO` by `metadata_extraction_completed` ([WISHENKA-448](https://pypost.atlassian.net/browse/WISHENKA-448)), the lazy parser to marketplaces imports including `_lookup_rule` ([WISHENKA-450](https://pypost.atlassian.net/browse/WISHENKA-450)), repeated `get_rule` calls per request ([WISHENKA-451](https://pypost.atlassian.net/browse/WISHENKA-451)), hard-coded hosts, regexes and signatures ([WISHENKA-452](https://pypost.atlassian.net/browse/WISHENKA-452)), and cassette tooling using the generic `clean_url` ([WISHENKA-453](https://pypost.atlassian.net/browse/WISHENKA-453)); the last one matters for Temu cassettes, because a real cassette recorded from a dirty link would not match the canonical URI the service requests.
- **Synthetic fixtures and request headers**: both Temu cassettes are hand-written; the shared fetcher sends an iPhone User-Agent and `Accept-Language: ru-RU`, which may change the layout, language and currency served. See [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445).
- **Tests**: `tests/test_temu_support.py` (offline) covers hosts, accepted inputs, canonical forms, the safe-slug rule, ASCII-digit hardening, strict pricing, store name, service wiring, redirects, anti-bot (inline cases), the cache path, the cassettes, compatibility guards for other stores and the log events.

### 5e. Known limitations of Miravia support (`WISHENKA-413`)
- **Unverified live Miravia URL structure, `-s<sku>` variant semantics, and HTML/JSON-LD markup**: only one indexed product URL was observed and both Miravia cassettes (`miravia_product.yaml`, `miravia_antibot.yaml`) are synthetic hand-written fixtures. If Miravia uses other product URL shapes, encodes variants in query parameters without matching `Offer.url`, or serves JS-rendered/non-JSON-LD pricing, `MiraviaRule` degrades safely to manual entry (`not_a_product_link` or `price=None, currency=None`). Tracked in [WISHENKA-466](https://pypost.atlassian.net/browse/WISHENKA-466).
- **Potential tracking parameters remain in cleaned URLs**: `MiraviaRule` uses a minimal denylist (`utm_*`, `gclid`, `fbclid`) and includes all retained query segments in `product_identity`, so unconfirmed keys (`spm`, `scm`, `pvid`, `clicktrackinfo`, etc.) remain in saved links and query-parameter reordering on redirect triggers `redirected_off_product`. Tracked in [WISHENKA-467](https://pypost.atlassian.net/browse/WISHENKA-467).
- **Conservative bound-offer price rejection**: `_bound_offer_price` drops price and currency whenever the cleaned URL has any query string or fragment, on `AggregateOffer` or OG/Microdata-only pages, when `Offer.url != base_url`, or on 3-decimal-digit strings (`"1.234"`, `"12,345 €"`). Tracked in [WISHENKA-468](https://pypost.atlassian.net/browse/WISHENKA-468).
- **No Miravia anti-bot signatures; junk title possible**: no Miravia-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)).
- **Non-canonicalized host/scheme/locale/slug variants and generic fallback**: `miravia.es` vs `www.miravia.es`, `http` vs `https`, locale prefixes, and differing slugs for the same `-i<id>` are preserved verbatim; URLs with ports, credentials, `> 3` path segments, or non-allowlisted query characters fall back to generic handling or `not_a_product_link`. Tracked in [WISHENKA-470](https://pypost.atlassian.net/browse/WISHENKA-470).
- **Cross-rule helper dependency**: `MiraviaRule._identify` reuses `TemuRule`'s private `_temu_slug_is_safe` helper (shared helper extraction completed in [WISHENKA-465](https://pypost.atlassian.net/browse/WISHENKA-465); renaming `_temu_slug_is_safe` to a store-agnostic helper is tracked in [WISHENKA-471](https://pypost.atlassian.net/browse/WISHENKA-471)).
- **Coupling of `strict_number_format` / `strict_offer_currencies` to `require_bound_offer`**: in `HtmlMetadataExtractor.extract`, `_bound_offer_price` / `_bound_price_value` only run when `require_bound_offer=True`; enabling `strict_number_format` or `strict_offer_currencies` alone does not enforce them yet. Tracked in [WISHENKA-469](https://pypost.atlassian.net/browse/WISHENKA-469).
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), non-Miravia degraded DTO `RUB` defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and AliExpress/Amazon.es input validation ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_miravia_support.py` (`pytest.mark.timeout(15)`) and `tests/test_miravia_currency_repro.py` (`pytest.mark.timeout(30)`) cover Miravia URL recognition, denylist cleaning, bound-offer strict pricing, nullable currency propagation, API/web/bot empty-currency handling, and compatibility guards.

### 5f. Known limitations of El Corte Inglés support (`WISHENKA-414`)
- **Unverified live El Corte Inglés URLs, variant query keys, short-link domains, and HTML/JSON-LD markup**: because `elcorteingles.es` uses Cloudflare/Akamai anti-bot protection, both El Corte Inglés cassettes (`elcorteingles_product.yaml`, `elcorteingles_antibot.yaml`) are synthetic hand-written fixtures, and the retail (`A<digits>`), marketplace (`MP_<id>`), and supermarket (`/supermercado/.../<digits>`) regexes plus `_ELCORTEINGLES_VARIANT_KEYS` (`seller`, `color`, `talla`, `size`, `sku`, `sku_id`, `variant`, `offer`) are not verified against live responses. Unrecognized product paths or separate short-link/share domains degrade safely to `not_a_product_link` or `redirected_off_product`, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Tracked in [WISHENKA-472](https://pypost.atlassian.net/browse/WISHENKA-472).
- **Variant query parameter order sensitivity and strict value alphabet**: `ElCorteInglesRule.product_identity` preserves input parameter order in `f"{pid}?{urlencode(kept)}"`, so server-side parameter reordering on redirect triggers `redirected_off_product`, and `_ELCORTEINGLES_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) drops values containing spaces, `+`, `%`-encoding, or more than 64 characters. Tracked in [WISHENKA-473](https://pypost.atlassian.net/browse/WISHENKA-473).
- **No El Corte Inglés anti-bot signatures; junk title possible**: no El Corte Inglés-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), input-validation alignment ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)), and inline path-safety validation vs. a shared `BaseMarketplaceRule` helper ([WISHENKA-465](https://pypost.atlassian.net/browse/WISHENKA-465)).
- **Tests**: `tests/test_elcorteingles_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, retail/marketplace/supermarket paths, variant allowlist & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="El Corte Inglés"`, service wiring, redirects, anti-bot degradation, cassettes, and compatibility guards.

### 5g. Known limitations of PcComponentes support (`WISHENKA-415`)
- **Unverified live PcComponentes URLs, product slugs, `/configurador/<id>` links, variant query keys, short-link domains, and HTML/JSON-LD markup**: because `pccomponentes.com` uses Cloudflare anti-bot protection, both PcComponentes cassettes (`pccomponentes_product.yaml`, `pccomponentes_antibot.yaml`) are synthetic hand-written fixtures, and the product-slug heuristic (`_PCCOMPONENTES_SLUG_RE`: `>= 2` hyphens, alphanumeric segments, no dots, excluding `_PCCOMPONENTES_NON_PRODUCT_SLUGS`), configurator regex (`_PCCOMPONENTES_CONFIG_ID_RE`), and `_PCCOMPONENTES_VARIANT_KEYS` (`offer`, `offer_id`, `seller`, `seller_id`, `variant`, `sku`, `sku_id`, `color`, `size`, `talla`, `config`, `id`) are not verified against live responses. Unrecognized product paths or separate short-link/share domains degrade safely to `not_a_product_link` or `redirected_off_product`, multi-word category slugs not in `_PCCOMPONENTES_NON_PRODUCT_SLUGS` degrade at fetch/parse time, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Tracked in [WISHENKA-474](https://pypost.atlassian.net/browse/WISHENKA-474).
- **Variant query parameter order sensitivity and strict value alphabet**: `PcComponentesRule.product_identity` preserves input parameter order in `f"{pid}?{urlencode(kept)}"`, so server-side parameter reordering on redirect triggers `redirected_off_product`, and `_PCCOMPONENTES_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) drops values containing spaces, `+`, `%`-encoding, or more than 64 characters. Tracked in [WISHENKA-475](https://pypost.atlassian.net/browse/WISHENKA-475).
- **No PcComponentes anti-bot signatures; junk title possible**: no PcComponentes-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_pccomponentes_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, product slugs & `_PCCOMPONENTES_NON_PRODUCT_SLUGS`, `/configurador/<id>` links, variant allowlist & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="PcComponentes"`, service wiring, redirects, anti-bot degradation, cassettes, and compatibility guards.

### 5h. Known limitations of MediaMarkt support (`WISHENKA-416`)
- **Unverified live MediaMarkt URLs, product paths, Mirakl offer/variant query keys, short-link domains, and HTML/JSON-LD markup**: because `mediamarkt.es` uses Cloudflare/Akamai anti-bot protection, both MediaMarkt cassettes (`mediamarkt_product.yaml`, `mediamarkt_antibot.yaml`) are synthetic hand-written fixtures, and the product path regex (`_MEDIAMARKT_PRODUCT_RE` on `/es/product/<slug>-<id>.html` and `/product/<slug>-<id>.html`, trailing slash rejected), `_MEDIAMARKT_VARIANT_KEYS` (`offerId`, `offer_id`, `offer`, `sellerId`, `seller_id`, `seller`, `sku`, `sku_id`, `model`, `variant`, `color`, `size`, `capacity`, `id`), and `_MEDIAMARKT_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) are not verified against live responses. Unrecognized product paths or separate short-link/share domains degrade safely to `not_a_product_link` or `redirected_off_product`, unlisted Mirakl offer/variant keys or values outside `[A-Za-z0-9_.-]{1,64}` (e.g., spaces or `%`-encoded characters) are stripped, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_MEDIAMARKT_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-476](https://pypost.atlassian.net/browse/WISHENKA-476).
- **No MediaMarkt anti-bot signatures; junk title possible**: no MediaMarkt-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_mediamarkt_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `/es/product/...` and `/product/...` paths, trailing-slash rejection, Mirakl offer/variant allowlist & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="MediaMarkt"`, service wiring, redirects, anti-bot degradation, cassettes, and compatibility guards.

### 5i. Known limitations of Decathlon support (`WISHENKA-417`, `WISHENKA-483`)
- **Unverified live Decathlon URLs, product paths, variant/model/offer query keys, short-link domains, and HTML/JSON-LD markup**: because `decathlon.es` uses enterprise WAF/anti-bot protection, both Decathlon cassettes (`decathlon_product.yaml`, `decathlon_antibot.yaml`) are synthetic hand-written fixtures, and the product path rules (`/es/p/<slug>/_/R-p-<id>`, `/p/<slug>/_/R-p-<id>`, `/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>`, and `/p/<slug>/<id>` via `_DECATHLON_SLUG_RE`, `_DECATHLON_PRODUCT_RE`, `_DECATHLON_NEW_ID_RE`, and `_DECATHLON_NEW_VARIANT_RE`, trailing slash rejected, with `dec:<id>` / `dec:<id>:c<variant>` identity normalization), `_DECATHLON_VARIANT_KEYS` (`mc`, `c`, `talla`, `size`, `color`, `variant`, `sku`, `sku_id`, `offer`, `offer_id`, `seller`, `seller_id`, `id`), and `_DECATHLON_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) are not verified against live responses. Unrecognized product paths or separate short-link/share domains degrade safely to `not_a_product_link` or `redirected_off_product`, unlisted variant/model/offer keys or values outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters) are stripped, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_DECATHLON_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-477](https://pypost.atlassian.net/browse/WISHENKA-477).
- **No Decathlon anti-bot signatures; junk title possible**: no Decathlon-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_decathlon_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, legacy (`/es/p/<slug>/_/R-p-<id>`, `/p/<slug>/_/R-p-<id>`) and new (`/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>`, `/p/<slug>/<id>`) paths, `dec:<id>:c<variant>` identity normalization and redirect anti-substitution, trailing-slash rejection, variant/model/offer allowlist & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="Decathlon"`, service wiring, redirects, anti-bot degradation, cassettes, and compatibility guards.

### 5j. Known limitations of IKEA support (`WISHENKA-418`)
- **Unverified live IKEA URLs, `ingka.page.link` redirects, product paths, variant/article/offer query keys, and HTML/JSON-LD markup**: because `ikea.com/es/es` uses enterprise WAF/anti-bot protection, both IKEA cassettes (`ikea_product.yaml`, `ikea_antibot.yaml`) are synthetic hand-written fixtures, and the product path rules (`/es/es/p/<slug>-<article_id>/` via `_IKEA_PRODUCT_RE` `(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[sS]?\d{8})`), `_IKEA_VARIANT_KEYS` (`variant`, `color`, `colour`, `size`, `talla`, `sku`, `sku_id`, `article`, `offer`, `offer_id`, `id`), `_IKEA_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`), and `ingka.page.link` HTTP redirect behavior are not verified against live responses. Unrecognized product paths, other locales (`/fr/fr/p/...`, `/es/en/p/...`), or short-link/share pages returning intermediate JS/HTML instead of HTTP 30x redirects degrade safely to `not_a_product_link` or `redirected_off_product`, unlisted variant/article/offer keys or values outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters) are stripped, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_IKEA_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-478](https://pypost.atlassian.net/browse/WISHENKA-478).
- **No IKEA anti-bot signatures; junk title possible**: no IKEA-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_ikea_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `/es/es/p/<slug>-<article_id>/` paths (8-digit and `s`-prefixed 8-digit IDs, with and without trailing slash), variant/article/offer allowlist & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="IKEA"`, service wiring, `ingka.page.link` redirects, SSRF blocking, anti-bot degradation, cassettes, and compatibility guards.

### 5k. Known limitations of Zara support (`WISHENKA-419`)
- **Unverified live Zara URLs, `go.zara` / `zara.com/share/` redirects, product paths, `v1`/`v2`/variant query keys, and HTML/JSON-LD markup**: because `zara.com/es` uses enterprise WAF/anti-bot protection, both Zara cassettes (`zara_product.yaml`, `zara_antibot.yaml`) are synthetic hand-written fixtures, and the product path rules (`/es/<lang>/<slug>-p<id>.html` via `_ZARA_ES_LANGS` `{"es", "en", "ca", "gl", "eu"}` and `_ZARA_PRODUCT_RE` `(?:[A-Za-z0-9_.~%-]+-)?p(?P<id>[0-9]{6,12})\.html`, trailing slash rejected), `_ZARA_VARIANT_KEYS` (`v1`, `variant`, `color`, `colour`, `size`, `talla`, `sku`, `sku_id`, with `v2` stripped), `_ZARA_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`), and `go.zara` / `zara.com/share/` redirect behavior are not verified against live responses. Unrecognized product paths, other locales (`/fr/fr/...`, `/us/en/...`), same-domain `/share/...` links without `/es/<lang>/...-p<id>.html`, or short-link pages returning intermediate JS/HTML instead of HTTP 30x redirects degrade safely to `not_a_product_link` or `redirected_off_product`, unlisted query keys (including `v2`) or values outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters) are stripped, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_ZARA_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-479](https://pypost.atlassian.net/browse/WISHENKA-479).
- **No Zara anti-bot signatures; junk title possible**: no Zara-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_zara_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `/es/<lang>/<slug>-p<id>.html` paths (`_ZARA_ES_LANGS`, trailing-slash rejection), `v1`/variant allowlist & `v2`/tracking stripping & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="Zara"`, service wiring, `go.zara` redirects, SSRF blocking, anti-bot degradation, cassettes, and compatibility guards.

### 5l. Known limitations of Zalando support (`WISHENKA-420`)
- **Unverified live Zalando URLs, `zln.do` redirects, product paths, variant/size/offer query keys, and HTML/JSON-LD markup**: because `zalando.es` may apply WAF/anti-bot protection, both Zalando cassettes (`zalando_product.yaml`, `zalando_antibot.yaml`) are synthetic hand-written fixtures, and the product path rules (`/<slug>-<sku>.html` or `/<sku>.html` via `_ZALANDO_PRODUCT_RE` `(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{6,12}-(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{2,4})\.html`, single segment, trailing slash rejected), `_ZALANDO_VARIANT_KEYS` (`size`, `talla`, `color`, `colour`, `variant`, `sku`, `offer`, `offer_id`), `_ZALANDO_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`), and `zln.do` HTTP redirect behavior are not verified against live responses. Unrecognized product paths, multi-segment paths, or `zln.do` short-link pages returning intermediate JS/HTML instead of HTTP 30x redirects degrade safely to `not_a_product_link` or `redirected_off_product`, unlisted query keys or values outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters) are stripped, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_ZALANDO_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-480](https://pypost.atlassian.net/browse/WISHENKA-480).
- **No Zalando anti-bot signatures; junk title possible**: no Zalando-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_zalando_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `/<slug>-<sku>.html` and `/<sku>.html` paths (trailing-slash and multi-segment rejection), variant/offer allowlist & tracking stripping & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="Zalando"`, service wiring, `zln.do` redirects, SSRF blocking, anti-bot degradation, cassettes, and compatibility guards.

### 5m. Known limitations of LEGO support (`WISHENKA-423`)
- **Unverified live LEGO URLs, `lego.build` redirects, product paths, variant/offer query keys, and HTML/JSON-LD markup**: because `lego.com/es-es` may apply WAF/anti-bot protection, both LEGO cassettes (`lego_product.yaml`, `lego_antibot.yaml`) are synthetic hand-written fixtures, and the product path rules (`/es-es/product/<slug>-<set_number>` and `/es-es/product/<set_number>` with trailing-slash normalization via `_LEGO_PRODUCT_RE` `(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{4,8})`), `_LEGO_VARIANT_KEYS` (`variant`, `sku`, `id`, `offer`, `offer_id`, `color`, `colour`), `_LEGO_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`), and `lego.build` HTTP redirect behavior are not verified against live responses. Unrecognized product paths, other locales (`/en-us/product/...`, `/fr-fr/product/...`), or `lego.build` short-link pages returning intermediate JS/HTML instead of HTTP 30x redirects degrade safely to `not_a_product_link` or `redirected_off_product`, unlisted query keys or values outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters) are stripped, and pages lacking structured data or using JS-rendered pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_LEGO_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-481](https://pypost.atlassian.net/browse/WISHENKA-481).
- **No LEGO anti-bot signatures; junk title possible**: no LEGO-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_lego_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `/es-es/product/<slug>-<set_number>` and `/es-es/product/<set_number>` paths (trailing-slash normalization and non-`/es-es/` rejection), variant/offer allowlist & tracking stripping & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="LEGO"`, service wiring, `lego.build` redirects, SSRF blocking, anti-bot degradation, cassettes, and compatibility guards.

### 5n. Known limitations of Apple support (`WISHENKA-424`)
- **Unverified live Apple URLs, `apple.co` redirects, product/configurator paths, variant query keys, and HTML/JSON-LD markup**: because `apple.com/es` may apply WAF/anti-bot protection, both Apple cassettes (`apple_product.yaml`, `apple_antibot.yaml`) are synthetic hand-written fixtures, and the product/configurator path rules (`/es/shop/product/<part>[/<rev>][/<slug>]` via `_APPLE_PART_RE`, `_APPLE_PART_REV_RE`, `_APPLE_SLUG_RE`, and `/es/shop/buy-<family>/<model>[/<config>]` via `_APPLE_BUY_FAMILY_RE`), `_APPLE_VARIANT_KEYS` (`product`, `step`, `option`, `part`, `sku`, `variant`, `model`, `color`, `colour`, `finish`, `storage`, `capacity`, `memory`, `size`, `connectivity`, `case`, `band`), `_APPLE_VARIANT_VAL_RE` (`[A-Za-z0-9_.,/+ -]{1,96}`), and `apple.co` HTTP redirect behavior are not verified against live responses. Unrecognized product/configurator paths, other locales (`/us/shop/...`, `/shop/product/...`), subdomains (`store.apple.com`, `apps.apple.com`, `support.apple.com`, `developer.apple.com`), or `apple.co` short-link pages returning intermediate JS/HTML or GeoIP-redirecting to a non-`/es/` storefront instead of HTTP 30x redirects to `/es/shop/...` degrade safely to `not_a_product_link` or `redirected_off_product`; unlisted query keys or values outside `[A-Za-z0-9_.,/+ -]{1,96}` are stripped; and pages lacking structured data or using JS-rendered configurator pricing degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_APPLE_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-482](https://pypost.atlassian.net/browse/WISHENKA-482).
- **No Apple anti-bot signatures; junk title possible**: no Apple-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_apple_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `/es/shop/product/<part>[/<rev>][/<slug>]` and `/es/shop/buy-<family>/<model>[/<config>]` paths (trailing-slash normalization and non-`/es/shop/` rejection), variant/configurator allowlist & tracking stripping & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="Apple"`, service wiring, `apple.co` redirects, SSRF blocking, anti-bot degradation, cassettes, and compatibility guards.

### 5o. Known limitations of Carrefour support (`WISHENKA-425`)
- **Unverified live `carrefour.es` 1P/3P URLs, short-link redirects, product paths, offer/variant query keys, and HTML/JSON-LD markup**: because `carrefour.es` may apply WAF/anti-bot protection, all three Carrefour cassettes (`carrefour_product_1p.yaml`, `carrefour_product_3p.yaml`, `carrefour_antibot.yaml`) are synthetic hand-written fixtures, and the product path rules (`.../<id>/p` with `_CARREFOUR_SLUG_RE`, `_CARREFOUR_R_ID_RE`, `_CARREFOUR_VC4A_ID_RE`, `_CARREFOUR_NUM_ID_RE`, and `_CARREFOUR_NON_PRODUCT_PREFIXES`), `_CARREFOUR_VARIANT_KEYS` (`offer`, `offer_id`, `seller`, `seller_id`, `variant`, `sku`, `sku_id`, `color`, `colour`, `size`, `talla`, `capacity`), `_CARREFOUR_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`), and external short-link HTTP redirect behavior are not verified against live responses. Unrecognized product paths, subdomains (`viajes.carrefour.es`, `pass.carrefour.es`, `serviciosfinancieros.carrefour.es`), other country domains (`carrefour.fr`, `carrefour.it`, etc.), or short-link pages returning intermediate JS/HTML instead of HTTP 30x redirects degrade safely to `not_a_product_link` or `redirected_off_product`; unlisted query keys or values outside `[A-Za-z0-9_.-]{1,64}` are stripped; and pages lacking structured data, using JS-rendered pricing, or embedding multiple differing 1P/3P `Offer`s without single-offer disambiguation degrade to manual entry (`price=None`). Note that `BaseMarketplaceRule._filter_variant_params` canonicalizes retained query parameters in `_CARREFOUR_VARIANT_KEYS` declaration order so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. Tracked in [WISHENKA-491](https://pypost.atlassian.net/browse/WISHENKA-491).
- **No Carrefour-specific anti-bot signatures; junk title possible**: no Carrefour-specific tokens were added to `CHALLENGE_SIGNATURES` ([WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444), [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445), [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455), [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456)). HTTP `403`/`429`/`503` and existing generic signatures trigger `anti_bot_challenge`, but an HTTP `200 OK` protection page without known generic tokens is parsed as a normal page.
- **Shared marketplace debt**: off-list redirect target body download ([WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457)), opt-in strict pricing ([WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458)), degraded DTO `DEFAULT_CURRENCY` (`RUB`) defaults ([WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459)), and input-validation alignment across older rules ([WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462)).
- **Tests**: `tests/test_carrefour_support.py` (`pytest.mark.timeout(15)`, offline `_offline_dns`) covers hosts, `.../<id>/p` paths (`R-...`, `VC4A...`, and numeric/alphanumeric SKU IDs, trailing-slash and `/P` normalization, non-product prefix & subdomain rejection), 1P/3P & variant allowlist & tracking stripping & canonicalization, Spanish EUR pricing & strict pricing drops, `store_name="Carrefour"` override for 3P sellers, service wiring, SSRF blocking, anti-bot degradation, cassettes, and compatibility guards.

### 6. Unresolved Product Pricing (`price` is `None`)
- **Symptom**: Product title and store name are extracted, but `price` is returned as `None`.
- **Cause**: The remote HTML document loads prices dynamically via client-side JavaScript or hides them in shadow DOM components without standard Schema.org JSON-LD, OpenGraph, or Microdata markup.
- **Amazon.es**: the price is intentionally left empty when the page shows several prices or a price range (event `amazon_price_ambiguous`).
- **AliExpress**: price and currency are intentionally both empty when the page shows several distinct prices or a price without an explicit currency (events `strict_price_dropped`, `strict_list_price_ignored`; enable `DEBUG` for `wishenka.items.parser`). A bare `$` or `¥` is not treated as a currency.
- **Temu** (`WISHENKA-412`): the same strict policy as AliExpress (price and currency both empty for several distinct prices or a price without an explicit currency; same events and `DEBUG` hint). Without any markup the price is also empty (no Temu fallback layer).
- **Miravia** (`WISHENKA-413`): bound-offer strict policy (`require_bound_offer=True`, `strict_number_format=True`, `strict_offer_currencies=True`). Price and currency are both `None` when the URL has a query or fragment, when JSON-LD lacks a single `Product` with bound `Offer`s matching `Offer.url == base_url`, or when the price/currency is ambiguous (`bound_offer_price_dropped` at `DEBUG`, `bound_offer_price_cleared` at `INFO` on redirect mismatch).
- **El Corte Inglés** (`WISHENKA-414`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **PcComponentes** (`WISHENKA-415`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **MediaMarkt** (`WISHENKA-416`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **Decathlon** (`WISHENKA-417`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **IKEA** (`WISHENKA-418`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **Zara** (`WISHENKA-419`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **Zalando** (`WISHENKA-420`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **LEGO** (`WISHENKA-423`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **Apple** (`WISHENKA-424`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **Carrefour** (`WISHENKA-425`): strict pricing (`strict_pricing=True`, `require_bound_offer=False`). Spanish EUR formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) are parsed; price and currency are both dropped when currency is missing/unrecognized or offers are ambiguous (`strict_price_dropped`, `strict_list_price_ignored`). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (tracked in `WISHENKA-459`).
- **Resolution**: The user can specify the price manually in the wish creation form. For high-volume stores without server-rendered markup, add store-specific JSON extraction to `wishenka.items.marketplaces`.

### 7. Upstream Timeout Handling
- **Symptom**: `ItemPreviewDTO` returns with `is_fallback=True` and `fallback_reason="timeout"`, and `item_preview_timeout` is logged.
- **Cause**: No TCP connection within the `2.0s` budget shared by all pinned IPs, a TLS
  handshake over `2.0s`, or a single read, write or pool wait over `4.0s`. These limit individual
  operations; there is no total deadline for a preview.
- **Resolution**: Check external internet connectivity and upstream store availability. The HTTP
  timeouts do not limit time spent parsing after the response has been downloaded.
  - `ssrf_all_pinned_connects_failed` with `budget_exhausted=true` means the connect budget ran
    out. Enable `DEBUG` to see the failed IPs in `ssrf_pinned_connect_failed`.
  - `attempted_count=4` may mean the host has more addresses that were never tried (see the
    known limits of `race_connect`); the event does not report the total.
  - When a later address wins, a hung first address leaves no log record, even at `DEBUG`.
- **Self-cancelled attempt**: `ssrf_all_pinned_connects_failed` with `error` ending in
  `cancelled itself` means the inner network backend cancelled its own attempt. It surfaces as
  `RuntimeError`, so the preview falls back with `http_error`, not `timeout`.

### Slow previews during concurrent extraction

- **Symptom**: Preview duration or unrelated request latency grows while large pages are parsed.
- **Cause**: The shared executor may be busy or queued; CPU contention under the GIL can also
  delay the event loop. Cancelled requests can leave already-running extraction work behind.
- **Resolution**: Inspect `item_preview_success` duration and parsing-error events alongside CPU
  and request load. The duration includes fetching, queueing, and parsing; it does not isolate
  queue or parse time. Investigate sustained contention using the WISHENKA-113 follow-up.

### Repeated preview requests still fetch upstream

- **Cause**: The response or a redirect may not explicitly permit public caching, or may contain
  a query string, cookies, `Vary`, restrictive directives, or expired freshness. Entries also
  expire, are evicted, and are local to each application instance. Simultaneous misses can fetch
  independently.
- **Resolution**: Inspect `preview_cache_lookup` at DEBUG level and check upstream cache headers
  without logging sensitive URLs. Verify that the application lifespan is running; direct
  standalone services do not automatically share the application cache.

### 8. Quantity Reduction Rejection (`CannotReduceQuantityBelowReservedError` / HTTP 409 Conflict)
- **Symptom**: The item `PATCH` or edit modal returns HTTP 409 and reports already received units.
  The modal preserves the form.
- **Cause**: The requested quantity is below `received_quantity`.
- **Resolution**: Set quantity to at least `max(1, received_quantity)` and retry. The store logs
  `wishlist_inventory_rolled_back` with `CannotReduceQuantityBelowReservedError`.

### Wish inventory busy (`InventoryBusyError` / HTTP 503)
- **Symptom**: `PATCH` returns `503 Service Unavailable` with detail `The wish was busy and the attempt changed nothing`. `POST .../items/{item_id}/edit` returns `503` and re-renders the edit modal with `The wish was busy, the edit was not saved, and it can be submitted again.` Neither sentence names a gifter. The wish balance is unchanged.
- **Cause**: Another writer held the SQLite reserved lock until `busy_timeout` (5000 ms) elapsed. `execute_wish` rolled the transaction back and raised `InventoryBusyError`. This is the shared write path. Redis and `asyncio.Lock` do not exclude the other process.
- **Resolution**: Submit the same change again. Confirm `wishlist_inventory_busy` at `WARNING` on `wishenka.wishlists.store`, and `item_inventory_busy` or `ui_item_edit_busy` on the route logger. A quantity or membership refusal stays HTTP 409 or 400 and logs `wishlist_inventory_rolled_back` at `WARNING`. A non-busy `SQLAlchemyError` logs `wishlist_inventory_rolled_back` at `ERROR` only when the wish key is present. A full-snapshot `execute` that omits the id and the operation logs `wishlist_store_error` at `ERROR`. Both become `RuntimeError` (`Wishlist storage operation failed`).

To verify both HTTP responses, run:

```bash
make test PYTEST_ARGS='-n 0 tests/test_item_busy_responses.py'
```

These tests inject `InventoryBusyError` into the store, exercise the real HTTP handlers, and
check response privacy, preserved form fields, and the unchanged item. They do not simulate an
actual SQLite lock; the module has an explicit 30-second timeout.

### 9. Reorder Permutation Validation Failure (`ValueError` / HTTP 400 Bad Request)
- **Symptom**: `PUT /api/wishlists/{wishlist_id}/items/reorder` returns `400 Bad Request` with detail `"Reorder list must contain exactly all active item IDs for this wishlist"` or `"Duplicate item IDs in reorder request"`.
- **Cause**: The submitted `item_ids` array contains duplicates, omits one or more active items, or includes archived/foreign item IDs.
- **Resolution**: Retrieve the current list of active items using `GET /api/wishlists/{wishlist_id}/items` and supply the complete set of IDs in the desired order.

### 10. Modifying or Booking Archived Items (`WishlistArchivedError` / HTTP 409 Conflict)
- **Symptom**: `PATCH /api/wishlists/{wishlist_id}/items/{item_id}` returns `409 Conflict` with `"Cannot edit archived item"`.
- **Cause**: The target item has `is_archived = True`.
- **Resolution**: Archived items are frozen to preserve integrity. Restore the item first via `POST /api/wishlists/{wishlist_id}/items/{item_id}/restore` before applying modifications.

### 11. Target Recipient Membership Validation Failure (`ValueError` / HTTP 400 Bad Request)
- **Symptom**: `POST` or `PATCH` on an item returns `400 Bad Request` with `"Recipient user X is not a member of wishlist Y"`.
- **Cause**: The provided `recipient_user_id` does not correspond to the wishlist owner or any active collaborator member.
- **Resolution**: Ensure the intended recipient has accepted an invite token to become an official member of the wishlist, or supply `recipient_name` as a textual note without setting `recipient_user_id`.

### 12. Unauthorized Action on Item (`PermissionDeniedError` / HTTP 403 Forbidden)
- **Symptom**: Item mutations or reordering return `403 Forbidden`.
- **Cause**: The caller lacks the `can_add_or_edit_item` privilege on the target wishlist (e.g. viewer role or non-member).
- **Resolution**: Wishlist administrators must promote the user to `editor` or `admin` via `PATCH /api/wishlists/{id}/members/{user_id}/role`.
