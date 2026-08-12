"""Resources domain — current/max pools, adjust/require handlers, thresholds."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from backend.app import create_app
from backend.player_view import build_player_history
from backend.plugin_registry import clear_plugin_registry_for_tests
from backend.plugin_upload import load_all_plugins
from backend.session_store import reset_session_store
from campaign_rpg_engine import (
    ObjectAction,
    clear_event_listeners_for_tests,
    clear_turn_verbs_for_tests,
)
from campaign_rpg_engine.prompt_slots.registry import clear_prompt_slots_for_tests
from fastapi.testclient import TestClient
from reference_handlers import register_reference_handlers
from tests.world_helpers import add_object_action, create_agent, create_object, get_session

_PLUGINS_DIR = Path(__file__).resolve().parent.parent / "plugins"


@pytest.fixture(autouse=True)
def _fresh_resources_plugin_state():
    reset_session_store()
    clear_plugin_registry_for_tests()
    clear_event_listeners_for_tests()
    clear_turn_verbs_for_tests()
    clear_prompt_slots_for_tests()
    register_reference_handlers()
    load_all_plugins(extra_dirs=[_PLUGINS_DIR])
    yield
    reset_session_store()
    clear_plugin_registry_for_tests()
    clear_event_listeners_for_tests()
    clear_turn_verbs_for_tests()
    clear_prompt_slots_for_tests()


@pytest.fixture
def client():
    return TestClient(create_app())


def _enable_rpg(client):
    response = client.post("/api/plugins/rpg/enable")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def _set_resources(agent_id: str, resources: dict):
    session = get_session()
    agent = session.get_agent(agent_id)
    assert agent is not None
    blob: dict = {}
    raw = (agent.private_data or "").strip()
    if raw:
        blob = json.loads(raw)
    blob["resources_plugin"] = resources
    result = session.set_entity_private_data(agent_id, json.dumps(blob))
    assert result.ok, result.message


def _manual(client, *, verb: str, target: str):
    return client.post(
        "/api/turn/manual",
        json={
            "compound_turn": {
                "reasoning": "Test.",
                "action": "interact",
                "target": target,
                "verb": verb,
            },
        },
    )


def test_prompt_slot_resources_when_enabled(client):
    _enable_rpg(client)
    slots = client.get("/api/prompt-slots").json()["slots"]
    assert "resources" in {item["name"] for item in slots}


def test_clamp_and_set_resource_panel(client):
    _enable_rpg(client)
    agent = create_agent(name="Mage", position=(0, 0), personality="Arcane.", is_player=True)
    client.post("/api/active-agent", json={"name_or_id": agent.id})
    result = client.post(
        "/api/plugins/rpg/action",
        json={
            "action_id": "set_resource",
            "params": {"name": "mana", "current": "15", "max": "10"},
        },
    ).json()
    assert result["ok"] is True
    from studio_plugin_rpg.resources import sheet

    block = sheet.get_resource(get_session().get_agent(agent.id), "mana")
    assert block["current"] == 10
    assert block["max"] == 10


def test_resource_adjust_and_require(client):
    _enable_rpg(client)
    agent = create_agent(name="Mage", position=(0, 0), personality="Arcane.", is_player=True)
    _set_resources(agent.id, {"mana": {"current": 5, "max": 10}})
    fountain = create_object(
        name="Mana Well",
        position=(0, 1),
        passive_description="Glows.",
        blocks_movement=False,
    )
    add_object_action(
        fountain.id,
        ObjectAction(
            name="drink",
            range=1,
            handler_id="resource_adjust",
            handler_params={"resource": "mana", "amount": "3"},
            result="You drink from the well.",
            passive_result="{actor} drinks.",
        ),
    )
    add_object_action(
        fountain.id,
        ObjectAction(
            name="cast",
            range=1,
            handler_id="resource_require",
            handler_params={"resource": "mana", "cost": "8"},
            result="You cast a spell.",
            passive_result="{actor} casts.",
        ),
    )
    client.post("/api/active-agent", json={"name_or_id": agent.id})
    turn = _manual(client, verb="drink", target=fountain.id).json()
    assert turn["ok"] is True
    from studio_plugin_rpg.resources import sheet

    assert sheet.get_resource(get_session().get_agent(agent.id), "mana")["current"] == 8

    ok_cast = _manual(client, verb="cast", target=fountain.id).json()
    assert ok_cast["ok"] is True

    spend = create_object(
        name="Crystal",
        position=(1, 0),
        passive_description="Crystal.",
        blocks_movement=False,
    )
    add_object_action(
        spend.id,
        ObjectAction(
            name="spend",
            range=1,
            handler_id="resource_adjust",
            handler_params={"resource": "mana", "amount": "-5"},
            result="Mana drains.",
            passive_result="{actor} spends mana.",
        ),
    )
    assert _manual(client, verb="spend", target=spend.id).json()["ok"] is True
    assert sheet.get_resource(get_session().get_agent(agent.id), "mana")["current"] == 3

    blocked = _manual(client, verb="cast", target=fountain.id).json()
    assert blocked["ok"] is True
    assert "not enough mana" in blocked["message"].lower()


def test_threshold_below_emits_to_self_once(client):
    _enable_rpg(client)
    agent = create_agent(name="Traveler", position=(0, 0), personality="Hungry.", is_player=True)
    other = create_agent(name="Witness", position=(1, 0), personality="Watching.", is_player=False)
    _set_resources(
        agent.id,
        {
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
        },
    )
    clock = create_object(
        name="Clock",
        position=(0, 1),
        passive_description="Ticks.",
        blocks_movement=False,
    )
    add_object_action(
        clock.id,
        ObjectAction(
            name="tick",
            range=1,
            handler_id="resource_adjust",
            handler_params={"resource": "hunger", "amount": "-10"},
            result="Time passes.",
            passive_result="{actor} waits.",
        ),
    )
    client.post("/api/active-agent", json={"name_or_id": agent.id})
    assert _manual(client, verb="tick", target=clock.id).json()["ok"] is True
    from studio_plugin_rpg.resources import sheet

    live = get_session().get_agent(agent.id)
    assert sheet.get_resource(live, "hunger")["current"] == 45
    feed = "\n".join(entry.get("text") or "" for entry in build_player_history(live))
    assert feed.count("You are starting to get hungry.") == 1

    other_live = get_session().get_agent(other.id)
    other_feed = "\n".join(
        entry.get("text") or "" for entry in build_player_history(other_live)
    )
    assert "You are starting to get hungry." not in other_feed

    assert _manual(client, verb="tick", target=clock.id).json()["ok"] is True
    live = get_session().get_agent(agent.id)
    feed2 = "\n".join(entry.get("text") or "" for entry in build_player_history(live))
    assert feed2.count("You are starting to get hungry.") == 1


def test_threshold_above_percent():
    from studio_plugin_rpg.resources import thresholds as th

    # Load modules without full app when already loaded by other tests; ensure import path.
    fired = th.crossed_thresholds(
        before=10,
        after=30,
        max_value=100,
        thresholds=[
            {
                "id": "tipsy",
                "when": "above",
                "at": 20,
                "unit": "percent",
                "text": "You are starting to feel tipsy.",
                "targets": "self",
            }
        ],
    )
    assert len(fired) == 1
    assert fired[0]["id"] == "tipsy"

    again = th.crossed_thresholds(
        before=30,
        after=40,
        max_value=100,
        thresholds=[
            {
                "id": "tipsy",
                "when": "above",
                "at": 20,
                "unit": "percent",
                "text": "You are starting to feel tipsy.",
                "targets": "self",
            }
        ],
    )
    assert again == []


def test_player_view_includes_resources(client):
    _enable_rpg(client)
    agent = create_agent(name="Hero", position=(0, 0), personality="Brave.", is_player=True)
    _set_resources(agent.id, {"mana": {"current": 3, "max": 10}})
    token = client.post("/api/seats", json={"agent_id": agent.id}).json()["token"]
    view = client.get("/api/player/view", headers={"Authorization": f"Bearer {token}"}).json()
    assert view["resources"] == [{"name": "mana", "current": 3, "max": 10}]


def test_adjust_missing_resource_fails(client):
    _enable_rpg(client)
    agent = create_agent(name="Mage", position=(0, 0), personality="Arcane.", is_player=True)
    stone = create_object(
        name="Stone",
        position=(0, 1),
        passive_description="Rock.",
        blocks_movement=False,
    )
    add_object_action(
        stone.id,
        ObjectAction(
            name="siphon",
            range=1,
            handler_id="resource_adjust",
            handler_params={"resource": "mana", "amount": "1"},
            result="Siphoned.",
            passive_result="{actor} siphons.",
        ),
    )
    client.post("/api/active-agent", json={"name_or_id": agent.id})
    result = _manual(client, verb="siphon", target=stone.id).json()
    assert result["ok"] is True
    assert "not defined" in result["message"].lower()
