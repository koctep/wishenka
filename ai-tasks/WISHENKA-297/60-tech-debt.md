# WISHENKA-297: Technical Debt Analysis

## Shortcuts Taken

1. **Pinned Chrome for Testing version without automated bump (`tests/browser_provision.py`)**:
   - `DEFAULT_CFT_VERSION = "159.0.8154.6"` is hardcoded as the default CfT version. It can be overridden via `WISHENKA_CHROMIUM_VERSION` or `--chromium-version`, but there is no automated version check or documented update cadence if upstream retires the build.
2. **No SHA-256 / checksum verification on downloaded archives (`tests/browser_provision.py`)**:
   - `_download_archive` fetches the CfT zip over HTTPS and extracts it without verifying a cryptographic digest against a pinned checksum or CfT metadata manifest.
3. **Single-attempt download without retry (`tests/browser_provision.py`)**:
   - `_download_archive` executes a single `urllib.request.urlopen(..., timeout=120.0)` call; transient network errors or CDN 5xx responses fail immediately without backoff/retry.
4. **No concurrency lock on managed cache directory (`tests/browser_provision.py`)**:
   - Concurrent `provision_chromium` runs targeting the same `<plat>-<version>` directory could race on `shutil.rmtree(target_root)` and `os.replace(extract_dir, target_root)`. In normal usage `make deps-browser` runs once before parallel `pytest`.

## Code Quality Issues

1. **Long orchestration function (`tests/browser_provision.py`)**:
   - `provision_chromium` (~106 lines) combines explicit/existing browser short-circuits, platform and cache resolution, archive download, safe extraction, atomic swap, and post-install `--version` probing. Extracting the download-and-extract step into a dedicated helper would improve readability.
2. **Lexicographic cache sorting and missing architecture filter (`tests/browser_support.py`)**:
   - `_managed_cache_candidates` sorts `cache_dir.glob("*/chrome-*/chrome")` lexicographically (`reverse=True`) rather than by numeric version tuple, and does not filter out directories for other architectures when a cache directory is shared across hosts.
3. **Diagnostic wording (`tests/browser_support.py`)**:
   - `missing_message` reports `"no usable browser found on PATH (searched: ...)"` without mentioning that the managed user cache (`managed_cache_dir`) was also checked.

## Missing Tests

- **Timeout marker hygiene**: All tests in `tests/test_browser_nonroot_provisioning.py` declare `pytestmark = pytest.mark.timeout(30)` and bound subprocess calls (`timeout=15`), passing the `do-testing` blocker check.
- **Uncovered edge cases in `tests/test_browser_nonroot_provisioning.py`**:
  - `_safe_extract_zip` rejection of path-traversal entries (`../`, absolute paths), corrupt `BadZipFile` archives, and archives missing `chrome-<plat>/chrome`.
  - `provision_chromium` failing fast without downloading when `WISHENKA_CHROMIUM_BIN` is set to a non-existent or broken path.
  - `provision_chromium` returning an actionable error when `WISHENKA_CHROMIUM_CACHE_DIR`, `XDG_CACHE_HOME`, and `HOME` are all unset.
  - `managed_cache_dir` fallback precedence (`WISHENKA_CHROMIUM_CACHE_DIR` > `XDG_CACHE_HOME` > `HOME`).

## Performance Concerns

- No significant performance issues. `provision_chromium` is idempotent and short-circuits via `browser_support.check_chromium` without network I/O when a valid browser is already present. `probe()` is bounded to `10.0s` and downloads are bounded to `120.0s`.

## Follow-up Tasks

- **NON-BLOCKER (Low)**: Add SHA-256 checksum verification (or CfT manifest digest check) and simple retry/backoff for transient HTTP errors in `tests/browser_provision.py`. Jira: [WISHENKA-367](https://pypost.atlassian.net/browse/WISHENKA-367)
- **NON-BLOCKER (Low)**: Add edge-case unit tests in `tests/test_browser_nonroot_provisioning.py` for zip path traversal, corrupt archives, invalid `WISHENKA_CHROMIUM_BIN` short-circuit, missing cache env vars, and `XDG_CACHE_HOME`/`HOME` fallback precedence. Jira: [WISHENKA-368](https://pypost.atlassian.net/browse/WISHENKA-368)
- **NON-BLOCKER (Low)**: Refactor `provision_chromium` in `tests/browser_provision.py` into smaller helpers and update `missing_message` in `tests/browser_support.py` to mention the managed cache location. Jira: [WISHENKA-369](https://pypost.atlassian.net/browse/WISHENKA-369)
