from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "MemoryRAG"
    app_env: str = "development"
    debug: bool = False
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Auth / Security (never exposed to frontend)
    jwt_secret_key: str = Field(default="dev-only-change-me-memoryrag-jwt-secret-key-2026")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440  # 24h

    # Database (PostgreSQL primary; falls back cleanly to SQLite if unreachable)
    database_url: str = ""
    sqlite_fallback_url: str = "sqlite:///./memoryrag_local.db"
    allow_sqlite_fallback: bool = True

    # LLM Provider Configuration (env-only API keys)
    llm_provider: Literal["auto", "gemini", "openai", "mock"] = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Embeddings
    embedding_provider: Literal["auto", "sentence_transformers", "openai", "mock"] = "auto"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: int = 384

    # Cross-Encoder Reranker
    reranker_provider: Literal["auto", "cross_encoder", "mock"] = "auto"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Qdrant Vector Store
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_collection: str = "memoryrag_memories"

    # Neo4j Graph Store
    neo4j_uri: str = ""
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""

    # Retrieval defaults
    default_top_k: int = 8
    default_similarity_threshold: float = 0.15
    default_graph_hops: int = 1
    default_importance_threshold: float = 0.35

    # Demo seeding
    seed_demo_account: bool = True
    demo_email: str = "demo@memoryrag.local"
    demo_password: str = "MemoryRAG2026!"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
