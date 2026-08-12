"""Migrate legacy inventory/skills/combat enablement to rpg."""

from __future__ import annotations

from typing import Any

RPG_PLUGIN_ID = "rpg"
LEGACY_PLUGIN_IDS = frozenset({"inventory", "skills", "combat"})
_STUDIO_PLUGINS_KEY = "_studio_plugins"


def migrate_legacy_plugin_enablement(session) -> bool:
    """If any legacy plugin ids are enabled, replace them with ``rpg``.

    Returns True when the enabled list changed.
    """
    raw = session.extensions.get(_STUDIO_PLUGINS_KEY)
    if not isinstance(raw, dict):
        return False
    enabled = raw.get("enabled")
    if not isinstance(enabled, list):
        return False

    legacy_present = [pid for pid in enabled if pid in LEGACY_PLUGIN_IDS]
    if not legacy_present:
        return False

    new_enabled: list[Any] = []
    seen_rpg = False
    for pid in enabled:
        if pid in LEGACY_PLUGIN_IDS:
            continue
        if pid == RPG_PLUGIN_ID:
            if not seen_rpg:
                new_enabled.append(RPG_PLUGIN_ID)
                seen_rpg = True
            continue
        new_enabled.append(pid)
    if not seen_rpg:
        new_enabled.insert(0, RPG_PLUGIN_ID)

    raw["enabled"] = new_enabled
    return True
