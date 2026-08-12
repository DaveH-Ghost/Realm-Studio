"""Resource template library — save/apply/list with thresholds."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from backend.app import create_app
from backend.plugin_registry import clear_plugin_registry_for_tests
from backend.plugin_upload import load_all_plugins
from backend.session_store import reset_session_store
from campaign_rpg_engine import clear_event_listeners_for_tests, clear_turn_verbs_for_tests
from campaign_rpg_engine.prompt_slots.registry import clear_prompt_slots_for_tests
from fastapi.testclient import TestClient
from reference_handlers import register_reference_handlers
from tests.world_helpers import create_agent, get_session

_PLUGINS_DIR = Path(__file__).resolve().parent.parent / "plugins"

_HUNGER_TEMPLATE = {
    "kind": "resource",
    "resource": "hunger",
    "name": "Hunger",
    "current": 100,
    "max": 100,
    "thresholds": [
        {
            "id": "getting_hungry",
            "when": "below",
            "at": 50,
            "unit": "value",
            "text": "You are starting to get hungry.",
            "targets": "self",
        },
        {
            "id": "starving_area",
            "when": "below",
            "at": 10,
            "unit": "percent",
            "text": "Hunger gnaws loudly.",
            "targets": "area",
        },
    ],
}


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    reset_session_store()
    clear_plugin_registry_for_tests()
    clear_event_listeners_for_tests()
    clear_turn_verbs_for_tests()
    clear_prompt_slots_for_tests()
    register_reference_handlers()
    load_all_plugins(extra_dirs=[_PLUGINS_DIR])
    monkeypatch.setattr(
        "backend.resource_templates_api.RESOURCE_TEMPLATES_DIR",
        tmp_path / "resource_templates",
    )
    yield
    reset_session_store()
    clear_plugin_registry_for_tests()
    clear_event_listeners_for_tests()
    clear_turn_verbs_for_tests()
    clear_prompt_slots_for_tests()


@pytest.fixture
def client():
    return TestClient(create_app())


def test_save_list_apply_resource_template(client):
    assert client.post("/api/plugins/rpg/enable").json()["ok"] is True
    agent = create_agent(name="Hero", position=(1, 1), personality=".", is_player=True)
    client.post("/api/active-agent", json={"name_or_id": agent.id})

    saved = client.post(
        "/api/resource-templates",
        json={"template": _HUNGER_TEMPLATE},
    ).json()
    assert saved["ok"] is True
    assert saved["meta"]["id"] == "hunger"
    assert saved["meta"]["threshold_count"] == 2

    listed = client.get("/api/resource-templates").json()
    assert any(item["id"] == "hunger" for item in listed["templates"])

    applied = client.post("/api/resource-templates/hunger/apply", json={}).json()
    assert applied["ok"] is True

    live = get_session().get_agent(agent.id)
    blob = json.loads(live.private_data)
    hunger = blob["resources_plugin"]["hunger"]
    assert hunger["current"] == 100
    assert hunger["max"] == 100
    assert len(hunger["thresholds"]) == 2
    assert hunger["thresholds"][0]["targets"] == "self"
    assert hunger["thresholds"][1]["targets"] == "area"

    deleted = client.delete("/api/resource-templates/hunger").json()
    assert deleted["ok"] is True


def test_panel_save_and_apply_template(client):
    assert client.post("/api/plugins/rpg/enable").json()["ok"] is True
    agent = create_agent(name="Mage", position=(0, 0), personality=".", is_player=True)
    client.post("/api/active-agent", json={"name_or_id": agent.id})

    saved = client.post(
        "/api/plugins/rpg/action",
        json={
            "action_id": "save_resource_template",
            "params": {
                "resource": "mana",
                "name": "Mana",
                "current": "5",
                "max": "10",
                "thresholds": json.dumps(
                    [
                        {
                            "id": "low_mana",
                            "when": "below",
                            "at": 25,
                            "unit": "percent",
                            "text": "Your focus wavers.",
                            "targets": "self",
                        }
                    ]
                ),
            },
        },
    ).json()
    assert saved["ok"] is True

    applied = client.post(
        "/api/plugins/rpg/action",
        json={
            "action_id": "apply_resource_template",
            "params": {"template_id": "mana"},
        },
    ).json()
    assert applied["ok"] is True
    from studio_plugin_rpg.resources import sheet

    block = sheet.get_resource(get_session().get_agent(agent.id), "mana")
    assert block["current"] == 5
    assert block["max"] == 10
    assert block["thresholds"][0]["id"] == "low_mana"


def test_save_template_from_agent_resource(client):
    assert client.post("/api/plugins/rpg/enable").json()["ok"] is True
    agent = create_agent(name="Traveler", position=(0, 0), personality=".", is_player=True)
    client.post("/api/active-agent", json={"name_or_id": agent.id})
    get_session().set_entity_private_data(
        agent.id,
        json.dumps(
            {
                "resources_plugin": {
                    "hunger": {
                        "current": 55,
                        "max": 100,
                        "thresholds": [
                            {
                                "id": "getting_hungry",
                                "when": "below",
                                "at": 50,
                                "unit": "value",
                                "text": "You are starting to get hungry.",
                                "targets": "self",
                            }
                        ],
                    }
                }
            }
        ),
    )
    saved = client.post(
        "/api/plugins/rpg/action",
        json={
            "action_id": "save_resource_template_from_agent",
            "params": {"resource": "hunger"},
        },
    ).json()
    assert saved["ok"] is True
    loaded = client.get("/api/resource-templates/hunger").json()
    assert loaded["ok"] is True
    assert loaded["template"]["current"] == 55
    assert loaded["template"]["thresholds"][0]["id"] == "getting_hungry"


def test_agent_entity_template_keeps_resources(client):
    """Spawned agent templates round-trip private_data including resources_plugin."""
    assert client.post("/api/plugins/rpg/enable").json()["ok"] is True
    agent = create_agent(name="Templated", position=(1, 1), personality=".", is_player=True)
    get_session().set_entity_private_data(
        agent.id,
        json.dumps(
            {
                "resources_plugin": {
                    "mana": {
                        "current": 3,
                        "max": 10,
                        "thresholds": [
                            {
                                "id": "low",
                                "when": "below",
                                "at": 2,
                                "unit": "value",
                                "text": "Mana low.",
                                "targets": "self",
                            }
                        ],
                    }
                }
            }
        ),
    )
    saved = client.post(
        "/api/entity-templates/save-from-entity",
        json={
            "kind": "agent",
            "entity_id": agent.id,
            "filename": "templated-hero.json",
            "include_memory": False,
            "preserve_id": False,
        },
    ).json()
    assert saved["ok"] is True

    spawned = client.post(
        "/api/entity-templates/templated-hero/spawn",
        json={"position": [2, 2]},
    ).json()
    assert spawned["ok"] is True
    new_id = spawned["entity_id"]
    live = get_session().get_agent(new_id)
    assert live is not None
    blob = json.loads(live.private_data)
    assert blob["resources_plugin"]["mana"]["current"] == 3
    assert blob["resources_plugin"]["mana"]["thresholds"][0]["targets"] == "self"
