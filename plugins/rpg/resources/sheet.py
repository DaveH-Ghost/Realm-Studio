"""Read/write agent resources (current/max pools) from private_data JSON."""

from __future__ import annotations

import json
import sys
from typing import Any

state = sys.modules["studio_plugin_rpg.resources.state"]


def parse_private_dict(text: str) -> tuple[dict[str, Any] | None, str | None]:
    cleaned = (text or "").strip()
    if not cleaned:
        return {}, None
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None, "Agent private_data must be JSON to use resources."
    if not isinstance(data, dict):
        return None, "Agent private_data JSON must be an object."
    return data, None


def _as_int(raw: Any, default: int | None = None) -> int | None:
    if raw is None:
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def normalize_threshold(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    tid = str(raw.get("id") or "").strip()
    text = str(raw.get("text") or "").strip()
    when = str(raw.get("when") or "").strip().lower()
    if not tid or not text or when not in ("below", "above"):
        return None
    at = _as_int(raw.get("at"))
    if at is None:
        return None
    unit = str(raw.get("unit") or "value").strip().lower()
    if unit not in ("value", "percent"):
        unit = "value"
    targets = str(raw.get("targets") or "self").strip().lower()
    if targets not in ("self", "area"):
        targets = "self"
    return {
        "id": tid,
        "when": when,
        "at": at,
        "unit": unit,
        "text": text,
        "targets": targets,
    }


def normalize_resource(raw: Any) -> dict[str, Any] | None:
    """Return ``{current, max, thresholds}`` or None if unusable."""
    if not isinstance(raw, dict):
        return None
    max_val = _as_int(raw.get("max"))
    if max_val is None or max_val < 0:
        return None
    current = _as_int(raw.get("current"), default=max_val)
    if current is None:
        current = max_val
    current = max(0, min(int(current), int(max_val)))
    thresholds: list[dict[str, Any]] = []
    raw_thresholds = raw.get("thresholds")
    if isinstance(raw_thresholds, list):
        for item in raw_thresholds:
            normalized = normalize_threshold(item)
            if normalized is not None:
                thresholds.append(normalized)
    return {
        "current": current,
        "max": int(max_val),
        "thresholds": thresholds,
    }


def get_resources(agent) -> dict[str, Any]:
    """
    Return normalized resources map.

    Shape: ``{"resources": {name: {current, max, thresholds}}, "parse_error": ...}``
    """
    blob, err = parse_private_dict(getattr(agent, "private_data", "") or "")
    if err or blob is None:
        return {"resources": {}, "parse_error": err, "initialized": False}
    raw = blob.get(state.PRIVATE_KEY)
    if not isinstance(raw, dict):
        return {"resources": {}, "parse_error": None, "initialized": False}
    resources: dict[str, dict[str, Any]] = {}
    for key, value in raw.items():
        name = str(key).strip()
        if not name:
            continue
        normalized = normalize_resource(value)
        if normalized is not None:
            resources[name] = normalized
    return {
        "resources": resources,
        "parse_error": None,
        "initialized": bool(resources) or isinstance(raw, dict),
    }


def get_resource(agent, name: str) -> dict[str, Any] | None:
    cleaned = str(name or "").strip()
    if not cleaned:
        return None
    data = get_resources(agent)
    return data["resources"].get(cleaned)


def write_resources(
    session,
    agent,
    resources: dict[str, dict[str, Any]],
) -> str | None:
    """Replace the full resources_plugin block. Preserves other private_data keys."""
    blob, err = parse_private_dict(getattr(agent, "private_data", "") or "")
    if err:
        return err
    assert blob is not None
    out: dict[str, Any] = {}
    for key, value in resources.items():
        name = str(key).strip()
        if not name:
            continue
        normalized = normalize_resource(value)
        if normalized is None:
            continue
        entry: dict[str, Any] = {
            "current": normalized["current"],
            "max": normalized["max"],
        }
        if normalized["thresholds"]:
            entry["thresholds"] = list(normalized["thresholds"])
        out[name] = entry
    blob[state.PRIVATE_KEY] = out
    result = session.set_entity_private_data(
        agent.id,
        json.dumps(blob, indent=2, sort_keys=True),
    )
    if not result.ok:
        return result.message
    return None


def set_resource(
    session,
    agent,
    name: str,
    *,
    current: int,
    max_value: int,
    thresholds: list[dict[str, Any]] | None = None,
) -> str | None:
    """Create or overwrite one named resource; keep other resources and thresholds if omitted."""
    cleaned = str(name or "").strip()
    if not cleaned:
        return "Resource name is required."
    if max_value < 0:
        return "Resource max cannot be negative."
    data = get_resources(agent)
    if data.get("parse_error"):
        return str(data["parse_error"])
    resources = dict(data["resources"])
    existing = resources.get(cleaned) or {}
    entry = {
        "current": int(current),
        "max": int(max_value),
        "thresholds": (
            list(thresholds)
            if thresholds is not None
            else list(existing.get("thresholds") or [])
        ),
    }
    resources[cleaned] = entry
    return write_resources(session, agent, resources)


def adjust_resource(
    session,
    agent,
    name: str,
    amount: int,
) -> tuple[dict[str, Any] | None, str | None]:
    """
    Add *amount* to current (clamped). Returns ``(before_after, error)``.

    ``before_after`` is ``{"name", "before", "after", "max", "resource"}`` on success.
    """
    cleaned = str(name or "").strip()
    if not cleaned:
        return None, "Resource name is required."
    data = get_resources(agent)
    if data.get("parse_error"):
        return None, str(data["parse_error"])
    resource = data["resources"].get(cleaned)
    if resource is None:
        return None, f"Resource {cleaned!r} is not defined on {agent.name}."
    before = int(resource["current"])
    after = max(0, min(before + int(amount), int(resource["max"])))
    resources = dict(data["resources"])
    updated = dict(resource)
    updated["current"] = after
    resources[cleaned] = updated
    err = write_resources(session, agent, resources)
    if err:
        return None, err
    return {
        "name": cleaned,
        "before": before,
        "after": after,
        "max": int(resource["max"]),
        "resource": updated,
    }, None
