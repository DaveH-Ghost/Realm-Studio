"""Legacy inventory/skills/combat enablement migrates to rpg."""

from __future__ import annotations

from pathlib import Path

from backend.plugin_registry import (
    clear_plugin_registry_for_tests,
    get_studio_plugin_state,
    sync_enabled_plugins_for_session,
)
from backend.plugin_upload import load_all_plugins
from backend.session_store import get_session_store, reset_session_store


def test_legacy_plugin_ids_migrate_to_rpg():
    reset_session_store()
    clear_plugin_registry_for_tests()
    load_all_plugins(extra_dirs=[Path(__file__).resolve().parent.parent / "plugins"])
    session = get_session_store().session
    state = get_studio_plugin_state(session)
    state["enabled"] = ["inventory", "skills", "combat"]
    from studio_plugin_rpg.migrate import migrate_legacy_plugin_enablement

    assert migrate_legacy_plugin_enablement(session) is True
    assert state["enabled"] == ["rpg"]

    sync_enabled_plugins_for_session(session)
    assert get_studio_plugin_state(session)["enabled"] == ["rpg"]
