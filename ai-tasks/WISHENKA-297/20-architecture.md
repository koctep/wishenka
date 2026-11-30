# WISHENKA-297: Enable reproducible Chromium browser tests in non-root environments

## Research

### Codebase Inspection
1. **Browser discovery & probe (`tests/browser_support.py`)**:
   - Standard-library-only module used by both the `chromium_executable` session fixture (`tests/conftest.py`) and `python -m tests.browser_support` (`Makefile` `deps-browser`).
   - `find_candidates(env, path=None)` currently checks only:
     1. `WISHENKA_CHROMIUM_BIN` (explicit override, no `PATH` fallback).
     2. `PATH` lookup for `chromium`, `chromium-browser`, `google-chrome-stable`, `google-chrome`.
   - `probe(executable, timeout=10.0)` runs `<executable> --version` and requires exit code `0` and non-empty stdout.
   - `check_chromium` enforces fail-loudly semantics by default; `WISHENKA_SKIP_BROWSER_TESTS=1` skips only when `CI` is falsy.
2. **Browser provisioning (`Makefile` `deps-browser`)**:
   - Currently runs `$(PYTHON) -m tests.browser_support`. Only when exit code is `2` (`EXIT_NOT_FOUND`), `WISHENKA_CHROMIUM_BIN` is unset, `/etc/os-release` has `ID=debian`, and `apt-get` exists, it runs `SUDO=sudo` (when `id -u != 0`) `apt-get update && apt-get install -y chromium`.
   - In non-root environments without passwordless `sudo` (confirmed in this container: `uid=501(il)`, `sudo -n true` fails with `sudo: a password is required`) and without a preinstalled system browser (as documented in `ai-tasks/WISHENKA-95/41-baseline-test-evidence.md`), `make deps-browser` fails immediately and all 115 browser tests fail at fixture setup.
3. **Browser CDP driver (`tests/browser_cdp.py`, `tests/conftest.py`)**:
   - `CdpBrowser._launch()` starts Chromium with `--headless --no-sandbox --disable-gpu --disable-dev-shm-usage --remote-debugging-port=0 --user-data-dir=<profile> about:blank` on an exec-capable disk directory (`xdist_support.disk_mkdtemp("chromium")`).
   - Verified in this container (`Debian GNU/Linux 13 (trixie)`, `aarch64`): both `/usr/bin/chromium` (`156.0.8078.108`) and Chrome for Testing (`159.0.8154.6` in `~/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome`) pass `--version` and browser tests run (`test_click_toggles_card_both_ways` passed in 2.50s).
4. **Existing test & guard contracts (`tests/test_browser_prerequisites.py`, `doc/dev/testing.md`)**:
   - `make test` and `make check` must NOT depend on `deps-browser`.
   - `deps-browser` must NOT depend on `venv` or `deps` (only requires `.venv/bin/python`, no `pip install`).
   - `python -m tests.browser_support` must preserve exit codes `0` (OK), `2` (not found), `3` (broken).
   - Browser tests must never be hidden via `-m`, `-k`, `--deselect`, or `--ignore`.

### External Research (Web Search)
1. **Chrome for Testing (CfT) multi-architecture support**:
   - Google's Chrome for Testing officially publishes standalone zip archives for both `linux64` (`x86_64`) and `linux-arm64` (`aarch64`) starting from Chrome `153.0.8001.0` (`https://storage.googleapis.com/chrome-for-testing-public/{VERSION}/{PLATFORM}/chrome-{PLATFORM}.zip`).
   - Using a pinned CfT version (overridable via `WISHENKA_CHROMIUM_VERSION`) provides reproducible, deterministic builds across developer machines and containers without `root` or `sudo`.
2. **Non-root Linux runtime dependencies**:
   - Downloading a Chromium/CfT binary into a user-writable cache (`~/.cache/wishenka/chromium/...`) requires no root privileges.
   - However, Chromium still links against OS shared libraries (`libnss3`, `libnspr4`, `libgbm1`, etc.). In standard dev/agent containers these are typically present; if missing on a minimal image, `<binary> --version` fails with an `error while loading shared libraries` message, which `probe()` captures and surfaces clearly so the user/admin knows the exact OS-level prerequisite.

## Implementation Plan

1. **Managed cache discovery in `tests/browser_support.py`**:
   - Add user-local managed browser path resolution (`WISHENKA_CHROMIUM_CACHE_DIR`, or `XDG_CACHE_HOME`, or `HOME` in `env` — never leaking host `Path.home()` when `env` omits `HOME` in isolated unit tests).
   - Keep precedence order: `WISHENKA_CHROMIUM_BIN` (no fallback) → `PATH` (`chromium`, `chromium-browser`, `google-chrome-stable`, `google-chrome`) → managed cache binary (`<cache>/wishenka/chromium/<platform>-<version>/chrome-<platform>/chrome`).
2. **Non-root browser provisioner (`tests/browser_provision.py`)**:
   - Implement a stdlib-only provisioner (`python -m tests.browser_provision`) that:
     - Checks if a usable browser is already discovered via `tests.browser_support` (idempotent fast path: exits `0` without downloading).
     - Respects `WISHENKA_CHROMIUM_BIN` (if set and invalid, fails without downloading).
     - Determines CfT platform (`linux64` for `x86_64`/`amd64`, `linux-arm64` for `aarch64`/`arm64`) and pinned version (`DEFAULT_CFT_VERSION`, overridable via `WISHENKA_CHROMIUM_VERSION`).
     - Downloads the CfT zip archive into a temporary directory, extracts it atomically into the managed cache directory, ensures executable permissions (`0o755` on `chrome` and helper binaries), and verifies via `tests.browser_support.probe()`.
     - Reports clear, actionable errors on unsupported OS/arch, network/HTTP failure, archive corruption, or missing shared libraries.
3. **`Makefile` `deps-browser` update**:
   - Run `$(PYTHON) -m tests.browser_support` first; if `rc == 2` and `WISHENKA_CHROMIUM_BIN` is empty:
     - If `id -u == 0` (root) or `sudo -n true 2>/dev/null` (passwordless sudo) on Debian with `apt-get`, `apt-get install -y chromium` remains supported;
     - Otherwise (all non-root environments without passwordless `sudo`, and non-Debian Linux), invoke `$(PYTHON) -m tests.browser_provision` and re-verify with `$(PYTHON) -m tests.browser_support`.
4. **Documentation (`doc/dev/testing.md`)**:
   - Document non-root provisioning, cache location, environment variables (`WISHENKA_CHROMIUM_CACHE_DIR`, `WISHENKA_CHROMIUM_VERSION`), precedence rules, and troubleshooting (missing shared libraries, offline/air-gapped `WISHENKA_CHROMIUM_BIN`).
5. **Verification**:
   - Run `make check` and verify `pytest -m browser` passes using the provisioned non-root Chromium (tested both with system Chromium and with `PATH` excluding `/usr/bin/chromium` + `WISHENKA_CHROMIUM_CACHE_DIR` pointing to the non-root provisioned binary).

**Mandatory — Failing Repro (next Step 3):**
- **File**: `tests/test_browser_nonroot_provisioning.py` (with `pytestmark = pytest.mark.timeout(30)` and exec-capable `tmp_path` via `xdist_support.disk_mkdtemp`).
- **What it asserts (desired behavior)**:
  1. `tests.browser_provision` module exists and exposes `provision_chromium(...)` and CLI `python -m tests.browser_provision`.
  2. When no browser is on `PATH` and `sudo` fails (simulated via a failing `sudo` shim on `PATH`), `provision_chromium` downloads/extracts from a local `file://` / mock zip archive into `WISHENKA_CHROMIUM_CACHE_DIR` without invoking `sudo`, and `check_chromium` subsequently discovers it (`action == "ok"`).
  3. `WISHENKA_CHROMIUM_BIN` and `PATH` browsers take precedence over the managed cache browser.
  4. Re-running `provision_chromium` when the managed browser is already valid is idempotent (does not re-fetch).
  5. Unsupported platform/arch or a broken binary (failing `--version`, e.g., simulated missing shared library) returns a non-zero exit code with an actionable diagnostic message.
  6. `Makefile` `deps-browser` recipe does not unconditionally invoke `sudo` when `sudo -n` is unavailable, and delegates to `tests.browser_provision`.
- **How to force failure without live external deps**: Fake zip archive served via `file://` URL or `urlopen` monkeypatch, fake browser shell scripts in `tmp_path`, and a fake `sudo` script that exits `1` with `sudo: a password is required`.
- **Sequencing**: Write red tests in Step 3 (verify they fail against current code) → implement `tests/browser_provision.py`, `tests/browser_support.py`, and `Makefile` changes in Step 4 until green.

## Architecture

### Module Diagram

```mermaid
flowchart TD
    Make["Makefile: deps-browser"] -->|"1. Check existing"| BS["tests/browser_support.py"]
    Make -->|"2a. root/passwordless sudo on Debian"| Apt["apt-get install chromium"]
    Make -->|"2b. non-root / non-Debian"| BP["tests/browser_provision.py"]
    BP -->|"Downloads & extracts (stdlib)"| Cache["User Cache: ~/.cache/wishenka/chromium/"]
    BS -->|"1. WISHENKA_CHROMIUM_BIN"| Explicit["Explicit binary"]
    BS -->|"2. PATH lookup"| System["System Chromium/Chrome"]
    BS -->|"3. Managed cache lookup"| Cache
    Conftest["tests/conftest.py: chromium_executable"] --> BS
    CDP["tests/browser_cdp.py: CdpBrowser"] --> Conftest
```

### Module Responsibilities

| Module | Responsibility |
| --- | --- |
| `tests/browser_support.py` | Single source of truth for browser candidate discovery (`WISHENKA_CHROMIUM_BIN` → `PATH` → managed cache), `--version` probing, fail/skip policy, and `python -m tests.browser_support` CLI (`0`/`2`/`3`). Stdlib only. |
| `tests/browser_provision.py` | Non-root Chromium provisioner (`python -m tests.browser_provision`). Resolves platform (`linux64` / `linux-arm64`), downloads pinned Chrome for Testing zip via `urllib.request`, extracts atomically into user cache, sets executable bits, and validates with `probe()`. Stdlib only. |
| `Makefile` (`deps-browser`) | Entry point for browser setup. Uses `tests.browser_support` to check existing browsers; falls back to `apt-get` only when root/passwordless `sudo` is available on Debian, otherwise runs `tests.browser_provision`. |
| `tests/conftest.py` | Unchanged interface: `chromium_executable` calls `check_chromium(os.environ)` and automatically picks up browsers provisioned into the user cache. |
| `doc/dev/testing.md` | Documents non-root setup, cache env vars, and troubleshooting. |

### Architectural Patterns & Justification
- **Standard-library-only tooling**: Both `tests/browser_support.py` and `tests/browser_provision.py` use only Python stdlib (`urllib.request`, `zipfile`, `platform`, `pathlib`, `subprocess`) so `make deps-browser` remains independent of `make deps` (`pip install`), matching existing `Makefile` contracts.
- **Explicit precedence chain**: `WISHENKA_CHROMIUM_BIN` → `PATH` → managed cache ensures existing system/CI setups are never disrupted while non-root environments work zero-config after `make deps-browser`.
- **Isolated cache resolution in `env`**: Resolving `WISHENKA_CHROMIUM_CACHE_DIR` / `XDG_CACHE_HOME` / `HOME` strictly from the passed `env` mapping keeps unit tests deterministic and isolated from the host user's home directory.

### Main Interfaces
- `tests.browser_support.managed_cache_dir(env: Mapping[str, str]) -> Path | None`
- `tests.browser_support.find_candidates(env: Mapping[str, str], path: str | None = None) -> list[str]`
- `tests.browser_provision.platform_tag(system: str | None = None, machine: str | None = None) -> str`
- `tests.browser_provision.provision_chromium(env: Mapping[str, str], *, version: str | None = None, url_template: str | None = None) -> ProvisionResult`
- CLI: `python -m tests.browser_provision` (exit `0` on success/already-present, non-zero with diagnostic stderr on failure).

## Q&A

1. **Why Chrome for Testing (`chrome-{platform}.zip`) instead of `playwright install chromium`?**
   - `playwright` is not a project dependency (`pyproject.toml`), and `make deps-browser` must not require `pip install` (`test_make_deps_browser_dry_run_succeeds_without_pip`). Chrome for Testing is an official Google distribution with both `linux64` and `linux-arm64` builds downloadable using Python's standard library.
2. **Why not auto-discover `~/.cache/ms-playwright`?**
   - Playwright's cache directory structure and revisions are external to this repo and may or may not exist. Managing `~/.cache/wishenka/chromium` gives deterministic, version-pinned reproducibility under the project's own control, while users who want a Playwright binary can still point `WISHENKA_CHROMIUM_BIN` to it.
