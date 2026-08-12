"""Resources enablement and private_data key (RPG plugin domain)."""

from __future__ import annotations

RPG_PLUGIN_ID = "rpg"
_STUDIO_PLUGINS_KEY = "_studio_plugins"
PRIVATE_KEY = "resources_plugin"


def plugin_enabled(session) -> bool:
    raw = session.extensions.get(_STUDIO_PLUGINS_KEY) or {}
    enabled = raw.get("enabled") or []
    return RPG_PLUGIN_ID in enabled
