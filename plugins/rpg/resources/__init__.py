"""Resources domain — named current/max pools in agent private_data."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

_PLUGIN_DIR = Path(__file__).resolve().parent


def _import_plugin_module(relative_name: str):
    qualified = f"studio_plugin_rpg.resources.{relative_name}"
    if qualified in sys.modules:
        return sys.modules[qualified]
    path = _PLUGIN_DIR / f"{relative_name}.py"
    spec = importlib.util.spec_from_file_location(qualified, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load resources plugin module {relative_name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module


state = _import_plugin_module("state")
sheet = _import_plugin_module("sheet")
thresholds = _import_plugin_module("thresholds")
handlers = _import_plugin_module("handlers")

PLUGIN_ID = state.RPG_PLUGIN_ID
PLUGIN_LABEL = "Resources"
PLUGIN_VERSION = "1"
PLUGIN_DESCRIPTION = (
    "Named current/max resource pools (mana, hunger, …) in private_data. "
    "Handlers resource_adjust and resource_require on object actions; "
    "optional thresholds emit area events when a border is crossed. "
    "Save reusable resource templates (with thresholds) and apply them to agents."
)

_THRESHOLD_PLACEHOLDER = (
    '[\n'
    '  {\n'
    '    "id": "getting_hungry",\n'
    '    "when": "below",\n'
    '    "at": 50,\n'
    '    "unit": "value",\n'
    '    "text": "You are starting to get hungry.",\n'
    '    "targets": "self"\n'
    "  }\n"
    "]"
)


def _format_prompt(session, agent_id: str) -> str:
    agent = session.get_agent(agent_id)
    if agent is None:
        return ""
    data = sheet.get_resources(agent)
    resources = data.get("resources") or {}
    if not resources:
        return ""
    lines = ["Your resources:"]
    for name in sorted(resources):
        block = resources[name]
        lines.append(f"- {name} {block['current']}/{block['max']}")
    if data.get("parse_error"):
        lines.append(f"(Note: {data['parse_error']})")
    return "\n".join(lines)


def _prompt_slot(session, agent, area, ctx_prompt, options):
    del area, ctx_prompt, options
    if not state.plugin_enabled(session):
        return ""
    return _format_prompt(session, agent.id)


def _build_panel(session):
    from backend.resource_templates_api import list_resource_templates

    agent = session.get_active_agent()
    sections: list[dict[str, Any]] = []
    if agent is None:
        sections.append({"type": "text", "content": "No active agent."})
    else:
        data = sheet.get_resources(agent)
        sections.append(
            {
                "type": "text",
                "content": (
                    f"Resources for {agent.name}. Stored in private_data under "
                    "resources_plugin. Agent entity templates already include "
                    "private_data, so spawned agents keep their resources."
                ),
            }
        )
        resources = data.get("resources") or {}
        if resources:
            sections.append(
                {
                    "type": "key_value_list",
                    "items": [
                        {
                            "key": name,
                            "value": (
                                f"{block['current']}/{block['max']}"
                                + (
                                    f" · {len(block.get('thresholds') or [])} thresholds"
                                    if block.get("thresholds")
                                    else ""
                                )
                            ),
                        }
                        for name, block in sorted(resources.items())
                    ],
                }
            )
        else:
            sections.append({"type": "text", "content": "No resources yet."})

        if data.get("parse_error"):
            sections.append({"type": "text", "content": str(data["parse_error"])})

        sections.append(
            {
                "type": "button",
                "id": "set_resource",
                "label": "Set resource",
                "inputs": [
                    {
                        "id": "resource_name_input",
                        "type": "text",
                        "label": "Name",
                        "value": "",
                        "placeholder": "mana",
                    },
                    {
                        "id": "resource_current_input",
                        "type": "number",
                        "label": "Current",
                        "value": "10",
                        "min": 0,
                    },
                    {
                        "id": "resource_max_input",
                        "type": "number",
                        "label": "Max",
                        "value": "10",
                        "min": 0,
                    },
                ],
                "params_from_inputs": {
                    "name": "resource_name_input",
                    "current": "resource_current_input",
                    "max": "resource_max_input",
                },
            }
        )

    catalog = list_resource_templates().get("templates") or []
    if catalog:
        sections.append(
            {
                "type": "key_value_list",
                "items": [
                    {
                        "key": str(item.get("name") or item.get("id")),
                        "value": (
                            f"{item.get('resource')} max {item.get('max')}"
                            f" · {item.get('threshold_count', 0)} thresholds"
                        ),
                    }
                    for item in catalog
                ],
            }
        )
    else:
        sections.append(
            {
                "type": "text",
                "content": "No resource templates yet (saved under resource_templates/).",
            }
        )

    sections.append(
        {
            "type": "resource_template_id",
            "id": "apply_resource_template_id",
            "label": "Resource template",
        }
    )
    sections.append(
        {
            "type": "button",
            "id": "apply_resource_template",
            "label": "Apply template to active agent",
            "params_from_inputs": {
                "template_id": "apply_resource_template_id",
            },
        }
    )

    sections.append(
        {
            "type": "button",
            "id": "save_resource_template",
            "label": "Save resource template",
            "inputs": [
                {
                    "id": "tpl_resource_input",
                    "type": "text",
                    "label": "Resource name (key)",
                    "value": "",
                    "placeholder": "mana",
                },
                {
                    "id": "tpl_display_input",
                    "type": "text",
                    "label": "Display name (optional)",
                    "value": "",
                    "placeholder": "Mana",
                },
                {
                    "id": "tpl_current_input",
                    "type": "number",
                    "label": "Default current",
                    "value": "10",
                    "min": 0,
                },
                {
                    "id": "tpl_max_input",
                    "type": "number",
                    "label": "Max",
                    "value": "10",
                    "min": 0,
                },
                {
                    "id": "tpl_thresholds_input",
                    "type": "textarea",
                    "label": "Thresholds (JSON array)",
                    "value": "",
                    "placeholder": _THRESHOLD_PLACEHOLDER,
                    "rows": 8,
                },
            ],
            "params_from_inputs": {
                "resource": "tpl_resource_input",
                "name": "tpl_display_input",
                "current": "tpl_current_input",
                "max": "tpl_max_input",
                "thresholds": "tpl_thresholds_input",
            },
        }
    )

    if agent is not None:
        sections.append(
            {
                "type": "button",
                "id": "save_resource_template_from_agent",
                "label": "Save active agent's resource as template",
                "inputs": [
                    {
                        "id": "save_from_resource_input",
                        "type": "text",
                        "label": "Resource name on agent",
                        "value": "",
                        "placeholder": "mana",
                    },
                ],
                "params_from_inputs": {
                    "resource": "save_from_resource_input",
                },
            }
        )

    sections.append(
        {
            "type": "text",
            "content": (
                "Threshold fields: id, when (below|above), at, unit (value|percent), "
                "text, targets (self|area). Object actions: resource_adjust / "
                "resource_require. Agent templates already store private_data "
                "(including resources_plugin)."
            ),
        }
    )
    return {
        "title": "Resources",
        "description": PLUGIN_DESCRIPTION,
        "sections": sections,
    }


def _set_resource_action(session, params: dict[str, Any]) -> dict[str, Any]:
    if not state.plugin_enabled(session):
        return {"ok": False, "message": "RPG plugin is not enabled."}
    agent = session.get_active_agent()
    if agent is None:
        return {"ok": False, "message": "No active agent."}
    name = str(params.get("name") or "").strip()
    if not name:
        return {"ok": False, "message": "Resource name is required."}
    try:
        current = int(params.get("current"))
        max_value = int(params.get("max"))
    except (TypeError, ValueError):
        return {"ok": False, "message": "Current and max must be integers."}
    if max_value < 0:
        return {"ok": False, "message": "Max cannot be negative."}
    before = sheet.get_resource(agent, name)
    before_current = int(before["current"]) if before else None
    err = sheet.set_resource(session, agent, name, current=current, max_value=max_value)
    if err:
        return {"ok": False, "message": err}
    agent = session.get_agent(agent.id) or agent
    after = sheet.get_resource(agent, name)
    if before_current is not None and after is not None and before_current != int(after["current"]):
        thresholds.apply_threshold_emits(
            session,
            agent,
            before=before_current,
            after=int(after["current"]),
            max_value=int(after["max"]),
            thresholds=list(after.get("thresholds") or []),
        )
    return {
        "ok": True,
        "message": f"Set {name} to {after['current']}/{after['max']} on {agent.name}.",
    }


def _save_resource_template_action(session, params: dict[str, Any]) -> dict[str, Any]:
    if not state.plugin_enabled(session):
        return {"ok": False, "message": "RPG plugin is not enabled."}
    from backend.resource_templates_api import parse_thresholds_param, save_resource_template

    resource = str(params.get("resource") or "").strip()
    if not resource:
        return {"ok": False, "message": "Resource name is required."}
    try:
        current = int(params.get("current"))
        max_value = int(params.get("max"))
    except (TypeError, ValueError):
        return {"ok": False, "message": "Current and max must be integers."}
    thresholds_list, thresh_err = parse_thresholds_param(params.get("thresholds"))
    if thresh_err:
        return {"ok": False, "message": thresh_err}
    display = str(params.get("name") or "").strip() or resource
    return save_resource_template(
        {
            "kind": "resource",
            "resource": resource,
            "name": display,
            "current": current,
            "max": max_value,
            "thresholds": thresholds_list or [],
        }
    )


def _save_resource_template_from_agent_action(
    session, params: dict[str, Any]
) -> dict[str, Any]:
    if not state.plugin_enabled(session):
        return {"ok": False, "message": "RPG plugin is not enabled."}
    agent = session.get_active_agent()
    if agent is None:
        return {"ok": False, "message": "No active agent."}
    resource = str(params.get("resource") or "").strip()
    if not resource:
        return {"ok": False, "message": "Resource name is required."}
    block = sheet.get_resource(agent, resource)
    if block is None:
        return {"ok": False, "message": f"Resource {resource!r} is not on {agent.name}."}
    from backend.resource_templates_api import save_resource_template

    return save_resource_template(
        {
            "kind": "resource",
            "resource": resource,
            "name": resource,
            "current": int(block["current"]),
            "max": int(block["max"]),
            "thresholds": list(block.get("thresholds") or []),
        }
    )


def _apply_resource_template_action(session, params: dict[str, Any]) -> dict[str, Any]:
    if not state.plugin_enabled(session):
        return {"ok": False, "message": "RPG plugin is not enabled."}
    agent = session.get_active_agent()
    if agent is None:
        return {"ok": False, "message": "No active agent."}
    template_id = str(params.get("template_id") or "").strip()
    if not template_id:
        return {"ok": False, "message": "Select a resource template first."}
    from backend.resource_templates_api import (
        apply_resource_template_to_agent,
        get_resource_template,
    )

    loaded = get_resource_template(template_id)
    if not loaded.get("ok"):
        return {
            "ok": False,
            "message": str(loaded.get("message") or f"Template {template_id!r} not found."),
        }
    return apply_resource_template_to_agent(session, agent, loaded["template"])


def register(ctx):
    ctx.register_handler(
        handlers.ADJUST_HANDLER_ID,
        handlers.resource_adjust,
        description="Add amount (+/−) to a named resource on the acting agent",
        validate_params=handlers.validate_adjust_params,
        param_fields=handlers.ADJUST_PARAM_FIELDS,
        summary_template=handlers.ADJUST_SUMMARY,
    )
    ctx.register_handler(
        handlers.REQUIRE_HANDLER_ID,
        handlers.resource_require,
        description="Fail the action if the acting agent has insufficient resource",
        validate_params=handlers.validate_require_params,
        param_fields=handlers.REQUIRE_PARAM_FIELDS,
        summary_template=handlers.REQUIRE_SUMMARY,
    )
    ctx.register_prompt_slot(
        "resources",
        _prompt_slot,
        description="Active agent resource pools (current/max)",
    )
    ctx.register_panel_action("set_resource", _set_resource_action)
    ctx.register_panel_action("save_resource_template", _save_resource_template_action)
    ctx.register_panel_action(
        "save_resource_template_from_agent",
        _save_resource_template_from_agent_action,
    )
    ctx.register_panel_action("apply_resource_template", _apply_resource_template_action)
