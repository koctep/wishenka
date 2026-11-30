"""Configurable marketplace rules, validation schemas, and hot-reload manager."""

import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

logger = logging.getLogger("wishenka.items")

DEFAULT_TRACKING_PREFIXES: tuple[str, ...] = ("utm_",)
DEFAULT_TRACKING_KEYS: tuple[str, ...] = (
    "targeturl",
    "clid",
    "src",
    "promo",
    "track",
    "_ref",
    "ref",
    "fbclid",
    "gclid",
    "yclid",
    "dclid",
    "sub_id",
    "_bqv_",
)


def _normalize_non_empty_tokens(
    values: tuple[str, ...] | list[str],
    *,
    field_name: str,
    strip_www: bool = False,
) -> tuple[str, ...]:
    """Normalize string tokens to lowercase, deduplicate, and reject blanks."""
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values:
        token = raw.strip().lower()
        if strip_www and token.startswith("www."):
            token = token[4:]
        if not token or any(ch.isspace() for ch in token):
            raise ValueError(f"{field_name} entries must be non-empty without whitespace")
        if token not in seen:
            seen.add(token)
            normalized.append(token)
    return tuple(normalized)


class TrackingValueRuleConfig(BaseModel):
    """Rule matching a query parameter key and value pattern."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    match: Literal["exact", "prefix", "contains"] = "contains"
    values: tuple[str, ...]

    @field_validator("key")
    @classmethod
    def _normalize_key(cls, value: str) -> str:
        """Normalize parameter key to lowercase and reject blank values."""
        normalized = value.strip().lower()
        if not normalized:
            raise ValueError("tracking value_rule key must not be empty")
        return normalized

    @field_validator("values")
    @classmethod
    def _normalize_values(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize match values and require at least one non-empty value."""
        normalized = _normalize_non_empty_tokens(value, field_name="value_rule.values")
        if not normalized:
            raise ValueError("tracking value_rule values must not be empty")
        return normalized

    def matches(self, key_lower: str, val_lower: str) -> bool:
        """Return True if the lowercased query key/value pair matches this rule."""
        if key_lower != self.key:
            return False
        if self.match == "exact":
            return val_lower in self.values
        if self.match == "prefix":
            return any(val_lower.startswith(pattern) for pattern in self.values)
        return any(pattern in val_lower for pattern in self.values)


DEFAULT_TRACKING_VALUE_RULES: tuple[TrackingValueRuleConfig, ...] = (
    TrackingValueRuleConfig(key="from", match="contains", values=("share",)),
)


class TrackingConfig(BaseModel):
    """Configuration for query tracking parameter removal."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    prefixes: tuple[str, ...] = DEFAULT_TRACKING_PREFIXES
    keys: tuple[str, ...] = DEFAULT_TRACKING_KEYS
    value_rules: tuple[TrackingValueRuleConfig, ...] = DEFAULT_TRACKING_VALUE_RULES

    @field_validator("prefixes")
    @classmethod
    def _normalize_prefixes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize tracking query prefixes."""
        return _normalize_non_empty_tokens(value, field_name="tracking.prefixes")

    @field_validator("keys")
    @classmethod
    def _normalize_keys(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize tracking query keys."""
        return _normalize_non_empty_tokens(value, field_name="tracking.keys")


class MarketplaceRuleConfig(BaseModel):
    """Configuration entry for a single marketplace."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    domains: tuple[str, ...]
    icon_url: str | None = None

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        """Strip store name and reject empty values."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("marketplace name must not be empty")
        return normalized

    @field_validator("domains")
    @classmethod
    def _normalize_domains(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """Normalize marketplace domains and require at least one domain."""
        normalized = _normalize_non_empty_tokens(
            value, field_name="marketplace.domains", strip_www=True
        )
        if not normalized:
            raise ValueError("marketplace domains must not be empty")
        return normalized

    @field_validator("icon_url")
    @classmethod
    def _normalize_icon_url(cls, value: str | None) -> str | None:
        """Normalize optional icon URL."""
        if value is None:
            return None
        stripped = value.strip()
        return stripped if stripped else None


DEFAULT_MARKETPLACE_CONFIGS: tuple[MarketplaceRuleConfig, ...] = (
    MarketplaceRuleConfig(name="Ozon", domains=("ozon.ru", "ozon.by", "ozon.kz")),
    MarketplaceRuleConfig(name="Wildberries", domains=("wildberries.ru", "wb.ru")),
    MarketplaceRuleConfig(name="Яндекс Маркет", domains=("market.yandex.ru", "yandex.ru")),
    MarketplaceRuleConfig(name="Авито", domains=("avito.ru", "m.avito.ru", "avito.st")),
    MarketplaceRuleConfig(name="Мегамаркет", domains=("megamarket.ru", "sbermegamarket.ru")),
)


class MarketplaceRulesFileConfig(BaseModel):
    """Root schema for external marketplace and tracking rules configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1] = 1
    tracking: TrackingConfig = Field(default_factory=TrackingConfig)
    marketplaces: tuple[MarketplaceRuleConfig, ...] = Field(
        default_factory=lambda: DEFAULT_MARKETPLACE_CONFIGS
    )


@dataclass(frozen=True)
class MarketplaceRulesSnapshot:
    """Immutable active rules snapshot for lock-free reads."""

    tracking_prefixes: tuple[str, ...]
    tracking_keys: frozenset[str]
    tracking_value_rules: tuple[TrackingValueRuleConfig, ...]
    rules: tuple[Any, ...]
    source: str = "default"


def load_rules_config_from_file(path: Path) -> MarketplaceRulesFileConfig:
    """Read and validate marketplace rules configuration from YAML or JSON."""
    raw_text = path.read_text(encoding="utf-8")
    data = json.loads(raw_text) if path.suffix.lower() == ".json" else yaml.safe_load(raw_text)

    if data is None:
        raise ValueError("Rules configuration file is empty")
    if not isinstance(data, dict):
        raise ValueError("Rules configuration root must be a mapping")
    return MarketplaceRulesFileConfig.model_validate(data)


def _stat_signature(stat_result: Any) -> tuple[int, int, int]:
    """Extract comparable file identity and modification signature."""
    return (
        int(stat_result.st_mtime_ns),
        int(stat_result.st_size),
        int(stat_result.st_ino),
    )


class MarketplaceRulesManager:
    """Manages active marketplace rules with atomic snapshot swap and hot-reloading."""

    def __init__(
        self,
        *,
        default_snapshot: MarketplaceRulesSnapshot,
        rule_factory: Callable[[MarketplaceRuleConfig], Any],
    ) -> None:
        self._default_snapshot = default_snapshot
        self._rule_factory = rule_factory
        self._snapshot: MarketplaceRulesSnapshot = default_snapshot
        self._base_rules: tuple[Any, ...] = default_snapshot.rules
        self._extra_rules: list[Any] = []
        self._path: Path | None = None
        self._last_stat: tuple[int, int, int] | None = None
        self._last_failed_stat: tuple[int, int, int] | None = None
        self._write_lock = threading.Lock()

    def get_snapshot(self) -> MarketplaceRulesSnapshot:
        """Return the current active rules snapshot without locking."""
        return self._snapshot

    def register_extra_rule(self, rule: Any) -> None:
        """Register an in-process rule and publish an updated snapshot atomically."""
        with self._write_lock:
            self._extra_rules.append(rule)
            current = self._snapshot
            self._snapshot = MarketplaceRulesSnapshot(
                tracking_prefixes=current.tracking_prefixes,
                tracking_keys=current.tracking_keys,
                tracking_value_rules=current.tracking_value_rules,
                rules=(*self._base_rules, *self._extra_rules),
                source=current.source,
            )

    def configure(self, path: str | Path | None) -> bool:
        """Configure the external rules file path and perform initial load."""
        with self._write_lock:
            if path is None or not str(path).strip():
                self._path = None
                self._last_stat = None
                self._last_failed_stat = None
                self._apply_snapshot_locked(self._default_snapshot, source="default")
                return False

            resolved = Path(path)
            self._path = resolved
            self._last_stat = None
            self._last_failed_stat = None
            return self._load_and_apply_locked(resolved, is_reload=False)

    def reload_if_changed(self) -> bool:
        """Reload the configured rules file if its stat signature changed."""
        with self._write_lock:
            if self._path is None:
                return False
            try:
                stat_sig = _stat_signature(self._path.stat())
            except OSError as exc:
                logger.error(
                    "Failed to stat marketplace rules file %s: %s",
                    self._path,
                    exc,
                    extra={
                        "event": "marketplace_rules_reload_failed",
                        "rules_path": str(self._path),
                        "error_type": type(exc).__name__,
                    },
                )
                return False

            if stat_sig == self._last_stat or stat_sig == self._last_failed_stat:
                return False

            return self._load_and_apply_locked(self._path, is_reload=True, stat_sig=stat_sig)

    def reload(self) -> bool:
        """Force reload of the configured rules file."""
        with self._write_lock:
            if self._path is None:
                return False
            return self._load_and_apply_locked(self._path, is_reload=True)

    def reset_to_defaults(self) -> None:
        """Reset manager state back to built-in default rules."""
        with self._write_lock:
            self._path = None
            self._last_stat = None
            self._last_failed_stat = None
            self._extra_rules.clear()
            self._base_rules = self._default_snapshot.rules
            self._snapshot = self._default_snapshot

    def _apply_snapshot_locked(self, snapshot: MarketplaceRulesSnapshot, *, source: str) -> None:
        """Publish a new snapshot while preserving programmatically registered rules."""
        self._base_rules = snapshot.rules
        self._snapshot = MarketplaceRulesSnapshot(
            tracking_prefixes=snapshot.tracking_prefixes,
            tracking_keys=snapshot.tracking_keys,
            tracking_value_rules=snapshot.tracking_value_rules,
            rules=(*snapshot.rules, *self._extra_rules),
            source=source,
        )

    def _load_and_apply_locked(
        self,
        path: Path,
        *,
        is_reload: bool,
        stat_sig: tuple[int, int, int] | None = None,
    ) -> bool:
        """Load, validate, and atomically swap the active rules snapshot."""
        event_ok = "marketplace_rules_reloaded" if is_reload else "marketplace_rules_loaded"
        event_err = (
            "marketplace_rules_reload_failed" if is_reload else "marketplace_rules_load_failed"
        )
        try:
            if stat_sig is None:
                stat_sig = _stat_signature(path.stat())
            config = load_rules_config_from_file(path)
            rules = tuple(self._rule_factory(item) for item in config.marketplaces)
            new_snapshot = MarketplaceRulesSnapshot(
                tracking_prefixes=config.tracking.prefixes,
                tracking_keys=frozenset(config.tracking.keys),
                tracking_value_rules=config.tracking.value_rules,
                rules=rules,
                source=str(path),
            )
            self._apply_snapshot_locked(new_snapshot, source=str(path))
            self._last_stat = stat_sig
            self._last_failed_stat = None
            logger.info(
                "Marketplace rules %s from %s (%d marketplaces, %d prefixes, %d keys)",
                "reloaded" if is_reload else "loaded",
                path,
                len(config.marketplaces),
                len(config.tracking.prefixes),
                len(config.tracking.keys),
                extra={
                    "event": event_ok,
                    "rules_path": str(path),
                    "marketplaces_count": len(config.marketplaces),
                    "tracking_prefixes_count": len(config.tracking.prefixes),
                    "tracking_keys_count": len(config.tracking.keys),
                    "tracking_value_rules_count": len(config.tracking.value_rules),
                },
            )
            return True
        except (OSError, yaml.YAMLError, json.JSONDecodeError, ValueError, ValidationError) as exc:
            if stat_sig is not None:
                self._last_failed_stat = stat_sig
            logger.error(
                "Failed to %s marketplace rules from %s: %s",
                "reload" if is_reload else "load",
                path,
                exc,
                extra={
                    "event": event_err,
                    "rules_path": str(path),
                    "error_type": type(exc).__name__,
                },
            )
            return False


__all__ = [
    "DEFAULT_MARKETPLACE_CONFIGS",
    "DEFAULT_TRACKING_KEYS",
    "DEFAULT_TRACKING_PREFIXES",
    "DEFAULT_TRACKING_VALUE_RULES",
    "MarketplaceRuleConfig",
    "MarketplaceRulesFileConfig",
    "MarketplaceRulesManager",
    "MarketplaceRulesSnapshot",
    "TrackingConfig",
    "TrackingValueRuleConfig",
    "load_rules_config_from_file",
]
