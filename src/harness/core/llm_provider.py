"""Multi-provider LLM adapter using LiteLLM for unified access to OpenAI, Anthropic, Ollama, and Groq."""

from __future__ import annotations

import logging
from typing import Any, Optional

import litellm
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic

from harness.core.config import HarnessConfig, LLMProviderType

logger = logging.getLogger(__name__)


class LLMProvider:
    """Unified LLM provider that wraps multiple backends via LiteLLM and LangChain."""

    def __init__(self, config: HarnessConfig) -> None:
        self.config = config
        self._configure_litellm()

    def _configure_litellm(self) -> None:
        """Set up LiteLLM environment based on active provider."""
        litellm.set_verbose = False

        if self.config.openai_api_key:
            litellm.api_key = self.config.openai_api_key
        if self.config.anthropic_api_key:
            litellm.anthropic_key = self.config.anthropic_api_key
        if self.config.groq_api_key:
            litellm.groq_key = self.config.groq_api_key

    def get_chat_model(
        self,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> BaseChatModel:
        """Return a LangChain-compatible chat model for the active provider.

        Uses native LangChain integrations for best compatibility with LangGraph.
        """
        max_tokens = max_tokens or self.config.max_output_tokens

        match self.config.llm_provider:
            case LLMProviderType.OPENAI:
                logger.info("Initializing OpenAI chat model: %s", self.config.openai_model)
                return ChatOpenAI(
                    model=self.config.openai_model,
                    api_key=self.config.openai_api_key,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )
            case LLMProviderType.ANTHROPIC:
                logger.info("Initializing Anthropic chat model: %s", self.config.anthropic_model)
                return ChatAnthropic(
                    model=self.config.anthropic_model,
                    api_key=self.config.anthropic_api_key,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )
            case LLMProviderType.OLLAMA:
                logger.info("Initializing Ollama chat model: %s", self.config.ollama_model)
                return ChatOpenAI(
                    model=self.config.ollama_model,
                    base_url=f"{self.config.ollama_base_url}/v1",
                    api_key="ollama",
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )
            case LLMProviderType.GROQ:
                logger.info("Initializing Groq chat model: %s", self.config.groq_model)
                return ChatOpenAI(
                    model=self.config.groq_model,
                    base_url="https://api.groq.com/openai/v1",
                    api_key=self.config.groq_api_key,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )

    async def completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Direct LiteLLM completion call — useful for non-LangChain usage."""
        max_tokens = max_tokens or self.config.max_output_tokens

        response = await litellm.acompletion(
            model=self.config.litellm_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            api_base=(
                self.config.ollama_base_url
                if self.config.llm_provider == LLMProviderType.OLLAMA
                else None
            ),
            **kwargs,
        )
        return response
