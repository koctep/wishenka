"""Failing repro for WISHENKA-297: reproducible Chromium provisioning in non-root environments.

Contract under test (see ai-tasks/WISHENKA-297/20-architecture.md):
- ``tests/browser_provision.py`` exposes ``platform_tag``, ``provision_chromium``, and CLI
  ``python -m tests.browser_provision``.
- Without a browser on ``PATH`` and with ``sudo`` failing, ``provision_chromium`` extracts a
  Chrome-for-Testing archive from a ``file://`` URL into ``WISHENKA_CHROMIUM_CACHE_DIR`` without
  invoking ``sudo``, and ``tests.browser_support.check_chromium`` subsequently discovers it.
- ``WISHENKA_CHROMIUM_BIN`` and ``PATH`` browsers take precedence over the managed cache browser.
- Re-running ``provision_chromium`` when a valid managed browser already exists is idempotent.
- Unsupported platform/arch or a broken binary (failing ``--version``) fails with a non-zero exit
  code and an actionable diagnostic message.
- ``Makefile`` ``deps-browser`` checks ``sudo -n`` before invoking ``sudo`` and delegates to
  ``tests.browser_provision``.

No live network and no real Chromium are used: archives are local ``file://`` zips containing fake
shell-script binaries on an exec-capable temp directory.
"""

import importlib
import importlib.util
import re
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from tests import browser_support, xdist_support

pytestmark = pytest.mark.timeout(30)

ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = ROOT / "Makefile"


@pytest.fixture
def tmp_path() -> Iterator[Path]:
    """Exec-capable disk temp dir (tmpfs is mounted ``noexec``; see WISHENKA-166)."""
    path = xdist_support.disk_mkdtemp("nonroot-prov")
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _bp() -> ModuleType:
    """Lazily import ``tests.browser_provision`` after asserting that it exists."""
    spec = importlib.util.find_spec("tests.browser_provision")
    assert spec is not None, "tests/browser_provision.py does not exist yet (Step 4)"
    return importlib.import_module("tests.browser_provision")


def _make_executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _make_failing_sudo(bin_dir: Path, marker_file: Path) -> Path:
    """Create a ``sudo`` shim that records invocation and exits 1 with password error."""
    return _make_executable(
        bin_dir / "sudo",
        f'echo "called" >> "{marker_file}"\necho "sudo: a password is required" >&2\nexit 1',
    )


def _make_cft_zip(zip_path: Path, platform_name: str, script_body: str) -> Path:
    """Build a minimal Chrome-for-Testing zip archive with ``chrome-<platform>/chrome``."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    member = f"chrome-{platform_name}/chrome"
    content = f"#!/bin/sh\n{script_body}\n".encode()
    with zipfile.ZipFile(zip_path, "w") as archive:
        info = zipfile.ZipInfo(member)
        # Include Unix permissions so extraction/chmod handling is exercised.
        info.external_attr = 0o100755 << 16
        archive.writestr(info, content)
    return zip_path


def _deps_browser_recipe() -> str:
    text = MAKEFILE.read_text(encoding="utf-8")
    match = re.search(
        r"^deps-browser:.*?(?=^\S|\Z)",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    assert match is not None, "deps-browser target not found in Makefile"
    return match.group(0)


def test_browser_provision_module_and_cli_exist() -> None:
    bp = _bp()
    assert callable(getattr(bp, "provision_chromium", None))
    assert callable(getattr(bp, "platform_tag", None))

    done = subprocess.run(
        [sys.executable, "-m", "tests.browser_provision", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def test_provision_downloads_into_managed_cache_without_sudo(tmp_path: Path) -> None:
    bp = _bp()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    sudo_marker = tmp_path / "sudo_called"
    _make_failing_sudo(bin_dir, sudo_marker)

    cache_dir = tmp_path / "cache"
    platform_name = bp.platform_tag()
    zip_path = _make_cft_zip(
        tmp_path / "cft.zip",
        platform_name,
        'echo "Google Chrome for Testing 159.0.8154.6"',
    )

    env = {
        "PATH": str(bin_dir),
        "WISHENKA_CHROMIUM_CACHE_DIR": str(cache_dir),
    }

    # Before provisioning, no browser is discovered.
    before = browser_support.check_chromium(env=env, path=str(bin_dir))
    assert before.action == "fail"

    result = bp.provision_chromium(
        env,
        version="159.0.8154.6",
        url_template=zip_path.as_uri(),
    )
    assert result.ok, result.message
    assert not sudo_marker.exists(), "provision_chromium must not invoke sudo"

    after = browser_support.check_chromium(env=env, path=str(bin_dir))
    assert after.action == "ok", after.message
    assert after.executable is not None
    assert str(cache_dir) in after.executable


def test_precedence_explicit_and_path_override_managed_cache(tmp_path: Path) -> None:
    bp = _bp()
    cache_dir = tmp_path / "cache"
    platform_name = bp.platform_tag()
    zip_path = _make_cft_zip(
        tmp_path / "cft.zip",
        platform_name,
        'echo "Google Chrome for Testing 159.0.8154.6"',
    )
    empty_bin = tmp_path / "empty_bin"
    empty_bin.mkdir()

    env_cache_only = {"WISHENKA_CHROMIUM_CACHE_DIR": str(cache_dir)}
    prov = bp.provision_chromium(
        env_cache_only,
        version="159.0.8154.6",
        url_template=zip_path.as_uri(),
    )
    assert prov.ok, prov.message

    # Without PATH or explicit bin, managed cache is selected.
    candidates_cache = browser_support.find_candidates(env_cache_only, path=str(empty_bin))
    assert candidates_cache
    assert str(cache_dir) in candidates_cache[0]

    # PATH browser takes precedence over managed cache.
    path_dir = tmp_path / "path_bin"
    path_browser = _make_executable(path_dir / "chromium", 'echo "Chromium 156.0.0.0"')
    candidates_path = browser_support.find_candidates(env_cache_only, path=str(path_dir))
    assert candidates_path[0] == str(path_browser)

    # WISHENKA_CHROMIUM_BIN takes precedence over both PATH and managed cache.
    explicit_browser = _make_executable(tmp_path / "explicit-chrome", 'echo "Chromium 157.0.0.0"')
    env_explicit = {
        "WISHENKA_CHROMIUM_CACHE_DIR": str(cache_dir),
        "WISHENKA_CHROMIUM_BIN": str(explicit_browser),
    }
    candidates_explicit = browser_support.find_candidates(env_explicit, path=str(path_dir))
    assert candidates_explicit == [str(explicit_browser)]

    # Isolated env without HOME/XDG_CACHE_HOME/WISHENKA_CHROMIUM_CACHE_DIR must not leak host HOME.
    managed_dir_fn = getattr(browser_support, "managed_cache_dir", None)
    assert callable(managed_dir_fn), "browser_support.managed_cache_dir must exist"
    assert managed_dir_fn({}) is None


def test_provision_is_idempotent_when_valid_browser_already_exists(tmp_path: Path) -> None:
    bp = _bp()
    cache_dir = tmp_path / "cache"
    platform_name = bp.platform_tag()
    zip_path = _make_cft_zip(
        tmp_path / "cft.zip",
        platform_name,
        'echo "Google Chrome for Testing 159.0.8154.6"',
    )
    env = {"WISHENKA_CHROMIUM_CACHE_DIR": str(cache_dir), "PATH": ""}

    first = bp.provision_chromium(env, version="159.0.8154.6", url_template=zip_path.as_uri())
    assert first.ok, first.message

    # Remove the archive and pass a non-existent URL; second run must succeed without fetching.
    zip_path.unlink()
    missing_url = (tmp_path / "does-not-exist.zip").as_uri()
    second = bp.provision_chromium(env, version="159.0.8154.6", url_template=missing_url)
    assert second.ok, second.message


def test_unsupported_platform_raises_diagnostic() -> None:
    bp = _bp()
    with pytest.raises((ValueError, RuntimeError)) as exc_info:
        bp.platform_tag(system="Windows", machine="x86_64")
    assert "Windows" in str(exc_info.value) or "unsupported" in str(exc_info.value).casefold()

    with pytest.raises((ValueError, RuntimeError)) as exc_info_arch:
        bp.platform_tag(system="Linux", machine="riscv64")
    assert "riscv64" in str(exc_info_arch.value)


def test_broken_provisioned_binary_fails_with_actionable_diagnostic(tmp_path: Path) -> None:
    bp = _bp()
    cache_dir = tmp_path / "cache"
    platform_name = bp.platform_tag()
    broken_zip = _make_cft_zip(
        tmp_path / "broken-cft.zip",
        platform_name,
        (
            'echo "error while loading shared libraries: libnss3.so: '
            'cannot open shared object file" >&2\nexit 127'
        ),
    )
    env = {"WISHENKA_CHROMIUM_CACHE_DIR": str(cache_dir), "PATH": ""}

    result = bp.provision_chromium(
        env,
        version="159.0.8154.6",
        url_template=broken_zip.as_uri(),
    )
    assert not result.ok
    assert "libnss3.so" in result.message or "shared libraries" in result.message


def test_cli_nonroot_failure_exits_nonzero_with_stderr(tmp_path: Path) -> None:
    _bp()
    cache_dir = tmp_path / "cache"
    missing_zip = (tmp_path / "missing.zip").as_uri()
    env = {
        "PATH": "",
        "WISHENKA_CHROMIUM_CACHE_DIR": str(cache_dir),
        "WISHENKA_CHROMIUM_URL_TEMPLATE": missing_zip,
    }
    done = subprocess.run(
        [sys.executable, "-m", "tests.browser_provision"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert done.returncode != 0
    assert done.stderr.strip(), "CLI failure must emit an actionable diagnostic on stderr"


def test_makefile_deps_browser_checks_sudo_n_and_delegates_to_provisioner() -> None:
    recipe = _deps_browser_recipe()
    assert "tests.browser_provision" in recipe, (
        "Makefile deps-browser must fall back to 'python -m tests.browser_provision' "
        "in non-root environments"
    )
    assert "sudo -n" in recipe, (
        "Makefile deps-browser must check 'sudo -n' before invoking sudo apt-get"
    )
