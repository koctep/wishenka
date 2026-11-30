"""Unit tests for ``tests.conftest`` run-directory cleanup and terminal summary hooks."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from tests.conftest import (
    _EXIT_STATUS,
    _RUN_DIRS,
    pytest_terminal_summary,
    pytest_unconfigure,
)

pytestmark = pytest.mark.timeout(10)


class _FakeConfig:
    """Minimal ``pytest.Config`` stub providing a real ``pytest.Stash``."""

    def __init__(self) -> None:
        self.stash = pytest.Stash()


class _FakeTerminalReporter:
    """Minimal ``TerminalReporter`` stub capturing ``write_line`` output."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def write_line(self, line: str) -> None:
        self.lines.append(line)


def _make_run_dirs(tmp_path: Path) -> list[Path]:
    """Create populated basetemp and tmpdir directories simulating a test run."""
    basetemp = tmp_path / "basetemp"
    tmpdir = tmp_path / "tmpdir"
    for directory in (basetemp, tmpdir):
        directory.mkdir()
        (directory / "marker.txt").write_text("artifact", encoding="utf-8")
    return [basetemp, tmpdir]


@pytest.mark.parametrize(
    ("exit_status", "should_exist"),
    [
        (int(pytest.ExitCode.OK), False),
        (int(pytest.ExitCode.NO_TESTS_COLLECTED), False),
        (int(pytest.ExitCode.TESTS_FAILED), True),
    ],
)
def test_pytest_unconfigure_directory_cleanup_by_exit_status(
    tmp_path: Path,
    exit_status: int,
    should_exist: bool,
) -> None:
    directories = _make_run_dirs(tmp_path)
    config = _FakeConfig()
    config.stash[_RUN_DIRS] = directories
    config.stash[_EXIT_STATUS] = exit_status

    pytest_unconfigure(cast(pytest.Config, config))

    for directory in directories:
        assert directory.exists() is should_exist


def test_pytest_unconfigure_missing_exit_status_preserves_directories(tmp_path: Path) -> None:
    directories = _make_run_dirs(tmp_path)
    config = _FakeConfig()
    config.stash[_RUN_DIRS] = directories

    pytest_unconfigure(cast(pytest.Config, config))

    for directory in directories:
        assert directory.exists() is True


@pytest.mark.parametrize(
    "exit_status",
    [int(pytest.ExitCode.OK), int(pytest.ExitCode.TESTS_FAILED)],
)
def test_pytest_unconfigure_empty_run_dirs_is_noop(exit_status: int) -> None:
    config = _FakeConfig()
    config.stash[_RUN_DIRS] = []
    config.stash[_EXIT_STATUS] = exit_status

    pytest_unconfigure(cast(pytest.Config, config))


@pytest.mark.parametrize(
    ("exit_status", "expect_notice"),
    [
        (int(pytest.ExitCode.OK), False),
        (int(pytest.ExitCode.NO_TESTS_COLLECTED), False),
        (int(pytest.ExitCode.TESTS_FAILED), True),
    ],
)
def test_pytest_terminal_summary_notice_by_exit_status(
    tmp_path: Path,
    exit_status: int,
    expect_notice: bool,
) -> None:
    directories = _make_run_dirs(tmp_path)
    config = _FakeConfig()
    config.stash[_RUN_DIRS] = directories
    reporter = _FakeTerminalReporter()

    pytest_terminal_summary(reporter, exit_status, cast(pytest.Config, config))

    if expect_notice:
        assert len(reporter.lines) == 1
        assert "test files kept for diagnosis:" in reporter.lines[0]
        assert str(directories[0]) in reporter.lines[0]
    else:
        assert reporter.lines == []


def test_pytest_terminal_summary_empty_run_dirs_writes_nothing() -> None:
    config = _FakeConfig()
    config.stash[_RUN_DIRS] = []
    reporter = _FakeTerminalReporter()

    pytest_terminal_summary(
        reporter, int(pytest.ExitCode.TESTS_FAILED), cast(pytest.Config, config)
    )

    assert reporter.lines == []
