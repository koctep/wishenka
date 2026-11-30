"""Non-root Chromium provisioner for browser UI tests.

Downloads and extracts a pinned Chrome for Testing (CfT) archive into the
user-writable managed cache directory without requiring ``root`` or ``sudo``.
Standard library only so ``make deps-browser`` stays independent of ``pip install``.
"""

import argparse
import os
import platform
import shutil
import stat
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tests import browser_support

DEFAULT_CFT_VERSION = "159.0.8154.6"
DEFAULT_URL_TEMPLATE = (
    "https://storage.googleapis.com/chrome-for-testing-public/"
    "{version}/{platform}/chrome-{platform}.zip"
)
URL_TEMPLATE_VAR = "WISHENKA_CHROMIUM_URL_TEMPLATE"
DEFAULT_DOWNLOAD_TIMEOUT = 120.0
_EXEC_BINARY_NAMES = frozenset(
    {"chrome", "chrome-wrapper", "chrome_crashpad_handler", "nacl_helper"}
)


@dataclass(frozen=True)
class ProvisionResult:
    """Outcome of ``provision_chromium``."""

    ok: bool
    executable: str | None
    message: str
    downloaded: bool = False


def platform_tag(system: str | None = None, machine: str | None = None) -> str:
    """Return the Chrome for Testing platform tag (``linux64`` or ``linux-arm64``)."""
    sys_name = (system if system is not None else platform.system()).strip()
    mach_name = (machine if machine is not None else platform.machine()).strip()
    if sys_name.casefold() != "linux":
        raise ValueError(
            f"Unsupported OS for Chromium provisioning: {sys_name!r} (only Linux is supported)."
        )
    arch = mach_name.casefold()
    if arch in {"x86_64", "amd64"}:
        return "linux64"
    if arch in {"aarch64", "arm64"}:
        return "linux-arm64"
    raise ValueError(
        f"Unsupported architecture for Chromium provisioning: {mach_name!r} "
        "(supported: x86_64/amd64, aarch64/arm64)."
    )


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    """Extract a zip archive into ``dest_dir``, preventing path traversal and restoring modes."""
    dest_root = dest_dir.resolve()
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            member_path = Path(info.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"Unsafe zip member path: {info.filename!r}")
            target = (dest_root / member_path).resolve()
            if target != dest_root and dest_root not in target.parents:
                raise ValueError(f"Zip member escapes destination: {info.filename!r}")

            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)

            unix_mode = (info.external_attr >> 16) & 0o777
            if unix_mode:
                target.chmod(unix_mode)
            elif target.name in _EXEC_BINARY_NAMES or ".so" in target.name:
                current = target.stat().st_mode
                target.chmod(current | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _download_archive(url: str, dest_file: Path, timeout: float) -> None:
    """Download ``url`` to ``dest_file`` using stdlib ``urllib.request``."""
    req = urllib.request.Request(url, headers={"User-Agent": "wishenka-browser-provision/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as response, dest_file.open("wb") as out:
        shutil.copyfileobj(response, out)


def provision_chromium(
    env: Mapping[str, str],
    *,
    version: str | None = None,
    url_template: str | None = None,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
) -> ProvisionResult:
    """Ensure a working Chromium binary is available, provisioning into user cache if needed."""
    path_env = env.get("PATH", "")
    explicit = env.get(browser_support.BIN_VAR, "").strip()
    if explicit:
        check = browser_support.check_chromium(env, path=path_env)
        if check.action == "ok":
            return ProvisionResult(True, check.executable, check.message, downloaded=False)
        return ProvisionResult(False, None, check.message, downloaded=False)

    existing = browser_support.check_chromium(env, path=path_env)
    if existing.action == "ok":
        return ProvisionResult(True, existing.executable, existing.message, downloaded=False)

    try:
        plat = platform_tag()
    except ValueError as err:
        return ProvisionResult(False, None, str(err), downloaded=False)

    cache_dir = browser_support.managed_cache_dir(env)
    if cache_dir is None:
        return ProvisionResult(
            False,
            None,
            "Cannot determine managed cache directory: set WISHENKA_CHROMIUM_CACHE_DIR, "
            "XDG_CACHE_HOME, or HOME.",
            downloaded=False,
        )

    resolved_version = (version or env.get(browser_support.VERSION_VAR, "")).strip()
    if not resolved_version:
        resolved_version = DEFAULT_CFT_VERSION

    template = (url_template or env.get(URL_TEMPLATE_VAR, "")).strip() or DEFAULT_URL_TEMPLATE
    url = template.format(version=resolved_version, platform=plat)

    target_root = cache_dir / f"{plat}-{resolved_version}"
    binary_path = target_root / f"chrome-{plat}" / "chrome"

    cache_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wishenka-cft-", dir=str(cache_dir)) as tmp_name:
        tmp_dir = Path(tmp_name)
        zip_file = tmp_dir / "chrome.zip"
        extract_dir = tmp_dir / "extract"
        extract_dir.mkdir()

        try:
            _download_archive(url, zip_file, timeout=timeout)
        except (urllib.error.URLError, OSError, ValueError) as err:
            return ProvisionResult(
                False,
                None,
                f"Failed to download Chromium from {url}: {err}. "
                f"Check network access or set {browser_support.BIN_VAR} to a local binary.",
                downloaded=False,
            )

        try:
            _safe_extract_zip(zip_file, extract_dir)
        except (zipfile.BadZipFile, OSError, ValueError) as err:
            return ProvisionResult(
                False,
                None,
                f"Failed to extract Chromium archive from {url}: {err}",
                downloaded=False,
            )

        extracted_binary = extract_dir / f"chrome-{plat}" / "chrome"
        if not extracted_binary.is_file():
            return ProvisionResult(
                False,
                None,
                f"Extracted archive from {url} does not contain expected binary "
                f"'chrome-{plat}/chrome'.",
                downloaded=False,
            )
        extracted_binary.chmod(extracted_binary.stat().st_mode | 0o755)

        if target_root.exists():
            shutil.rmtree(target_root)
        os.replace(extract_dir, target_root)

    probe_result = browser_support.probe(str(binary_path))
    if not probe_result.ok:
        shutil.rmtree(target_root, ignore_errors=True)
        return ProvisionResult(
            False,
            None,
            f"Provisioned Chromium at {binary_path} failed '--version' check "
            f"({probe_result.detail}). If OS shared libraries are missing, install them "
            f"(e.g. libnss3, libnspr4, libgbm1) or set {browser_support.BIN_VAR}.",
            downloaded=True,
        )

    return ProvisionResult(
        True,
        str(binary_path),
        f"{binary_path} {probe_result.version}",
        downloaded=True,
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for ``python -m tests.browser_provision``."""
    parser = argparse.ArgumentParser(
        prog="python -m tests.browser_provision",
        description="Provision Chrome for Testing into the user-local managed cache.",
    )
    parser.add_argument(
        "--chromium-version",
        default=None,
        help=f"Chrome for Testing version (default: {DEFAULT_CFT_VERSION}).",
    )
    args = parser.parse_args(argv)
    result = provision_chromium(os.environ, version=args.chromium_version)
    if result.ok:
        print(result.message)
        return 0
    print(result.message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
