"""resource_adjust and resource_require interaction handlers."""

from __future__ import annotations

import sys

sheet = sys.modules["studio_plugin_rpg.resources.sheet"]
state = sys.modules["studio_plugin_rpg.resources.state"]
thresholds = sys.modules["studio_plugin_rpg.resources.thresholds"]

ADJUST_HANDLER_ID = "resource_adjust"
REQUIRE_HANDLER_ID = "resource_require"

ADJUST_PARAM_FIELDS = [
    {
        "name": "resource",
        "label": "Resource name",
        "type": "text",
        "required": True,
        "placeholder": "e.g. mana, hunger",
    },
    {
        "name": "amount",
        "label": "Amount (+/−)",
        "type": "number",
        "required": True,
        "default": "-1",
    },
]

REQUIRE_PARAM_FIELDS = [
    {
        "name": "resource",
        "label": "Resource name",
        "type": "text",
        "required": True,
        "placeholder": "e.g. mana",
    },
    {
        "name": "cost",
        "label": "Required minimum current",
        "type": "number",
        "required": True,
        "default": "1",
        "min": 0,
    },
]

ADJUST_SUMMARY = "resource_adjust {resource} {amount}"
REQUIRE_SUMMARY = "resource_require {resource} >= {cost}"


def validate_adjust_params(params: dict[str, str]) -> str | None:
    if not str(params.get("resource") or "").strip():
        return "resource_adjust requires param 'resource'."
    raw_amount = str(params.get("amount") or "").strip()
    if not raw_amount:
        return "resource_adjust requires param 'amount'."
    try:
        int(raw_amount)
    except (TypeError, ValueError):
        return "resource_adjust param 'amount' must be an integer."
    return None


def validate_require_params(params: dict[str, str]) -> str | None:
    if not str(params.get("resource") or "").strip():
        return "resource_require requires param 'resource'."
    raw_cost = str(params.get("cost") or "").strip()
    if not raw_cost:
        return "resource_require requires param 'cost'."
    try:
        cost = int(raw_cost)
    except (TypeError, ValueError):
        return "resource_require param 'cost' must be an integer."
    if cost < 0:
        return "resource_require param 'cost' cannot be negative."
    return None


def resource_adjust(session, area, agent, obj, action) -> str | None:
    del area, obj
    if session is None:
        return "resource_adjust requires a session."
    if not state.plugin_enabled(session):
        return "RPG plugin is not enabled."
    params = dict(action.handler_params or {})
    err = validate_adjust_params(params)
    if err:
        return err
    name = str(params["resource"]).strip()
    amount = int(params["amount"])
    change, write_err = sheet.adjust_resource(session, agent, name, amount)
    if write_err:
        return write_err
    assert change is not None
    thresholds.apply_after_adjust(session, agent, change)
    return None


def resource_require(session, area, agent, obj, action) -> str | None:
    del area, obj
    if session is None:
        return "resource_require requires a session."
    if not state.plugin_enabled(session):
        return "RPG plugin is not enabled."
    params = dict(action.handler_params or {})
    err = validate_require_params(params)
    if err:
        return err
    name = str(params["resource"]).strip()
    cost = int(params["cost"])
    data = sheet.get_resources(agent)
    if data.get("parse_error"):
        return str(data["parse_error"])
    resource = data["resources"].get(name)
    if resource is None:
        return f"Resource {name!r} is not defined on {agent.name}."
    current = int(resource["current"])
    if current < cost:
        return f"Not enough {name} ({current}/{resource['max']}; need {cost})."
    return None
