"""Type-safe configuration using Pydantic Settings with .env support."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProviderType(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"
    GROQ = "groq"


class EventBusBackend(str, Enum):
    MEMORY = "memory"
    REDIS = "redis"


class HarnessConfig(BaseSettings):
    """Central configuration for the agent harness framework."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM Provider ---
    llm_provider: LLMProviderType = Field(
        default=LLMProviderType.OPENAI,
        description="Active LLM provider",
    )

    # OpenAI
    openai_api_key: Optional[str] = Field(default=None)
    openai_model: str = Field(default="gpt-4o")

    # Anthropic
    anthropic_api_key: Optional[str] = Field(default=None)
    anthropic_model: str = Field(default="claude-sonnet-4-20250514")

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="llama3.1")

    # Groq
    groq_api_key: Optional[str] = Field(default=None)
    groq_model: str = Field(default="llama-3.3-70b-versatile")

    # --- Memory ---
    chroma_persist_dir: Path = Field(default=Path("./data/chroma"))
    short_term_memory_db: Path = Field(default=Path("./data/checkpoints.db"))

    # --- Guardrails ---
    guardrails_enabled: bool = Field(default=True)
    max_output_tokens: int = Field(default=4096)
    block_pii: bool = Field(default=True)

    # --- Observability ---
    langfuse_enabled: bool = Field(default=False)
    langfuse_public_key: Optional[str] = Field(default=None)
    langfuse_secret_key: Optional[str] = Field(default=None)
    langfuse_host: str = Field(default="https://cloud.langfuse.com")

    # --- Event Bus ---
    event_bus_backend: EventBusBackend = Field(
        default=EventBusBackend.MEMORY,
        description="Event bus backend: 'memory' (default) or 'redis'",
    )
    redis_url: str = Field(default="redis://localhost:6379/0")
    redis_channel: str = Field(default="harness:events")

    # --- Smart Factory Demo ---
    factory_sensor_interval_seconds: float = Field(default=2.0)
    factory_anomaly_probability: float = Field(default=0.05)
    fastapi_host: str = Field(default="0.0.0.0")
    fastapi_port: int = Field(default=8000)

    @property
    def active_model(self) -> str:
        """Return the model string for the active provider."""
        match self.llm_provider:
            case LLMProviderType.OPENAI:
                return self.openai_model
            case LLMProviderType.ANTHROPIC:
                return self.anthropic_model
            case LLMProviderType.OLLAMA:
                return self.ollama_model
            case LLMProviderType.GROQ:
                return self.groq_model

    @property
    def litellm_model(self) -> str:
        """Return the LiteLLM-compatible model identifier."""
        match self.llm_provider:
            case LLMProviderType.OPENAI:
                return self.openai_model
            case LLMProviderType.ANTHROPIC:
                return f"anthropic/{self.anthropic_model}"
            case LLMProviderType.OLLAMA:
                return f"ollama/{self.ollama_model}"
            case LLMProviderType.GROQ:
                return f"groq/{self.groq_model}"
