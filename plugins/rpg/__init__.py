"""RPG plugin — Inventory, Skills, and Combat in one enable switch."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

_PLUGIN_DIR = Path(__file__).resolve().parent


def _load_module(qualified: str, path: Path):
    if qualified in sys.modules:
        return sys.modules[qualified]
    spec = importlib.util.spec_from_file_location(qualified, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {qualified} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module


def _load_domain(domain: str):
    """Load domain package ``__init__.py`` as ``studio_plugin_rpg.<domain>``."""
    return _load_module(
        f"studio_plugin_rpg.{domain}",
        _PLUGIN_DIR / domain / "__init__.py",
    )


# Ensure shared helpers are importable under the expected name for tests/host.
_load_module("studio_plugin_rpg.common", _PLUGIN_DIR / "common.py")
_load_module("studio_plugin_rpg.migrate", _PLUGIN_DIR / "migrate.py")

inventory = _load_domain("inventory")
skills = _load_domain("skills")
combat = _load_domain("combat")
resources = _load_domain("resources")
migrate = sys.modules["studio_plugin_rpg.migrate"]

PLUGIN_ID = "rpg"
PLUGIN_LABEL = "RPG"
PLUGIN_VERSION = "1"
PLUGIN_DESCRIPTION = (
    "Inventory, Skills, Combat, and Resources together. "
    "Carry items, roll skill checks, run turn-based fights with HP/AC and equip, "
    "and track named current/max pools (mana, hunger, …). "
    "Add prompt slots inventory, skills, resources, and combat (combat below inventory). "
    "One enable switch turns on the full RPG stack."
)


def _build_panel(session) -> dict[str, Any]:
    inv_panel = inventory._build_panel(session)
    skills_panel = skills._build_panel(session)
    resources_panel = resources._build_panel(session)
    combat_panel = combat._build_panel(session)
    sections: list[dict[str, Any]] = [
        {
            "type": "collapse",
            "id": "inventory",
            "title": "Inventory",
            "collapsed": True,
            "sections": list(inv_panel.get("sections") or []),
        },
        {
            "type": "collapse",
            "id": "skills",
            "title": "Skills",
            "collapsed": True,
            "sections": list(skills_panel.get("sections") or []),
        },
        {
            "type": "collapse",
            "id": "resources",
            "title": "Resources",
            "collapsed": True,
            "sections": list(resources_panel.get("sections") or []),
        },
        {
            "type": "collapse",
            "id": "combat",
            "title": "Combat",
            "collapsed": True,
            "sections": list(combat_panel.get("sections") or []),
        },
    ]
    return {
        "title": PLUGIN_LABEL,
        "description": PLUGIN_DESCRIPTION,
        "sections": sections,
    }


def register(ctx):
    inventory.register(ctx)
    skills.register(ctx)
    resources.register(ctx)
    combat.register(ctx)

    def on_session_loaded(session, **payload):
        del payload
        if migrate.migrate_legacy_plugin_enablement(session):
            from backend.plugin_registry import sync_enabled_plugins_for_session

            sync_enabled_plugins_for_session(session)

    def _player_turn_assist(session):
        rows: list[dict[str, Any]] = []
        rows.extend(inventory._player_turn_assist(session) or [])
        rows.extend(combat._player_turn_assist(session) or [])
        return rows

    ctx.on("session_loaded", on_session_loaded)
    ctx.set_panel_builder(_build_panel)
    # Domains each register assist; keep a merged builder (last writer otherwise wins).
    ctx.register_player_turn_assist(_player_turn_assist)
