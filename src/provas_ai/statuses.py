from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


DEFAULT_STATUS_CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "review_statuses.json"


@lru_cache(maxsize=1)
def status_catalog() -> dict[str, Any]:
    try:
        return json.loads(DEFAULT_STATUS_CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"statuses": {}, "criticalIssuePrefixes": []}


def status_config(status: str) -> dict[str, Any]:
    statuses = status_catalog().get("statuses") or {}
    item = statuses.get(str(status or "").strip())
    return item if isinstance(item, dict) else {}


def known_status(status: str) -> bool:
    return bool(status_config(status))


def status_values(*, question_status: bool | None = None, review_status: bool | None = None) -> set[str]:
    values: set[str] = set()
    statuses = status_catalog().get("statuses") or {}
    if not isinstance(statuses, dict):
        return values
    for status, config in statuses.items():
        if not isinstance(config, dict):
            continue
        if question_status is not None and bool(config.get("questionStatus")) != question_status:
            continue
        if review_status is not None and bool(config.get("reviewStatus")) != review_status:
            continue
        values.add(str(status))
    return values


def is_ready_for_export(status: str) -> bool:
    return bool(status_config(status).get("readyForExport"))


def is_critical_status(status: str) -> bool:
    return bool(status_config(status).get("critical"))


def critical_issue_prefixes() -> tuple[str, ...]:
    prefixes = status_catalog().get("criticalIssuePrefixes") or []
    return tuple(str(item) for item in prefixes if str(item or "").strip())
