"""Tests for the core agent configuration and LLM provider setup."""

import pytest

from harness.core.config import HarnessConfig, LLMProviderType
from harness.core.llm_provider import LLMProvider
from harness.core.state import AgentState, VerificationResult


class TestHarnessConfig:
    def test_default_config(self):
        config = HarnessConfig(llm_provider=LLMProviderType.OPENAI)
        assert config.llm_provider == LLMProviderType.OPENAI
        assert config.openai_model == "gpt-4o"
        assert config.guardrails_enabled is True
        assert config.max_output_tokens == 4096

    def test_active_model_openai(self):
        config = HarnessConfig(llm_provider=LLMProviderType.OPENAI, openai_model="gpt-4o-mini")
        assert config.active_model == "gpt-4o-mini"

    def test_active_model_anthropic(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.ANTHROPIC,
            anthropic_model="claude-sonnet-4-20250514",
        )
        assert config.active_model == "claude-sonnet-4-20250514"

    def test_active_model_ollama(self):
        config = HarnessConfig(llm_provider=LLMProviderType.OLLAMA, ollama_model="llama3.1")
        assert config.active_model == "llama3.1"

    def test_active_model_groq(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.GROQ,
            groq_model="llama-3.3-70b-versatile",
        )
        assert config.active_model == "llama-3.3-70b-versatile"

    def test_litellm_model_openai(self):
        config = HarnessConfig(llm_provider=LLMProviderType.OPENAI, openai_model="gpt-4o")
        assert config.litellm_model == "gpt-4o"

    def test_litellm_model_anthropic(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.ANTHROPIC,
            anthropic_model="claude-sonnet-4-20250514",
        )
        assert config.litellm_model == "anthropic/claude-sonnet-4-20250514"

    def test_litellm_model_ollama(self):
        config = HarnessConfig(llm_provider=LLMProviderType.OLLAMA, ollama_model="llama3.1")
        assert config.litellm_model == "ollama/llama3.1"

    def test_litellm_model_groq(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.GROQ,
            groq_model="llama-3.3-70b-versatile",
        )
        assert config.litellm_model == "groq/llama-3.3-70b-versatile"

    def test_factory_defaults(self):
        config = HarnessConfig()
        assert config.factory_sensor_interval_seconds == 2.0
        assert config.factory_anomaly_probability == 0.05


class TestLLMProvider:
    def test_init(self):
        config = HarnessConfig(openai_api_key="test-key")
        provider = LLMProvider(config)
        assert provider.config.openai_api_key == "test-key"

    def test_get_chat_model_openai(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.OPENAI,
            openai_api_key="test-key",
        )
        provider = LLMProvider(config)
        model = provider.get_chat_model()
        assert model is not None

    def test_get_chat_model_ollama(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.OLLAMA,
            ollama_model="llama3.1",
        )
        provider = LLMProvider(config)
        model = provider.get_chat_model()
        assert model is not None

    def test_get_chat_model_groq(self):
        config = HarnessConfig(
            llm_provider=LLMProviderType.GROQ,
            groq_api_key="test-groq-key",
        )
        provider = LLMProvider(config)
        model = provider.get_chat_model()
        assert model is not None


class TestVerificationResult:
    def test_creation(self):
        result = VerificationResult(
            passed=True,
            reason="Looks good",
            confidence=0.95,
        )
        assert result.passed is True
        assert result.confidence == 0.95
        assert result.requires_human_review is False

    def test_requires_human_review(self):
        result = VerificationResult(
            passed=True,
            reason="Uncertain",
            confidence=0.5,
            requires_human_review=True,
        )
        assert result.requires_human_review is True
