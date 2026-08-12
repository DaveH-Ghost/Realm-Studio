"""Shared constants for the RPG plugin (loaded into sys.modules by rpg/__init__)."""

from __future__ import annotations

RPG_PLUGIN_ID = "rpg"
_STUDIO_PLUGINS_KEY = "_studio_plugins"
LEGACY_PLUGIN_IDS = frozenset({"inventory", "skills", "combat"})


def studio_plugins_enabled(session, plugin_id: str = RPG_PLUGIN_ID) -> bool:
    raw = session.extensions.get(_STUDIO_PLUGINS_KEY) or {}
    enabled = raw.get("enabled") or []
    return plugin_id in enabled
