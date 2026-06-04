"""Observability integration using LangFuse for tracing, cost tracking, and prompt logging.

Compatible with langfuse SDK v4 which uses OpenTelemetry under the hood.
The ``CallbackHandler`` lives at ``langfuse.langchain`` and picks up
connection details from the ``Langfuse`` singleton that must be created first.
"""

from __future__ import annotations

import contextlib
import logging
from typing import Any, Generator, Optional

from harness.core.config import HarnessConfig

logger = logging.getLogger(__name__)


class HarnessTracer:
    """Integrates with LangFuse for end-to-end agent observability.

    Provides:
    - Trace/span management for agent execution
    - Token usage and cost tracking
    - Prompt version logging
    - LangChain callback handler for automatic tracing
    """

    def __init__(self, config: HarnessConfig) -> None:
        self.config = config
        self.enabled = config.langfuse_enabled
        self._langfuse = None
        self._callback_handler = None
        self._observe = None  # langfuse.observe decorator

    def initialize(self) -> None:
        """Initialize LangFuse client if enabled."""
        if not self.enabled:
            logger.info("LangFuse tracing is disabled.")
            return

        try:
            from langfuse import Langfuse
            from langfuse.langchain import CallbackHandler

            self._langfuse = Langfuse(
                public_key=self.config.langfuse_public_key,
                secret_key=self.config.langfuse_secret_key,
                host=self.config.langfuse_host,
            )
            # In langfuse v4 the CallbackHandler picks up connection details
            # from the Langfuse singleton initialised above.
            self._callback_handler = CallbackHandler()
            logger.info("LangFuse tracing initialized at %s", self.config.langfuse_host)
        except ImportError:
            logger.warning("langfuse package not installed. Tracing disabled.")
            self.enabled = False
        except Exception as e:
            logger.error("Failed to initialize LangFuse: %s", e)
            self.enabled = False

    @property
    def callback_handler(self) -> Any:
        """Return the LangChain callback handler for automatic tracing."""
        return self._callback_handler

    def get_callbacks(self) -> list[Any]:
        """Return a list of callbacks for LangChain/LangGraph integration."""
        if self.enabled and self._callback_handler:
            return [self._callback_handler]
        return []

    def trace(
        self,
        name: str,
        input: Optional[Any] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Create a new observation span using the v4 ``start_observation`` API."""
        if not self.enabled or not self._langfuse:
            return _NoOpTrace()

        try:
            return self._langfuse.start_observation(
                name=name,
                input=input,
                metadata=metadata or {},
            )
        except Exception:
            return _NoOpTrace()

    def log_event(
        self,
        name: str,
        level: str = "DEFAULT",
        input: Optional[Any] = None,
        output: Optional[Any] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Log a custom event to LangFuse using the v4 ``create_event`` API."""
        if not self.enabled or not self._langfuse:
            return

        try:
            self._langfuse.create_event(
                name=name,
                level=level,
                input=input,
                output=output,
                metadata=metadata or {},
            )
            logger.debug("LangFuse event: %s (level=%s)", name, level)
        except Exception as e:
            logger.warning("Failed to log LangFuse event '%s': %s", name, e)

    @contextlib.contextmanager
    def observation_context(
        self,
        name: str = "agent-chat",
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        input: Optional[Any] = None,
    ) -> Generator[None, None, None]:
        """Context manager that wraps a block with Langfuse trace context.

        Sets session_id and user_id via ``propagate_attributes`` so that
        all observations (LLM calls, tool invocations, etc.) created
        inside the block are grouped under a single Langfuse session.
        Also sets the trace-level input so it is visible in the Langfuse UI.
        """
        if not self.enabled or not self._langfuse:
            yield
            return

        try:
            from langfuse import propagate_attributes

            with self._langfuse.start_as_current_observation(
                as_type="span", name=name, input=input,
            ):
                attrs: dict[str, str] = {}
                if session_id:
                    attrs["session_id"] = session_id
                if user_id:
                    attrs["user_id"] = user_id

                if attrs:
                    with propagate_attributes(**attrs):
                        yield
                else:
                    yield
        except Exception as e:
            logger.warning("Langfuse observation context failed: %s", e)
            yield

    def get_prompt(
        self,
        name: str,
        *,
        label: Optional[str] = None,
        fallback: Optional[str] = None,
        **compile_vars: str,
    ) -> Optional[str]:
        """Fetch a text prompt from Langfuse and compile it with variables.

        Returns the compiled prompt string, or *fallback* if the prompt
        cannot be fetched (e.g. tracing disabled, network error, prompt
        not found).
        """
        if not self.enabled or not self._langfuse:
            return fallback

        try:
            prompt = self._langfuse.get_prompt(
                name,
                label=label or "production",
                type="text",
                fallback=fallback,
            )
            if compile_vars:
                return prompt.compile(**compile_vars)
            return prompt.compile()
        except Exception as e:
            logger.warning("Failed to fetch Langfuse prompt '%s': %s", name, e)
            return fallback

    def create_or_update_prompt(
        self,
        name: str,
        prompt: str,
        *,
        labels: Optional[list[str]] = None,
        config: Optional[dict[str, Any]] = None,
    ) -> None:
        """Create a new prompt version in Langfuse (idempotent).

        If a prompt with the same name already exists, a new version is
        added.  The *labels* list controls promotion (e.g. ``["production"]``).
        """
        if not self.enabled or not self._langfuse:
            return

        try:
            self._langfuse.create_prompt(
                name=name,
                prompt=prompt,
                type="text",
                labels=labels or ["production"],
                config=config or {},
            )
            logger.info("Langfuse prompt '%s' created/updated.", name)
        except Exception as e:
            logger.warning("Failed to create Langfuse prompt '%s': %s", name, e)

    def score_trace(
        self,
        name: str,
        value: float | str,
        *,
        data_type: str = "NUMERIC",
        comment: Optional[str] = None,
    ) -> None:
        """Attach a score to the current trace.

        Use this inside an ``observation_context`` block to score the
        active trace.  *data_type* must be one of ``NUMERIC``,
        ``CATEGORICAL``, ``BOOLEAN``, or ``TEXT``.
        """
        if not self.enabled or not self._langfuse:
            return

        try:
            self._langfuse.score_current_trace(
                name=name,
                value=value,
                data_type=data_type,
                comment=comment,
            )
            logger.debug("Scored current trace: %s=%s", name, value)
        except Exception as e:
            logger.debug("Could not score trace: %s", e)

    def setup_llm_connection(
        self,
        *,
        provider: str = "openai",
        adapter: str = "openai",
        api_key: str,
        base_url: Optional[str] = None,
        custom_models: Optional[list[str]] = None,
    ) -> None:
        """Register an LLM provider connection in Langfuse.

        This is required for LLM-as-a-Judge evaluations — the Langfuse
        server needs API credentials for the judge model.
        """
        if not self.enabled or not self._langfuse:
            return

        try:
            kwargs: dict[str, Any] = {
                "provider": provider,
                "adapter": adapter,
                "secret_key": api_key,
            }
            if base_url:
                kwargs["base_url"] = base_url
            if custom_models:
                kwargs["custom_models"] = custom_models
                kwargs["with_default_models"] = True

            self._langfuse.api.llm_connections.upsert(**kwargs)
            logger.info("Langfuse LLM connection registered for provider '%s'.", provider)
        except Exception as e:
            logger.warning("Failed to register Langfuse LLM connection: %s", e)

    def setup_score_configs(
        self,
        configs: list[dict[str, Any]],
    ) -> None:
        """Create score config definitions in Langfuse (idempotent).

        Each dict should have keys: ``name``, ``data_type`` (NUMERIC,
        CATEGORICAL, BOOLEAN), and optionally ``min_value``, ``max_value``,
        ``description``, ``categories``.

        Skips configs that already exist (matched by name).
        """
        if not self.enabled or not self._langfuse:
            return

        try:
            existing = self._langfuse.api.score_configs.get()
            existing_names = {s.name for s in existing.data}
        except Exception:
            existing_names = set()

        for cfg in configs:
            if cfg["name"] in existing_names:
                logger.debug("Score config '%s' already exists, skipping.", cfg["name"])
                continue
            try:
                self._langfuse.api.score_configs.create(**cfg)
                logger.info("Langfuse score config '%s' created.", cfg["name"])
            except Exception as e:
                logger.debug("Score config '%s' error: %s", cfg["name"], e)

    def setup_evaluation_rules(
        self,
        evaluator_names: list[str],
        *,
        sampling: float = 1.0,
    ) -> None:
        """Create evaluation rules that wire built-in Langfuse evaluators
        to live observations (idempotent).

        Each built-in evaluator (e.g. "Helpfulness", "Relevance") will be
        connected with input→query and output→generation variable mapping.
        """
        if not self.enabled or not self._langfuse:
            return

        try:
            from langfuse.api.unstable.commons.types.evaluation_rule_mapping import (
                EvaluationRuleMapping,
            )
            from langfuse.api.unstable.commons.types.evaluation_rule_mapping_source import (
                EvaluationRuleMappingSource,
            )
            from langfuse.api.unstable.commons.types.evaluation_rule_target import (
                EvaluationRuleTarget,
            )
            from langfuse.api.unstable.commons.types.evaluator_scope import (
                EvaluatorScope,
            )
            from langfuse.api.unstable.evaluation_rules.types.evaluation_rule_evaluator_reference import (
                EvaluationRuleEvaluatorReference,
            )
        except ImportError:
            logger.debug("Langfuse unstable API not available, skipping evaluation rules.")
            return

        variable_mapping = [
            EvaluationRuleMapping(
                variable="query",
                source=EvaluationRuleMappingSource.INPUT,
            ),
            EvaluationRuleMapping(
                variable="generation",
                source=EvaluationRuleMappingSource.OUTPUT,
            ),
        ]

        try:
            existing = self._langfuse.api.unstable.evaluation_rules.list()
            existing_names = {r.name for r in existing.data}
        except Exception:
            existing_names = set()

        for name in evaluator_names:
            rule_name = f"Auto: {name}"
            if rule_name in existing_names:
                logger.debug("Evaluation rule '%s' already exists, skipping.", rule_name)
                continue
            try:
                self._langfuse.api.unstable.evaluation_rules.create(
                    name=rule_name,
                    evaluator=EvaluationRuleEvaluatorReference(
                        name=name,
                        scope=EvaluatorScope.MANAGED,
                    ),
                    target=EvaluationRuleTarget.OBSERVATION,
                    enabled=True,
                    sampling=sampling,
                    mapping=variable_mapping,
                )
                logger.info("Langfuse evaluation rule '%s' created.", rule_name)
            except Exception as e:
                logger.debug("Evaluation rule '%s' error: %s", rule_name, e)

    def update_trace_output(self, output: Any) -> None:
        """Set the output on the current trace / root span."""
        if not self.enabled or not self._langfuse:
            return
        try:
            self._langfuse.update_current_span(output=output)
        except Exception as e:
            logger.debug("Could not update trace output: %s", e)

    def flush(self) -> None:
        """Flush pending traces to LangFuse."""
        if self.enabled and self._langfuse:
            self._langfuse.flush()
            logger.debug("Flushed LangFuse traces.")

    def shutdown(self) -> None:
        """Graceful shutdown."""
        self.flush()
        if self._langfuse:
            self._langfuse.shutdown()
            logger.info("LangFuse tracer shut down.")


class _NoOpTrace:
    """No-op trace object used when tracing is disabled."""

    def span(self, *args: Any, **kwargs: Any) -> "_NoOpTrace":
        return self

    def generation(self, *args: Any, **kwargs: Any) -> "_NoOpTrace":
        return self

    def end(self, *args: Any, **kwargs: Any) -> None:
        pass

    def update(self, *args: Any, **kwargs: Any) -> None:
        pass
