"""Automated failing repro for WISHENKA-465: shared marketplace rule helpers.

Verifies:
1. Single-pass URL and query parsing in AliExpressRule, TemuRule, and MiraviaRule clean_url().
2. Shared BaseMarketplaceRule contract (exact_domain_match, allowed_hosts, inherited
   matches/matches_host, and protected helper methods).
3. Behavioral and observability log parity across AmazonEsRule, AliExpressRule, TemuRule,
   and MiraviaRule.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qsl as real_parse_qsl
from urllib.parse import urlparse as real_urlparse
from urllib.parse import urlsplit as real_urlsplit

import pytest

from wishenka.items import marketplaces as marketplaces_module
from wishenka.items.marketplaces import (
    AliExpressRule,
    AmazonEsRule,
    BaseMarketplaceRule,
    MiraviaRule,
    TemuRule,
)

pytestmark = pytest.mark.timeout(15)


@pytest.mark.parametrize(
    ("rule_factory", "url"),
    [
        (
            AliExpressRule,
            "https://www.aliexpress.com/item/1005005123456789.html?sku_id=12000032123456&spm=a2g0o",
        ),
        (
            TemuRule,
            "https://www.temu.com/fr/some-product-g-601099512345678.html?sku_id=17592186044416&utm_source=x",
        ),
        (
            TemuRule,
            "https://www.temu.com/goods.html?goods_id=601099512345678&sku_id=17592186044416&utm_source=x",
        ),
        (
            MiraviaRule,
            "https://www.miravia.es/p/widget-i123456789-s987654.html?foo=1&utm_source=x",
        ),
    ],
)
def test_clean_url_parses_url_and_query_at_most_once(
    monkeypatch: pytest.MonkeyPatch,
    rule_factory: Callable[[], BaseMarketplaceRule],
    url: str,
) -> None:
    """clean_url() must parse the URL and query string at most once per call."""
    counts = {"urlsplit": 0, "urlparse": 0, "parse_qsl": 0}

    def counted_urlsplit(*args: Any, **kwargs: Any) -> Any:
        counts["urlsplit"] += 1
        return real_urlsplit(*args, **kwargs)

    def counted_urlparse(*args: Any, **kwargs: Any) -> Any:
        counts["urlparse"] += 1
        return real_urlparse(*args, **kwargs)

    def counted_parse_qsl(*args: Any, **kwargs: Any) -> Any:
        counts["parse_qsl"] += 1
        return real_parse_qsl(*args, **kwargs)

    monkeypatch.setattr(marketplaces_module, "urlsplit", counted_urlsplit)
    monkeypatch.setattr(marketplaces_module, "urlparse", counted_urlparse)
    monkeypatch.setattr(marketplaces_module, "parse_qsl", counted_parse_qsl)

    rule = rule_factory()
    rule.clean_url(url)

    total_url_parses = counts["urlsplit"] + counts["urlparse"]
    assert total_url_parses <= 1, (
        f"{type(rule).__name__}.clean_url parsed URL {total_url_parses} times: {counts}"
    )
    assert counts["parse_qsl"] <= 1, (
        f"{type(rule).__name__}.clean_url parsed query {counts['parse_qsl']} times: {counts}"
    )


def test_base_marketplace_rule_exposes_shared_helpers() -> None:
    """BaseMarketplaceRule must provide shared declarative flags and protected helpers."""
    assert BaseMarketplaceRule.exact_domain_match is False
    assert BaseMarketplaceRule.allowed_hosts is None
    assert callable(getattr(BaseMarketplaceRule, "_parse_allowed_url", None))
    assert callable(getattr(BaseMarketplaceRule, "_filter_variant_params", None))
    assert callable(getattr(BaseMarketplaceRule, "_log_url_cleaned", None))


@pytest.mark.parametrize(
    ("rule_cls", "expected_hosts", "rejected_subdomain"),
    [
        (
            AmazonEsRule,
            frozenset({"amazon.es", "www.amazon.es"}),
            "smile.amazon.es",
        ),
        (
            AliExpressRule,
            frozenset(
                {
                    "aliexpress.com",
                    "www.aliexpress.com",
                    "ru.aliexpress.com",
                    "aliexpress.ru",
                    "www.aliexpress.ru",
                }
            ),
            "m.aliexpress.com",
        ),
        (
            TemuRule,
            frozenset({"temu.com", "www.temu.com"}),
            "m.temu.com",
        ),
        (
            MiraviaRule,
            frozenset({"miravia.es", "www.miravia.es"}),
            "m.miravia.es",
        ),
    ],
)
def test_rules_inherit_matches_and_matches_host_from_base(
    rule_cls: type[BaseMarketplaceRule],
    expected_hosts: frozenset[str],
    rejected_subdomain: str,
) -> None:
    """Concrete rules must configure BaseMarketplaceRule rather than overriding matches."""
    assert rule_cls.matches is BaseMarketplaceRule.matches
    assert rule_cls.matches_host is BaseMarketplaceRule.matches_host
    assert rule_cls.exact_domain_match is True
    assert rule_cls.allowed_hosts == expected_hosts

    rule = rule_cls()
    for host in expected_hosts:
        assert rule.matches(host) is True
        assert rule.matches_host(host) is True
    assert rule.matches(rejected_subdomain) is False
    assert rule.matches_host(rejected_subdomain) is False


@pytest.mark.parametrize(
    ("rule_factory", "raw_url", "expected_url", "expected_domain", "expected_removed"),
    [
        (
            AmazonEsRule,
            "https://amazon.es/Some-Product/dp/B08N5WRWNW?psc=1&th=1&th=2&utm_source=x&ref=y",
            "https://www.amazon.es/dp/B08N5WRWNW?th=1&psc=1",
            "amazon.es",
            ["utm_source", "ref"],
        ),
        (
            AliExpressRule,
            "https://ru.aliexpress.com/item/1005005123456789.html?skuId=bad&sku_id=12000032123456&sku_id=999&spm=a2g0o",
            "https://www.aliexpress.com/item/1005005123456789.html?sku_id=12000032123456",
            "aliexpress",
            ["skuId", "sku_id", "spm"],
        ),
        (
            TemuRule,
            "https://temu.com/fr/some-product-g-601099512345678.html?skuId=17592186044416&utm_medium=social",
            "https://www.temu.com/some-product-g-601099512345678.html?sku_id=17592186044416",
            "temu",
            ["utm_medium"],
        ),
        (
            TemuRule,
            "https://www.temu.com/goods.html?goods_id=601099512345678&sku_id=17592186044416&goods_id=601099512345678&_x_sessn_id=abc",
            "https://www.temu.com/goods.html?goods_id=601099512345678&sku_id=17592186044416",
            "temu",
            ["goods_id", "_x_sessn_id"],
        ),
        (
            MiraviaRule,
            "https://www.miravia.es/p/widget-i123456789-s987654.html?foo=1&utm_source=x&fbclid=y",
            "https://www.miravia.es/p/widget-i123456789-s987654.html?foo=1",
            "miravia",
            ["utm_source", "fbclid"],
        ),
    ],
)
def test_canonicalization_and_observability_log_parity(
    caplog: pytest.LogCaptureFixture,
    rule_factory: Callable[[], BaseMarketplaceRule],
    raw_url: str,
    expected_url: str,
    expected_domain: str,
    expected_removed: list[str],
) -> None:
    """Canonicalization output and marketplace_url_cleaned log fields must match exactly."""
    rule = rule_factory()
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        cleaned = rule.clean_url(raw_url)

    assert cleaned == expected_url
    cleaned_records = [
        r for r in caplog.records if getattr(r, "event", None) == "marketplace_url_cleaned"
    ]
    assert len(cleaned_records) == 1
    record = cleaned_records[0]
    assert getattr(record, "url_domain", None) == expected_domain
    assert getattr(record, "removed_params_count", None) == len(expected_removed)
    assert getattr(record, "removed_keys", None) == expected_removed
