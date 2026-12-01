# WISHENKA-286: Technical Debt Analysis

The task meets its approved scope: domain, store name, preview URL and logs on the preview path.
It does **not** stop credentials from being saved. That is the HIGH follow-up below. One blocker,
a regression introduced by this diff, was found after the first analysis and is fixed (see below).

## Fixed Blocker: Raw Input Saved as Title for Truncated Links

With `url_truncated`, the preview has no title, so web quick add with an empty title stored the
whole raw input, username and full password, as the item title. At `8d2c9a0` the title was only
the tail (confirmed by an offline preview-then-submit probe on both trees).

- Fix: `quick_add_item` does not use the raw input as the title when
  `classify(raw_input).url_truncated`. The existing `empty_title` refusal (400, localized notice)
  applies, nothing is stored, and the typed text stays in the quick-add input.
- A title typed by the user is saved as before, without a link.
- Tests: `test_quick_add_never_stores_truncated_input_as_title` and
  `test_quick_add_saves_typed_title_for_truncated_input` in
  `tests/test_url_credentials_domain.py`. The first was red before the fix; the second is a
  regression guard that also passes without it.
- The refusal is logged with the existing reason `empty_title`, so it is not counted separately.

Line numbers refer to the uncommitted working tree on top of `8d2c9a0`. "Probe" means a local
offline run of `UniversalInputClassifier.classify`, `sanitize_link`, `extract_domain` and
`derive_store_name` made during this step. "Code" means the path was read, not executed.

## Shortcuts Taken

### Credentials Can Still Be Saved (HIGH)

1. **Web quick add, empty title** (code). `quick_add_item`
   (`wishenka/web/routes/items_ui.py:569-572`) uses the whole raw input as the title when `title`
   is empty, except for a detected truncated link. This covers a fallback card with no residual
   text (including a cleanly redacted, SSRF-blocked credential link, and a rejected non-truncated
   link with no other text) and a submit without a preview card. A rejected non-truncated link
   with other text gets that other text as the title instead. The title is stored and shown with
   the wishlist item.
2. **Bot draft** (code). `wishenka/bot/capture.py:390-393` stores
   `classification.normalized_url`, not the sanitized preview URL. The draft keeps the
   credentials, or the cut start such as `https://user:pa`. `_safe_web_url` (line 87) checks only
   scheme and host, so such a link can be saved to a wishlist.
   - The `unsupported` branch (lines 379-383) also puts a raw `ftp://u:p@host` link into the
     draft data. Saving is refused there, but the draft holds it.
3. **Details form** (code). `get_new_item_modal`
   (`wishenka/web/routes/items_ui.py:733-740`) takes the link from the classified raw input only
   when no title is passed and no ready link is passed. With `url=None` this includes uncleanable
   links and the start of a truncated one.
4. **Schemeless and foreign-scheme links** (probe). `u:p@host.com/x` and `ftp://u:p@host.com`
   give a clean URL, but `u:p@` stays in `residual_text`, so it reaches the preview title and the
   bot draft title. For `john.de:pass@host.com` the name `john.de` becomes the link, the logged
   domain and the store name, and `:pass@host.com` becomes the title.
5. **Second credential link in one message** (probe). Only the first link is processed. For
   `https://a.example.com https://bob:SECRET@b.example.com/x`, the second link stays whole in
   `residual_text` and becomes the title. This predates the task and is **not** in the
   out-of-scope list of `20-architecture.md`.
6. **Direct link fields are not sanitized** (code, pre-existing). A link typed or sent as a link
   is stored as is, credentials included:
   - web quick add `link` field (`wishenka/web/routes/items_ui.py:556`, stored at line 622);
   - create and edit modals (`items_ui.py:795` and `:1037`, through `_parse_item_modal_form`);
   - REST create and update (`wishenka/web/routes/items.py:135` and `:251`);
     `wishenka/items/schemas.py:34` and `:59` check only the length;
   - bot draft link edit: saving checks it with `_safe_web_url`
     (`wishenka/bot/capture.py:87`), which looks only at scheme, host and unsafe characters.

Items 1-3 are listed as out of scope in `10-requirements.md`; item 4 is in
`20-architecture.md`.

### Truncated Forms the Rule Does Not Detect (HIGH)

**FR-4 is not met literally** for these forms: it requires that credentials of a link that cannot
be cleaned stay out of logs and the store name. Undetected forms such as
`https://john.doe:12 34@host.com` and `https://john smith@host.com` are still fetched and logged,
with the username (`john.doe`, `john`) as the domain.

The probe confirmed the residual limitations in `20-architecture.md`: `url_truncated` stays
`False`, the name reaches the logged domain or the store name, and the password tail reaches the
title.

| Input | Domain (logged) | Left in title |
| ----- | --------------- | ------------- |
| `https://john smith@host.com` | `john` | `smith@host.com` |
| `https://user :secret@host.com` | `user` | `:secret@host.com` |
| `https://u:12 3/4@host.com` | `u` | `3/4@host.com` |
| `https://john.doe:12 34@host.com` | `john.doe` | `34@host.com` |
| `https://john.doe: secret@host.com` | `john.doe` | `secret@host.com` |
| `https://o' brien@host.com` | `o` | `' brien@host.com` |
| `https://u:pa'ss?w@host.com` | none (`url=None`) | `'ss?w@host.com` |
| `https://'brien@host.com/x` | `host.com` | `https://'brien@` |

Where the cut start passes `sanitize_link`, `fetch_preview` also goes on to fetch it (code). The
username can then be sent to DNS as a host name, and a name such as `john.doe` can be a real
third-party domain.

### Accepted by Design

- **Formally valid forms** (probe): `https://u:12/w@host`, `https://u:12#w@host`,
  `https://u:/w@host` and the other forms listed in the architecture are ordinary links. `u` is
  logged as the domain, and the whole link, password included, is returned and can be saved.
- **False positives of the truncation rule** (probe): `<a href="https://shop.ru">mail@x.ru</a>`,
  `https://intranet:8080 ... a@mail.ru` and `https://u:p@shop.ru ... a@mail.ru` give
  `url_truncated=True`, so the preview has no URL and no title.
- **Fail-closed behavior change**: any uncleanable link, with or without credentials
  (`https://host:abc/x`, `(https://shop.ru:443),`), now gives `url=None` and `invalid_url`.
- **Lost text**: for a truncated link, `residual_text=None` also drops the text before the link.
- **`url_truncated` is not logged** on `item_preview_invalid_url`, as the approved design limits
  the fields. Operators cannot count truncation rejections or false positives separately.
- **Out of scope**: secrets in query parameters, and links and store names saved earlier.

### Deviations from the Architecture

None found in the production diff.

## Code Quality Issues

- **Redaction is applied per consumer.** `fetch_preview` returns a clean URL, but the bot, the
  details form and quick add read the raw input or the classifier result themselves. This is the
  root of the HIGH item. A fix should sanitize at one shared point, including `residual_text`.
- **Two parsers decide what is safe.** `sanitize_link` (`items/ssrf.py:120-126`) redacts with
  `httpx.URL` and validates with `urlsplit` through `extract_domain`. No failing case was found,
  but a future change must consider both.
- **Truncation detection is heuristic.** Three regular expressions repair the effect of
  `EXPLICIT_URL_REGEX` stopping at spaces and quotes (`items/classifier.py:25-49`).
- **Input is classified twice per web preview**: in `preview_item_input` and again in
  `fetch_preview`.
- **Literal values**: the `invalid_url` reason and the `[invalid-url]` placeholder are inline
  strings, like the neighboring reasons.
- **Pre-existing**: `parser` and `MarketplaceRegistry` each have a `derive_store_name`;
  `fetch_preview` repeats the `ItemPreviewDTO` construction in many branches;
  `UrlMetadataService.fetch_and_extract` has no callers in `wishenka/`.

## Missing Tests

No timeout blocker: `tests/test_url_credentials_domain.py` and
`tests/test_ssrf_configurable_settings.py` declare module-level
`pytestmark = pytest.mark.timeout(30)`.

Not covered:

- Saved data: quick add title, bot draft `link` and details form `link` for credential links.
  The existing bot and details form tests check only that the truncated tail is not in the title.
- Schemeless, foreign-scheme and second-link inputs.
- The undetected truncated forms, formally valid forms and false positives: no test pins the
  accepted behavior.
- The behavior change for uncleanable links without credentials (`https://host:abc/x`).
- Run time of the classifier on long input.
- Exception text in `item_preview_network_error` and `item_metadata_parsing_error` for markers
  in query strings or redirect targets.

After the blocker fix: `make test` 2947 passed, 2 skipped, 2 failed (the WISHENKA-372 pair);
`make analyze` clean.

## Performance Concerns

**Quadratic backtracking with no input length cap on the web** (MEDIUM). Measured in this step
with a direct call on dotted input, matching the reviewer's figures:

| Length | `DOMAIN_URL_REGEX.search` | `HOST_PORT_REGEX.fullmatch` |
| ------ | ------------------------- | --------------------------- |
| 2 048 | 0.06 s | 0.01 s |
| 10 000 | 1.35 s | 0.22 s |
| 20 000 | 5.6 s | 0.87 s |
| 40 000 | 22.0 s | 3.5 s |

- `HOST_PORT_REGEX` (`items/classifier.py:26-31`) is new in this task. It runs only for an
  explicit link whose network part contains `:` and no `/`, `?`, `#`.
- `DOMAIN_URL_REGEX` (`items/classifier.py:18-23`) predates the task.
- The bot rejects input over 2048 characters. The web preview and details form have no cap, and
  no body size limit was found in the application code (a reverse proxy was not checked).
- `classify` is synchronous inside async routes, so one authenticated request can stall the event
  loop. The web preview classifies twice.
- The blocker fix adds one `classify` call to web quick add when `title` is empty, also uncapped.
  It runs before the wishlist access check, and it emits a DEBUG `input_classified` record that,
  for undetected forms, carries the username fragment as the domain (the preview path does too).

Otherwise, the change adds no network calls, and `sanitize_link` adds only a few URL parses.

## Follow-up Tasks

### New Follow-ups

- **HIGH** - [WISHENKA-397](https://pypost.atlassian.net/browse/WISHENKA-397): Stop credentials from URLs being saved or shown as titles and links.
  - Sanitize the title fallback in `quick_add_item`, the bot draft link (both branches) and the
    details form link.
  - Pre-existing: sanitize or reject credentials in the direct link fields (web quick add,
    create and edit modals, REST create and update, bot link edit).
  - Redact credentials from `residual_text`: schemeless, foreign-scheme and additional links.
  - Add tests for the stored values.
- **HIGH** - [WISHENKA-398](https://pypost.atlassian.net/browse/WISHENKA-398): Handle the undetected truncated forms, so that name and password tail reach
  neither logs, titles nor DNS.
- **MEDIUM** - [WISHENKA-399](https://pypost.atlassian.net/browse/WISHENKA-399): Bound classifier input and remove quadratic backtracking.
  Add a length cap on the web preview and details form, and fix `HOST_PORT_REGEX` and
  `DOMAIN_URL_REGEX`.
- **MEDIUM** - [WISHENKA-400](https://pypost.atlassian.net/browse/WISHENKA-400): Audit exception text in `item_preview_network_error`
  (`items/service.py:405-418`) and `item_metadata_parsing_error` (lines 503-516). Both are reached
  only after `sanitize_link` passes, but what the text can quote was not checked.

### Accepted, Not Ticketed

- Formally valid forms such as `https://u:12/w@host` (architecture residual limitation).
- False positives of the truncation rule, the fail-closed behavior change and the lost text.
- `url_truncated` absent from `item_preview_invalid_url`.
- Secrets in query parameters and previously saved data: out of scope.
- The code quality items above; revisit them with the HIGH follow-up.

### Step 8 (Not a Follow-up Ticket)

- Update "Credential handling" and add `item_preview_invalid_url` and `invalid_url` to
  `doc/dev/items.md`. No separate user documentation change is needed.

### Pre-existing and Flaky Test Failures

- **NON-BLOCKER - pre-existing** -
  [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372):
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
- **NON-BLOCKER - flaky** -
  [WISHENKA-391](https://pypost.atlassian.net/browse/WISHENKA-391):
  - `tests/test_personal_settings_browser.py::test_locale_failure_reconciles_or_reports_unknown[commit-True]`
- **NON-BLOCKER - flaky** -
  [WISHENKA-395](https://pypost.atlassian.net/browse/WISHENKA-395):
  - `tests/test_cabinet_batch_and_read_tx_repro.py::test_cabinet_representative_volume_latency_and_chunking`
- **NON-BLOCKER - flaky** -
  [WISHENKA-396](https://pypost.atlassian.net/browse/WISHENKA-396):
  - `tests/test_wishlist_touch_reorder_browser.py::test_handle_and_feedback_computed_styles`
