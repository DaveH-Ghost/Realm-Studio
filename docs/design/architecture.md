# CampAIgn RPG Studio — Architecture

Studio is a single-process **GM host** around one live [CampAIgn-RPG-Engine](https://github.com/DaveH-Ghost/CampAIgn-RPG-Engine) `Session`. The engine is the simulation library; Studio wraps it with HTTP, two UIs, a plugin host, seats for remote players, and on-disk template libraries.

**Current pin:** Studio **1.7.7** requires `campaign-rpg-engine>=1.7.6`.

---

## Big picture

One Studio process = one authoritative world. Clients talk to FastAPI; FastAPI uses SessionStore; SessionStore holds the engine `Session`. Plugins register into the engine, off the HTTP path.

```mermaid
flowchart TB
  GM[GM browser /]
  PL[Player browser /play/generic]
  API[FastAPI backend]
  Store[SessionStore]
  Eng[campaign-rpg-engine Session]
  Plugins[Plugin host]

  GM --> API
  PL --> API
  API --> Store
  Store --> Eng
  Plugins --> Eng
```

- **GM** — full authoring APIs + SSE.
- **Players** — `/api/player/*` with a seat token (checked against Player seats), same store.
- **Plugin host** — handlers / verbs / slots / listeners on engine registries (not on the client HTTP path).

### Inside FastAPI

HTTP lands on domain routers, then fans out to a few helpers. Player routes check seats first.

```mermaid
flowchart TB
  Req[HTTP request]
  R[Domain routers]

  Req --> R

  R --> Seats[Player seats]
  R --> Turn[Turn runner]
  R --> View[Player view]
  R --> SSE[SSE publish]

  Turn --> Store[SessionStore]
  View --> Store
```

Seats are checked on player routes only; most GM routes go straight to turn / world helpers and then SessionStore. SSE publishes after mutations (not another path into the store).

| Piece | Job |
|-------|-----|
| **Domain routers** | World edit, turns, session export/import, plugins, templates, lorebooks, settings, initiative, player APIs |
| **Turn runner** | Gate who can act → LLM prompt *or* manual compound turn → engine `run_compound_turn` |
| **Player view** | Filtered snapshot for one seated agent (area + RPG status fields) |
| **SSE** | Push updates to GM / player browsers after mutations |
| **Player seats** | Map seat token → agent id (TTL, in-memory) |

### Inside SessionStore

Process singleton (`backend/session_store.py`). Nothing else owns a `Session`.

```mermaid
flowchart LR
  Callers[Routers / turn runner / player view]

  subgraph store [SessionStore]
    Live[Live engine Session]
  end

  Undo[Undo checkpoint stack]
  IO[Export / import]

  Callers -->|get session| Live
  Undo -.->|restore| Live
  IO -->|replace or serialize| Live
```

Callers only ever ask for the live session. Undo and export/import are store helpers that rewrite or snapshot that same session — they are not on the request path.

| Piece | Job |
|-------|-----|
| **Live Session** | The one engine `Session` for the process lifetime |
| **Undo checkpoints** | Studio-owned save snapshots around GM mutations |
| **Export / import** | Download save dict, or replace the live session from a file (then re-bind plugins) |

---

## What lives where

| Layer | Owns |
|-------|------|
| **Engine** | `Session`, areas/agents/objects, perception, memory modules, lorebooks, prompt layout, compound turns, interaction handlers / turn verbs / prompt slots (registries), LLM compound-turn call, save dict serialize/deserialize, entity/area template spawn helpers |
| **Studio** | FastAPI + CORS/SSE, GM SPA (`frontend/`), player client (`play/generic/`), session store + undo checkpoints, plugin load/enable/panels, reference handlers, initiative UX, player seats + `player_view`, disk libraries (`entity_templates/`, `area_templates/`, `resource_templates/`), hosting bind + public join URLs |

Engine has no Studio HTTP surface. Studio never re-implements turn resolution — it calls `Session.run_compound_turn` (and related APIs) after LLM or manual input.

---

## Top-level layout

| Path | Role |
|------|------|
| `backend/` | App entry (`app.py`), session store, turn runner, plugin host, seats, hosting, domain routers under `backend/api/` |
| `frontend/` | GM UI — grid, sidebars, Plugins / Templates / Lorebooks tabs, settings |
| `play/generic/` | Player UI — map, History / You / Vision / Inventory / Resources, composer |
| `plugins/` | Installed plugins; native stack is `plugins/rpg/` |
| `.custom_plugins/` | Uploaded plugins (survives `--reload`) |
| `reference_handlers/` | Built-in sample handlers registered at startup (Studio-owned) |
| `entity_templates/`, `area_templates/`, `resource_templates/` | On-disk libraries (gitignored contents; `.gitkeep` kept) |
| `tests/` | FastAPI `TestClient` integration tests |
| `User Documents/` | Built user manual PDF (sources live in sibling `manual_workspace/`) |

Entry point: `uv run campaign-rpg-studio` → `backend.main:main` → `backend.app:create_app`.

---

## Runtime

### Session store

`backend/session_store.py` holds a process-wide singleton with one engine `Session` (default compound profile). Every GM and player route shares it. Export/import uses the engine save dict; Studio keeps an undo stack of checkpoints around mutations.

### GM client

- UI: `/` (static frontend)
- Full snapshot: `GET /api/state` (includes private data for authoring)
- Live updates: SSE `GET /api/session/stream`

### Player client

1. GM marks an agent as player and mints a seat (`POST /api/seats`) → join URL `/play/generic/?seat=…`
2. Player APIs under `/api/player/*` authenticate with Bearer or `?seat=` (`backend/player_seats.py`, in-memory TTL)
3. Filtered snapshot: `backend/player_view.py` → `GET /api/player/view` (agent’s area only; RPG status fields when enabled)
4. Turns: `POST /api/player/turn` (manual compound turn only — no LLM for seated players)

### Binding

`backend/hosting.py`: `CAMPAIGN_STUDIO_HOST` / `PORT` / `PUBLIC_URL` (defaults `127.0.0.1:8765`). Public URL is for join links when hosting remotely.

---

## Turns

```mermaid
flowchart LR
  subgraph input [Input]
    LLM[LLM compound turn]
    Manual[Manual / player form]
  end

  Gate[Initiative / can_act gates]
  Run[Session.run_compound_turn]
  After[Undo checkpoint · initiative advance · snapshot]

  LLM --> Gate
  Manual --> Gate
  Gate --> Run
  Run --> After
```

- **GM LLM:** `POST /api/turn` → `backend/turn_runner.py` builds prompt, calls engine LLM helper, runs compound turn. Player agents are rejected here (use manual / player client).
- **GM manual:** `POST /api/turn/manual` with an `AgentCompoundTurn` body.
- **Player:** same run path after seat + `can_agent_act` checks.

Interacts resolve through the engine: object action → registered handler id → `run_interaction_handler`. Handlers come from `reference_handlers/` and enabled plugins.

---

## Plugin system

Plugins are packages with `PLUGIN_ID` and `register(ctx)`. Startup loads `plugins/` and `.custom_plugins/` (`backend/plugin_upload.py`). `PluginContext` (`backend/plugin_context.py`) registers into engine registries (handlers, verbs, prompt slots, listeners) and Studio-only hooks (panel builder, panel actions, entity form sections, player-turn assist).

**Enablement** is per session:

```text
session.extensions["_studio_plugins"] = { "enabled": ["rpg", …], "config": {} }
```

Enabling binds listeners and surfaces that plugin’s handlers/verbs/slots in catalogs; disabling unregisters them. Prompt slots owned by a disabled plugin render empty.

### Native RPG (`plugins/rpg/`)

One enable id: **`rpg`**. Domains registered together:

| Domain | Typical state |
|--------|----------------|
| Inventory | Carried items in `extensions.inventory` |
| Skills | Stats/skills in agent `private_data.skills_plugin` |
| Resources | Named current/max pools in `private_data.resources_plugin` (+ disk `resource_templates/`) |
| Combat | Fight/equip in `extensions.combat`; HP/gear stats in `private_data.combat_plugin` |

Prompt slots keep stable names: `inventory`, `skills`, `resources`, `combat`. The Plugins-tab panel merges domains into collapsible sections. Old session enable ids (`inventory` / `skills` / `combat`) migrate to `rpg` on load.

### State split (important)

- **`session.extensions[…]`** — session-scoped plugin/runtime blobs; round-trip in save/load.
- **`entity.private_data`** — per-agent/object JSON string for durable “sheet” data. Agent **entity templates** copy this string wholesale, so spawned agents keep skills/resources/HP without re-applying resource templates.

---

## Template libraries

| Library | Purpose |
|---------|---------|
| Entity templates | Stamp objects/agents onto the map (engine spawn + Studio disk/HTTP) |
| Area templates | Save/load whole areas |
| Resource templates | Reusable resource pools (max, defaults, thresholds) applied onto agents via RPG panel / API |

Logic for validating/spawning entities and areas lives in the engine; Studio owns paths, CRUD routes, and UI.

---

## Config

| Source | What |
|--------|------|
| `.env` / `.env.example` | Documented Studio + LLM env vars |
| Settings UI | Mutates process env for LLM provider/keys/limits (`backend/settings_api.py`) — in-memory for that process |
| Hosting env / Settings | Bind address, public base URL, seat TTL |
| CLI | `--host`, `--port`, `--no-browser`, `--reload` |

---

## Design invariants

1. **One Session per process** — Studio is the authority; players never hold a second world copy.
2. **Engine does simulation; Studio does product** — UI, seats, plugins host, initiative UX, disk libraries.
3. **Plugins extend registries, not the core loop** — turns always go through the engine compound-turn path.
4. **Save compatibility** — prefer stable extension keys, private_data keys, handler ids, and prompt slot names when evolving native plugins.

---

## Related reading

- Product overview and quick start: repo [`README.md`](../../README.md)
- Plugin authoring contract: [`plugins/README.md`](../../plugins/README.md)
- Engine guides: [CampAIgn-RPG-Engine docs](https://github.com/DaveH-Ghost/CampAIgn-RPG-Engine/tree/main/docs)
- User-facing docs: `User Documents/CampAIgn-RPG-Studio-User-Manual.pdf` (sources in `manual_workspace/`)
