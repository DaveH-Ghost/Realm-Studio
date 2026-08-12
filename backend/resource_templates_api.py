"""Resource template library on disk (named pools + thresholds)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_STUDIO_DIR = Path(__file__).resolve().parent.parent
RESOURCE_TEMPLATES_DIR = _STUDIO_DIR / "resource_templates"
_FILENAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*\.json$")


def _ensure_templates_dir() -> Path:
    RESOURCE_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    return RESOURCE_TEMPLATES_DIR


def _sanitize_filename(name: str) -> str:
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", (name or "").strip()).strip("-._")
    if not stem:
        stem = "resource"
    if not stem.lower().endswith(".json"):
        stem = f"{stem}.json"
    return stem


def _template_path(filename: str) -> Path:
    cleaned = _sanitize_filename(filename)
    if not _FILENAME_RE.match(cleaned):
        raise ValueError("Invalid template filename.")
    path = (_ensure_templates_dir() / cleaned).resolve()
    root = _ensure_templates_dir().resolve()
    if path.parent != root:
        raise ValueError("Invalid template path.")
    return path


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


def validate_resource_template(data: dict[str, Any]) -> str | None:
    if not isinstance(data, dict):
        return "Resource template must be a JSON object."
    kind = str(data.get("kind") or "resource").strip().lower()
    if kind and kind != "resource":
        return f"Resource template kind must be 'resource' (got {kind!r})."
    resource = str(data.get("resource") or data.get("id") or "").strip()
    if not resource:
        return "Resource template requires 'resource' (pool name)."
    max_value = _as_int(data.get("max"))
    if max_value is None or max_value < 0:
        return "Resource template requires non-negative integer 'max'."
    current = _as_int(data.get("current"), default=max_value)
    if current is None:
        return "Resource template 'current' must be an integer."
    if isinstance(data.get("thresholds"), list):
        for i, item in enumerate(data["thresholds"]):
            if normalize_threshold(item) is None:
                return f"Resource template thresholds[{i}] is invalid."
    elif data.get("thresholds") is not None:
        return "Resource template 'thresholds' must be a list."
    return None


def normalize_resource_template(data: dict[str, Any]) -> dict[str, Any]:
    """Return a canonical template dict (raises ValueError if invalid)."""
    err = validate_resource_template(data)
    if err:
        raise ValueError(err)
    resource = str(data.get("resource") or data.get("id") or "").strip()
    max_value = int(data["max"])
    current = _as_int(data.get("current"), default=max_value)
    assert current is not None
    current = max(0, min(int(current), max_value))
    display = str(data.get("name") or resource).strip() or resource
    thresholds: list[dict[str, Any]] = []
    for item in data.get("thresholds") or []:
        normalized = normalize_threshold(item)
        if normalized is not None:
            thresholds.append(normalized)
    out: dict[str, Any] = {
        "kind": "resource",
        "resource": resource,
        "name": display,
        "current": current,
        "max": max_value,
    }
    if thresholds:
        out["thresholds"] = thresholds
    return out


def _serialize_list_entry(path: Path, data: dict[str, Any]) -> dict[str, Any]:
    resource = str(data.get("resource") or path.stem)
    return {
        "id": path.stem,
        "filename": path.name,
        "kind": "resource",
        "resource": resource,
        "name": str(data.get("name") or resource),
        "max": data.get("max"),
        "threshold_count": len(data.get("thresholds") or []),
    }


def _read_template_file(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Template file must contain a JSON object.")
    return normalize_resource_template(data)


def list_resource_templates() -> dict[str, object]:
    root = _ensure_templates_dir()
    templates: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.json")):
        try:
            data = _read_template_file(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        templates.append(_serialize_list_entry(path, data))
    return {"ok": True, "templates": templates}


def get_resource_template(template_id: str) -> dict[str, object]:
    path = _template_path(f"{template_id}.json")
    if not path.is_file():
        return {"ok": False, "message": f"Resource template {template_id!r} not found."}
    try:
        data = _read_template_file(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": True, "template": data, "meta": _serialize_list_entry(path, data)}


def save_resource_template(
    template: dict[str, Any],
    *,
    filename: str | None = None,
) -> dict[str, object]:
    try:
        normalized = normalize_resource_template(template)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    stem = (filename or normalized["resource"]).strip()
    path = _template_path(stem if stem.lower().endswith(".json") else f"{stem}.json")
    path.write_text(json.dumps(normalized, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "message": f"Saved resource template {path.stem!r}.",
        "template": normalized,
        "meta": _serialize_list_entry(path, normalized),
    }


def delete_resource_template(template_id: str) -> dict[str, object]:
    path = _template_path(f"{template_id}.json")
    if not path.is_file():
        return {"ok": False, "message": f"Resource template {template_id!r} not found."}
    path.unlink()
    return {"ok": True, "message": f"Deleted resource template {template_id!r}."}


def parse_thresholds_param(raw: Any) -> tuple[list[dict[str, Any]] | None, str | None]:
    """
    Parse thresholds from panel/API input.

    Accepts a list, a JSON array string, or empty/whitespace → [].
    """
    if raw is None:
        return [], None
    if isinstance(raw, list):
        out: list[dict[str, Any]] = []
        for i, item in enumerate(raw):
            normalized = normalize_threshold(item)
            if normalized is None:
                return None, f"thresholds[{i}] is invalid."
            out.append(normalized)
        return out, None
    text = str(raw).strip()
    if not text:
        return [], None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"thresholds must be a JSON array ({exc})."
    if not isinstance(data, list):
        return None, "thresholds must be a JSON array."
    return parse_thresholds_param(data)


def apply_resource_template_to_agent(session, agent, template: dict[str, Any]) -> dict[str, Any]:
    """Merge one resource template into agent private_data.resources_plugin."""
    try:
        normalized = normalize_resource_template(template)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}

    # Import sheet via sys.modules so this works when plugins are loaded.
    import sys

    sheet = sys.modules.get("studio_plugin_rpg.resources.sheet")
    if sheet is None:
        return {"ok": False, "message": "Resources domain is not loaded."}

    err = sheet.set_resource(
        session,
        agent,
        normalized["resource"],
        current=int(normalized["current"]),
        max_value=int(normalized["max"]),
        thresholds=list(normalized.get("thresholds") or []),
    )
    if err:
        return {"ok": False, "message": err}
    return {
        "ok": True,
        "message": (
            f"Applied {normalized['name']} "
            f"({normalized['current']}/{normalized['max']}) to {agent.name}."
        ),
        "resource": normalized["resource"],
    }
