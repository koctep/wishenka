"""Regression tests for WishlistStore import-order independence and decoupling."""

from __future__ import annotations

import subprocess
import sys

import pytest

pytestmark = pytest.mark.timeout(30)

CYCLE_MODULES = [
    "wishenka.notices.store",
    "wishenka.wishlists.store",
    "wishenka.wishlists.repository",
    "wishenka.wishlists.service",
    "wishenka.auth",
    "wishenka.auth.dependencies",
]


def _run_python(code: str) -> subprocess.CompletedProcess[str]:
    """Execute a snippet in a fresh Python interpreter without inheriting sys.modules."""
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
        timeout=25,
    )


def test_notices_store_does_not_import_wishlist_store_at_runtime() -> None:
    """Importing wishenka.notices.store must not load wishenka.wishlists.store."""
    code = (
        "import sys\n"
        "import wishenka.notices.store\n"
        "assert 'wishenka.wishlists.store' not in sys.modules, (\n"
        "    'wishenka.notices.store imported wishenka.wishlists.store at runtime'\n"
        ")\n"
    )
    result = _run_python(code)
    assert result.returncode == 0, f"stderr:\n{result.stderr}\nstdout:\n{result.stdout}"


def test_auth_dependencies_does_not_import_wishlist_store_at_runtime() -> None:
    """Exercising _is_session_active must not load wishenka.wishlists.store."""
    code = (
        "import asyncio\n"
        "import sys\n"
        "from contextlib import asynccontextmanager\n"
        "from types import SimpleNamespace\n"
        "from sqlalchemy.ext.asyncio import create_async_engine\n"
        "from wishenka.auth.dependencies import _is_session_active\n"
        "from wishenka.auth.models import SessionClaims\n"
        "from wishenka.config import Settings\n"
        "\n"
        "class FakeConn:\n"
        "    async def scalar(self, *_args, **_kwargs):\n"
        "        return 1\n"
        "\n"
        "class FakeStore:\n"
        "    def __init__(self, engine):\n"
        "        self.engine = engine\n"
        "        self.read_tx_used = False\n"
        "\n"
        "    @asynccontextmanager\n"
        "    async def read_transaction(self):\n"
        "        self.read_tx_used = True\n"
        "        yield FakeConn()\n"
        "\n"
        "async def main() -> None:\n"
        "    engine = create_async_engine('sqlite+aiosqlite:///:memory:')\n"
        "    try:\n"
        "        store = FakeStore(engine)\n"
        "        request = SimpleNamespace(\n"
        "            app=SimpleNamespace(state=SimpleNamespace(wishlist_store=store))\n"
        "        )\n"
        "        settings = Settings()\n"
        "        claims = SessionClaims(\n"
        "            telegram_id=123, first_name='Test', user_id=1, iat=0, exp=9999999999\n"
        "        )\n"
        "        active = await _is_session_active(request, settings, claims)\n"
        "        assert active is True\n"
        "        assert store.read_tx_used is True\n"
        "    finally:\n"
        "        await engine.dispose()\n"
        "\n"
        "asyncio.run(main())\n"
        "assert 'wishenka.wishlists.store' not in sys.modules, (\n"
        "    'wishenka.auth.dependencies imported wishenka.wishlists.store at runtime'\n"
        ")\n"
    )
    result = _run_python(code)
    assert result.returncode == 0, f"stderr:\n{result.stderr}\nstdout:\n{result.stdout}"


@pytest.mark.parametrize("first_module", CYCLE_MODULES)
def test_create_app_imports_regardless_of_cycle_entry_module(first_module: str) -> None:
    """Importing any former-cycle module first must allow importing create_app."""
    code = (
        f"import {first_module}\n"
        "from wishenka.web.app import create_app\n"
        "assert callable(create_app)\n"
    )
    result = _run_python(code)
    assert result.returncode == 0, f"stderr:\n{result.stderr}\nstdout:\n{result.stdout}"
