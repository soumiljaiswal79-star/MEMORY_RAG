from datetime import datetime
from typing import Any, Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, field_validator

MemoryCategory = Literal[
    "preference",
    "fact",
    "project",
    "technical_decision",
    "goal",
    "learning_interest",
    "event",
    "relationship",
]
MemoryStatus = Literal["current", "historical", "updated", "expired", "temporary"]
StatementSource = Literal["user_direct", "ai_inferred", "consolidated"]


# --- Auth ---
def _validate_email(value: str) -> str:
    validation_value = value
    if value.lower().endswith("@memoryrag.local"):
        validation_value = f"{value.rsplit('@', 1)[0]}@memoryrag.test"

    try:
        validate_email(
            validation_value,
            check_deliverability=False,
            test_environment=validation_value.endswith("@memoryrag.test"),
        )
    except EmailNotValidError as exc:
        raise ValueError(str(exc)) from exc
    return value


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=128)

    _validate_email = field_validator("email")(_validate_email)


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    _validate_email = field_validator("email")(_validate_email)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    is_demo: bool
    created_at: datetime


# --- Memories ---
class ExtractedEntity(BaseModel):
    name: str
    entity_type: str = "fact"  # person, project, technology, preference, event, organization, fact
    relation: str = "MENTIONED_IN"


class ExtractedMemoryCandidate(BaseModel):
    content: str = Field(min_length=4, max_length=1000)
    category: MemoryCategory = "fact"
    entities: list[str] = Field(default_factory=list)
    entity_details: list[ExtractedEntity] = Field(default_factory=list)
    importance_score: float = Field(default=0.5, ge=0.0, le=1.0)
    confidence_score: float = Field(default=0.8, ge=0.0, le=1.0)
    statement_source: StatementSource = "user_direct"
    status: MemoryStatus = "current"
    topic_key: str = ""
    is_explicit_remember: bool = False
    is_temporary: bool = False


class MemoryCreateRequest(BaseModel):
    content: str = Field(min_length=2, max_length=2000)
    category: MemoryCategory = "fact"
    entities: list[str] = Field(default_factory=list)
    importance_score: float = Field(default=0.65, ge=0.0, le=1.0)
    confidence_score: float = Field(default=0.9, ge=0.0, le=1.0)
    statement_source: StatementSource = "user_direct"
    status: MemoryStatus = "current"
    topic_key: str = ""
    source_conversation_id: str | None = None


class MemoryUpdateRequest(BaseModel):
    content: str | None = Field(default=None, min_length=2, max_length=2000)
    category: MemoryCategory | None = None
    entities: list[str] | None = None
    importance_score: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    status: MemoryStatus | None = None
    topic_key: str | None = None
    note: str = ""


class MemorySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    include_historical: bool = True
    categories: list[str] | None = None
    graph_hops: int | None = Field(default=None, ge=0, le=3)


class MemoryResponse(BaseModel):
    memory_id: str
    content: str
    category: str
    entities: list[str]
    importance_score: float
    confidence_score: float
    statement_source: str
    source_conversation_id: str | None
    source_conversation_title: str | None = None
    source_conversation_refs: list[dict[str, Any]] = Field(default_factory=list)
    status: str
    topic_key: str = ""
    superseded_by_id: str | None = None
    supersedes_id: str | None = None
    access_count: int = 0
    is_demo: bool = False
    created_at: datetime
    updated_at: datetime
    extra_metadata: dict[str, Any] = Field(default_factory=dict)


# --- Chat / Conversations ---
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None
    stream: bool = False
    include_historical: bool = True


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


# --- Contradictions ---
class ContradictionResolveRequest(BaseModel):
    action: Literal["accept_new", "retain_both", "mark_outdated", "manual"]
    note: str = ""
    manual_content: str | None = None


# --- Settings ---
class SettingsUpdateRequest(BaseModel):
    llm_provider: Literal["auto", "gemini", "openai", "mock"] | None = None
    llm_model: str | None = Field(default=None, max_length=128)
    top_k: int | None = Field(default=None, ge=1, le=30)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    graph_hops: int | None = Field(default=None, ge=0, le=3)
    extraction_enabled: bool | None = None
    importance_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    temporal_detection_enabled: bool | None = None
    contradiction_detection_enabled: bool | None = None
    auto_consolidate: bool | None = None
