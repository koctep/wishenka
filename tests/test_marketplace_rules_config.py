"""Automated failing repro tests for WISHENKA-96.

Validates configurable marketplace rules and tracking parameters:
1. Loading marketplace rules and tracking parameters from an external YAML/JSON file.
2. Hot-reloading rules on file changes without restarting the process.
3. Fault-tolerant fallback to the last valid snapshot when the config file is malformed
   or fails validation, with error logging.
4. Fallback to built-in default rules when the config file is missing.
"""

import asyncio
import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wishenka.config import Settings
from wishenka.items.marketplaces import BaseMarketplaceRule, MarketplaceRegistry, clean_url
from wishenka.items.parser import derive_store_name
from wishenka.web.app import create_app, watch_marketplace_rules

pytestmark = pytest.mark.timeout(10)


@pytest.fixture(autouse=True)
def _reset_marketplace_registry() -> Iterator[None]:
    """Ensure registry state does not leak between tests."""
    yield
    if hasattr(MarketplaceRegistry, "reset_to_defaults"):
        MarketplaceRegistry.reset_to_defaults()


def test_load_marketplace_rules_from_yaml(tmp_path: Path) -> None:
    """Custom marketplace and tracking rules are loaded from a YAML file."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
tracking:
  prefixes:
    - "ad_"
  keys:
    - "custom_track"
  value_rules:
    - key: "from"
      match: "contains"
      values:
        - "share"
marketplaces:
  - name: "KazanExpress"
    domains:
      - "kazanexpress.ru"
    icon_url: "https://kazanexpress.ru/favicon.ico"
""".strip(),
        encoding="utf-8",
    )

    loaded = MarketplaceRegistry.configure(rules_file)

    assert loaded is True
    assert MarketplaceRegistry.derive_store_name("https://kazanexpress.ru/item/1") == "KazanExpress"
    assert (
        clean_url("https://kazanexpress.ru/item/1?custom_track=1&ad_id=2&keep=3")
        == "https://kazanexpress.ru/item/1?keep=3"
    )


def test_load_marketplace_rules_from_json_and_settings(tmp_path: Path) -> None:
    """Rules can be loaded from JSON and configured via Settings."""
    rules_file = tmp_path / "rules.json"
    rules_file.write_text(
        json.dumps(
            {
                "version": 1,
                "tracking": {
                    "prefixes": ["trk_"],
                    "keys": ["aff_id"],
                    "value_rules": [],
                },
                "marketplaces": [
                    {
                        "name": "KazanExpress",
                        "domains": ["kazanexpress.ru"],
                        "icon_url": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    settings = Settings(marketplace_rules_path=str(rules_file))
    loaded = MarketplaceRegistry.configure(settings.marketplace_rules_path)

    assert loaded is True
    assert (
        MarketplaceRegistry.derive_store_name("https://www.kazanexpress.ru/item/42")
        == "KazanExpress"
    )
    assert (
        clean_url("https://kazanexpress.ru/item/42?trk_src=push&aff_id=99&sku=7")
        == "https://kazanexpress.ru/item/42?sku=7"
    )


def test_hot_reload_updates_rules_on_file_change(tmp_path: Path) -> None:
    """Modifying the rules file on disk updates active rules on reload_if_changed."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
tracking:
  prefixes:
    - "utm_"
  keys:
    - "clid"
  value_rules: []
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
""".strip(),
        encoding="utf-8",
    )

    assert MarketplaceRegistry.configure(rules_file) is True
    assert MarketplaceRegistry.derive_store_name("https://kazanexpress.ru/item/1") is None
    assert (
        clean_url("https://kazanexpress.ru/item/1?new_track=1&keep=2")
        == "https://kazanexpress.ru/item/1?new_track=1&keep=2"
    )

    # Update rules on disk with a new marketplace and a new tracking parameter.
    rules_file.write_text(
        """
version: 1
tracking:
  prefixes:
    - "utm_"
    - "promo_"
  keys:
    - "clid"
    - "new_track"
  value_rules: []
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
  - name: "KazanExpress"
    domains:
      - "kazanexpress.ru"
""".strip(),
        encoding="utf-8",
    )

    reloaded = MarketplaceRegistry.reload_if_changed()

    assert reloaded is True
    assert MarketplaceRegistry.derive_store_name("https://kazanexpress.ru/item/1") == "KazanExpress"
    assert (
        clean_url("https://kazanexpress.ru/item/1?new_track=1&promo_code=abc&keep=2")
        == "https://kazanexpress.ru/item/1?keep=2"
    )


def test_invalid_reload_preserves_last_valid_rules_and_logs_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Invalid YAML/schema during reload keeps previous valid rules and logs an error."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
tracking:
  prefixes:
    - "ad_"
  keys:
    - "custom_track"
  value_rules: []
marketplaces:
  - name: "KazanExpress"
    domains:
      - "kazanexpress.ru"
""".strip(),
        encoding="utf-8",
    )

    assert MarketplaceRegistry.configure(rules_file) is True

    # Write syntactically broken YAML.
    rules_file.write_text(":::\n  - [unclosed", encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger="wishenka.items"):
        reloaded = MarketplaceRegistry.reload_if_changed()

    assert reloaded is False
    error_records = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert error_records
    assert any(
        getattr(r, "event", None) == "marketplace_rules_reload_failed"
        and getattr(r, "rules_path", None) == str(rules_file)
        for r in error_records
    )
    assert MarketplaceRegistry.derive_store_name("https://kazanexpress.ru/item/1") == "KazanExpress"
    assert (
        clean_url("https://kazanexpress.ru/item/1?custom_track=1&keep=3")
        == "https://kazanexpress.ru/item/1?keep=3"
    )


def test_missing_rules_file_falls_back_to_defaults(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Missing config file falls back to built-in default marketplace and tracking rules."""
    missing_file = tmp_path / "nonexistent.yaml"

    with caplog.at_level(logging.ERROR, logger="wishenka.items"):
        loaded = MarketplaceRegistry.configure(missing_file)

    assert loaded is False
    assert any(
        r.levelno >= logging.ERROR
        and getattr(r, "event", None) == "marketplace_rules_load_failed"
        and getattr(r, "error_type", None) == "FileNotFoundError"
        for r in caplog.records
    )
    assert MarketplaceRegistry.derive_store_name("https://www.ozon.ru/product/1") == "Ozon"
    assert MarketplaceRegistry.derive_store_name("https://wb.ru/catalog/1") == "Wildberries"
    assert (
        MarketplaceRegistry.derive_store_name("https://market.yandex.ru/product/1")
        == "Яндекс Маркет"
    )
    assert MarketplaceRegistry.derive_store_name("https://www.avito.ru/items/1") == "Авито"
    assert MarketplaceRegistry.derive_store_name("https://megamarket.ru/catalog/1") == "Мегамаркет"
    assert (
        clean_url("https://ozon.ru/product/1?utm_source=tg&clid=123&from=share_ios&keep=1")
        == "https://ozon.ru/product/1?keep=1"
    )


def test_parser_derive_store_name_uses_configured_rules_before_known_stores(
    tmp_path: Path,
) -> None:
    """Configured marketplace rules override KNOWN_STORES while keeping fallback."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
marketplaces:
  - name: "Ozon Custom"
    domains:
      - "ozon.ru"
""".strip(),
        encoding="utf-8",
    )

    assert MarketplaceRegistry.configure(rules_file) is True
    assert derive_store_name("https://www.ozon.ru/product/1") == "Ozon Custom"
    assert derive_store_name("https://www.lamoda.ru/p/1") == "Lamoda"


def test_tracking_value_rules_exact_and_prefix_and_validation_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Value rules support exact/prefix matching and schema errors preserve previous state."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
tracking:
  prefixes: []
  keys: []
  value_rules:
    - key: "ref"
      match: "exact"
      values:
        - "app"
    - key: "source"
      match: "prefix"
      values:
        - "promo_"
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
""".strip(),
        encoding="utf-8",
    )

    assert MarketplaceRegistry.configure(rules_file) is True
    assert (
        clean_url("https://ozon.ru/item/1?ref=app&ref=keep&source=promo_tg&source=direct")
        == "https://ozon.ru/item/1?ref=keep&source=direct"
    )

    # Write schema-invalid YAML (unsupported version).
    rules_file.write_text("version: 99\nmarketplaces: []\n", encoding="utf-8")
    with caplog.at_level(logging.ERROR, logger="wishenka.items"):
        assert MarketplaceRegistry.reload() is False
    assert any(
        r.levelno >= logging.ERROR
        and getattr(r, "event", None) == "marketplace_rules_reload_failed"
        and getattr(r, "error_type", None) == "ValidationError"
        for r in caplog.records
    )
    assert clean_url("https://ozon.ru/item/1?ref=app&ref=keep") == "https://ozon.ru/item/1?ref=keep"


def test_programmatic_register_preserved_across_reload(tmp_path: Path) -> None:
    """Programmatically registered rules survive file reloads."""

    class CustomShopRule(BaseMarketplaceRule):
        domains: tuple[str, ...] = ("customshop.example",)
        store_name: str = "CustomShop"

    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text("version: 1\nmarketplaces: []\n", encoding="utf-8")

    assert MarketplaceRegistry.configure(rules_file) is True
    MarketplaceRegistry.register(CustomShopRule())
    assert MarketplaceRegistry.derive_store_name("https://customshop.example/p/1") == "CustomShop"

    rules_file.write_text(
        """
version: 1
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
""".strip(),
        encoding="utf-8",
    )
    assert MarketplaceRegistry.reload() is True
    assert MarketplaceRegistry.derive_store_name("https://customshop.example/p/1") == "CustomShop"
    assert MarketplaceRegistry.derive_store_name("https://ozon.ru/p/1") == "Ozon"


async def test_watch_marketplace_rules_hot_reloads_in_background(tmp_path: Path) -> None:
    """Background watcher polls rules file and applies updates without restart."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
""".strip(),
        encoding="utf-8",
    )

    assert MarketplaceRegistry.configure(rules_file) is True
    assert MarketplaceRegistry.derive_store_name("https://wb.ru/item/1") is None

    task = asyncio.create_task(watch_marketplace_rules(0.02))
    try:
        rules_file.write_text(
            """
version: 1
marketplaces:
  - name: "Wildberries"
    domains:
      - "wb.ru"
""".strip(),
            encoding="utf-8",
        )
        deadline = asyncio.get_running_loop().time() + 2.0
        while asyncio.get_running_loop().time() < deadline:
            if MarketplaceRegistry.derive_store_name("https://wb.ru/item/1") == "Wildberries":
                break
            await asyncio.sleep(0.02)
        assert MarketplaceRegistry.derive_store_name("https://wb.ru/item/1") == "Wildberries"
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


def test_rules_load_and_reload_emit_structured_info_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Initial load and hot-reload emit structured INFO events with counts."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        """
version: 1
tracking:
  prefixes:
    - "utm_"
  keys:
    - "clid"
  value_rules:
    - key: "from"
      match: "contains"
      values:
        - "share"
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
""".strip(),
        encoding="utf-8",
    )

    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        assert MarketplaceRegistry.configure(rules_file) is True
        rules_file.write_text(
            """
version: 1
tracking:
  prefixes:
    - "utm_"
    - "ad_"
  keys:
    - "clid"
  value_rules: []
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
  - name: "Wildberries"
    domains:
      - "wb.ru"
""".strip(),
            encoding="utf-8",
        )
        assert MarketplaceRegistry.reload_if_changed() is True

    loaded_events = [
        r for r in caplog.records if getattr(r, "event", None) == "marketplace_rules_loaded"
    ]
    reloaded_events = [
        r for r in caplog.records if getattr(r, "event", None) == "marketplace_rules_reloaded"
    ]
    assert len(loaded_events) == 1
    assert getattr(loaded_events[0], "marketplaces_count", None) == 1
    assert getattr(loaded_events[0], "tracking_value_rules_count", None) == 1
    assert len(reloaded_events) == 1
    assert getattr(reloaded_events[0], "marketplaces_count", None) == 2
    assert getattr(reloaded_events[0], "tracking_prefixes_count", None) == 2
    assert getattr(reloaded_events[0], "tracking_keys_count", None) == 1
    assert getattr(reloaded_events[0], "tracking_value_rules_count", None) == 0


async def test_watch_marketplace_rules_logs_error_and_stop(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Watcher logs structured error on unexpected exception and info on stop."""
    failed_once = asyncio.Event()

    def _boom() -> bool:
        failed_once.set()
        raise RuntimeError("disk io failure")

    monkeypatch.setattr(MarketplaceRegistry, "reload_if_changed", staticmethod(_boom))

    with caplog.at_level(logging.INFO, logger="wishenka.web"):
        task = asyncio.create_task(watch_marketplace_rules(0.01))
        try:
            await asyncio.wait_for(failed_once.wait(), timeout=1.0)
            await asyncio.sleep(0.01)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    assert any(
        r.levelno >= logging.ERROR
        and getattr(r, "event", None) == "marketplace_rules_watcher_error"
        and getattr(r, "error_type", None) == "RuntimeError"
        for r in caplog.records
    )
    assert any(
        r.levelno == logging.INFO
        and getattr(r, "event", None) == "marketplace_rules_watcher_stopped"
        for r in caplog.records
    )


def test_lifespan_logs_marketplace_rules_watcher_lifecycle(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """FastAPI lifespan logs watcher startup/shutdown and disabled states."""
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text("version: 1\nmarketplaces: []\n", encoding="utf-8")
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"

    enabled_settings = Settings(
        database_url=db_url,
        background_cleanup_enabled=False,
        receipt_notice_worker_enabled=False,
        marketplace_rules_path=str(rules_file),
        marketplace_rules_hot_reload_enabled=True,
        marketplace_rules_reload_interval_seconds=60.0,
    )
    with (
        caplog.at_level(logging.INFO, logger="wishenka.web"),
        TestClient(create_app(enabled_settings)),
    ):
        pass

    events = [getattr(r, "event", None) for r in caplog.records]
    assert "marketplace_rules_watcher_started" in events
    assert "marketplace_rules_watcher_stopped" in events

    caplog.clear()
    disabled_settings = Settings(
        database_url=db_url,
        background_cleanup_enabled=False,
        receipt_notice_worker_enabled=False,
        marketplace_rules_path=str(rules_file),
        marketplace_rules_hot_reload_enabled=False,
    )
    with (
        caplog.at_level(logging.INFO, logger="wishenka.web"),
        TestClient(create_app(disabled_settings)),
    ):
        pass

    disabled_events = [getattr(r, "event", None) for r in caplog.records]
    assert "marketplace_rules_watcher_disabled" in disabled_events
    assert "marketplace_rules_watcher_started" not in disabled_events
