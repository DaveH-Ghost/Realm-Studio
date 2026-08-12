"""Request bodies for campaign-rpg-studio API routes."""

from pydantic import BaseModel, Field


class CommandRequest(BaseModel):
    line: str = Field(min_length=1)


class ActiveAgentRequest(BaseModel):
    name_or_id: str = Field(min_length=1)


class ActiveAreaRequest(BaseModel):
    area_id: str = Field(min_length=1)


class TurnRequest(BaseModel):
    agent_id: str | None = None
    include_examples: bool | None = None


class ManualTurnRequest(BaseModel):
    agent_id: str | None = None
    compound_turn: dict[str, object]


class EventRequest(BaseModel):
    text: str = Field(min_length=1)
    agent_ids: list[str] | None = None


class CreateAreaRequest(BaseModel):
    area_id: str = Field(min_length=1)
    description: str = ""
    width: int = Field(default=5, ge=1)
    height: int = Field(default=5, ge=1)


class EditAreaRequest(BaseModel):
    area_id: str = Field(min_length=1)
    description: str | None = None
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)


class DeleteAreaRequest(BaseModel):
    area_id: str = Field(min_length=1)


class PromptBlockItem(BaseModel):
    type: str = Field(min_length=1)
    name: str | None = None
    content: str | None = None
    options: dict[str, object] | None = None


class PromptBlocksRequest(BaseModel):
    blocks: list[PromptBlockItem] = Field(min_length=1)


class PromptBlocksPreviewRequest(BaseModel):
    blocks: list[PromptBlockItem] = Field(min_length=1)
    agent_id: str | None = None


class VisionUnitsRequest(BaseModel):
    units: str = ""
    units_per_tile: int | None = Field(default=None, ge=1)


class CoordinateModeRequest(BaseModel):
    mode: str = Field(min_length=1)


class LlmSettingsRequest(BaseModel):
    provider: str | None = None
    api_key: str | None = None
    model: str | None = None
    max_input_tokens: int | None = None
    input_warning_percent: int | None = None
    concurrent_llm_calls: bool | None = None


class HostingSettingsRequest(BaseModel):
    public_base_url: str | None = None
    seat_ttl_hours: int | None = Field(default=None, ge=0, le=24)


class EntityPrivateDataRequest(BaseModel):
    entity_id: str = Field(min_length=1)
    private_data: str = ""


class EntityTemplateSaveRequest(BaseModel):
    kind: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    include_memory: bool = False
    preserve_id: bool = False


class EntityTemplateSpawnRequest(BaseModel):
    position: list[int] = Field(min_length=2, max_length=2)
    area_id: str | None = None


class EntityTemplateImportRequest(BaseModel):
    filename: str = Field(min_length=1)
    template: dict[str, object]


class EntityTemplateSpawnFromBodyRequest(BaseModel):
    template: dict[str, object]
    position: list[int] = Field(min_length=2, max_length=2)
    area_id: str | None = None


class AreaTemplateSaveRequest(BaseModel):
    area_id: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    name: str | None = None
    include_hidden_objects: bool = True


class AreaTemplateSpawnRequest(BaseModel):
    area_id: str = Field(min_length=1)
    mode: str = "new"


class AreaTemplateImportRequest(BaseModel):
    filename: str = Field(min_length=1)
    template: dict[str, object]


class AreaTemplateSpawnFromBodyRequest(BaseModel):
    template: dict[str, object]
    area_id: str = Field(min_length=1)
    mode: str = "new"


class ResourceTemplateSaveRequest(BaseModel):
    """Create/update a resource template on disk."""

    template: dict[str, object]
    filename: str | None = None


class ResourceTemplateApplyRequest(BaseModel):
    """Apply a resource template to an agent (default: active agent)."""

    agent_id: str | None = None


class CreateDecorationRequest(BaseModel):
    kind: str = Field(min_length=1)
    image: str = Field(min_length=1)
    area_id: str | None = None
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    z_index: int | None = None
    repeat: str = "repeat"
    decoration_id: str | None = None
    label: str = "decor"


class UpdateDecorationRequest(BaseModel):
    decoration_id: str = Field(min_length=1)
    area_id: str | None = None
    image: str | None = None
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    z_index: int | None = None
    repeat: str | None = None


class DeleteDecorationRequest(BaseModel):
    decoration_id: str = Field(min_length=1)
    area_id: str | None = None


class ReorderDecorationRequest(BaseModel):
    decoration_id: str = Field(min_length=1)
    direction: str = Field(min_length=1)
    area_id: str | None = None


class CreateSeatRequest(BaseModel):
    agent_id: str = Field(min_length=1)
    # None = Settings default. 0 = never expires. Otherwise clamped 60s…24h.
    ttl_seconds: int | None = Field(default=None, ge=0, le=86400)


class PlayerTurnRequest(BaseModel):
    compound_turn: dict[str, object]


class InitiativePutRequest(BaseModel):
    enabled: bool | None = None
    order: list[str] | None = None
    index: int | None = Field(default=None, ge=0)


class InitiativeOrderRequest(BaseModel):
    order: list[str]
