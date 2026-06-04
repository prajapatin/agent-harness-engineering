#!/usr/bin/env python3
"""Bootstrap Langfuse for LLM-as-a-Judge evaluations.

Run once (idempotent) to:
1. Register an OpenAI LLM connection so Langfuse can call the judge model.
2. Create evaluation rules that wire Langfuse's built-in evaluators
   (Helpfulness, Relevance, Hallucination, Toxicity) to live observations.

Every new agent-chat trace will then be automatically scored by the judge LLM.

Usage:
    uv run python scripts/setup_langfuse_evaluators.py
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        print("ERROR: OPENAI_API_KEY not set in environment / .env")
        sys.exit(1)

    from langfuse import Langfuse
    from langfuse.api.unstable.commons.types.evaluation_rule_mapping import (
        EvaluationRuleMapping,
    )
    from langfuse.api.unstable.commons.types.evaluation_rule_mapping_source import (
        EvaluationRuleMappingSource,
    )
    from langfuse.api.unstable.commons.types.evaluation_rule_target import (
        EvaluationRuleTarget,
    )
    from langfuse.api.unstable.commons.types.evaluator_scope import EvaluatorScope
    from langfuse.api.unstable.evaluation_rules.types.evaluation_rule_evaluator_reference import (
        EvaluationRuleEvaluatorReference,
    )

    lf = Langfuse(
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        host=os.getenv("LANGFUSE_HOST", "http://localhost:3000"),
    )

    # ── 1. Register OpenAI LLM connection ────────────────────────────────
    print("1. Registering OpenAI LLM connection...")
    try:
        lf.api.llm_connections.upsert(
            provider="openai",
            adapter="openai",
            secret_key=openai_key,
            with_default_models=True,
            custom_models=["gpt-4.1-mini", "gpt-4.1"],
        )
        print("   ✓ OpenAI connection registered.")
    except Exception as e:
        print(f"   ✗ Failed: {e}")

    # ── 2. Create evaluation rules ───────────────────────────────────────
    # Built-in evaluators use variables: query (→ input), generation (→ output)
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

    # Which built-in evaluators to wire up
    evaluators_to_enable = [
        "Helpfulness",
        "Relevance",
        "Hallucination",
        "Toxicity",
    ]

    # Check existing rules to avoid duplicates
    existing_rules = lf.api.unstable.evaluation_rules.list()
    existing_rule_names = {r.name for r in existing_rules.data}

    print("\n2. Creating evaluation rules...")
    for evaluator_name in evaluators_to_enable:
        rule_name = f"Auto: {evaluator_name}"
        if rule_name in existing_rule_names:
            print(f"   ○ {rule_name} — already exists")
            continue
        try:
            lf.api.unstable.evaluation_rules.create(
                name=rule_name,
                evaluator=EvaluationRuleEvaluatorReference(
                    name=evaluator_name,
                    scope=EvaluatorScope.MANAGED,
                ),
                target=EvaluationRuleTarget.OBSERVATION,
                enabled=True,
                sampling=1.0,  # 100% for dev; lower for production
                mapping=variable_mapping,
            )
            print(f"   ✓ {rule_name}")
        except Exception as e:
            print(f"   ✗ {rule_name} — {e}")

    # ── 3. Verify ────────────────────────────────────────────────────────
    print("\n3. Verification:")
    conns = lf.api.llm_connections.list()
    print(f"   LLM connections: {len(conns.data)}")
    for c in conns.data:
        print(f"     - {c.provider} ({c.adapter})")

    rules = lf.api.unstable.evaluation_rules.list()
    print(f"   Evaluation rules: {len(rules.data)}")
    for r in rules.data:
        print(f"     - {r.name} (enabled={r.enabled})")

    print("\n✅ Done! Evaluation rules are active.")
    print("   Send a chat message and check Langfuse UI → Traces → click a")
    print("   trace to see LLM-as-a-Judge scores appear within ~30 seconds.")

    lf.shutdown()


if __name__ == "__main__":
    main()
