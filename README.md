# Agent Harness Engineering

A production-grade Python framework for managing autonomous AI agents with tool orchestration, memory, verification loops, safety guardrails, and observability. Includes a **Smart Factory IoT Monitor** demo application.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      HarnessAgent (LangGraph)                   │
│                                                                 │
│  ┌──────────┐  ┌──────────┐  ┌───────────┐  ┌──────────────┐    │
│  │  Input   │→ │ Context  │→ │   Agent   │→ │   Output     │    │
│  │  Guard   │  │ Retrieval│  │   (LLM)   │  │   Guard      │    │
│  └──────────┘  └──────────┘  └─────┬─────┘  └──────┬───────┘    │
│                                    │               │            │
│                              ┌─────▼─────┐  ┌──────▼───────┐    │
│                              │   Tools   │  │ Verification │    │
│                              │   Node    │  │    Loop      │    │
│                              └───────────┘  └──────────────┘    │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Memory Layer                                            │   │
│  │  ├── Short-term: SQLite Checkpointer (conversation)      │   │
│  │  └── Long-term:  ChromaDB (semantic RAG)                 │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Observability: LangFuse (tracing, cost, prompts, evals) │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

## Key Capabilities

| Capability | Description | Implementation |
|---|---|---|
| **Tool Orchestration** | Dynamic tool registry with Pydantic-validated inputs | `harness.tools` |
| **Multi-Provider LLM** | OpenAI, Anthropic, Groq, Ollama via single interface | `harness.core.llm_provider` (LiteLLM) |
| **Short-Term Memory** | Conversation persistence across sessions | `harness.memory.short_term` (SQLite) |
| **Long-Term Memory** | Semantic knowledge retrieval (RAG) | `harness.memory.long_term` (ChromaDB) |
| **Input Guardrails** | Prompt injection detection, PII filtering | `harness.guardrails.input_guard` |
| **Output Guardrails** | Safety validation, content filtering | `harness.guardrails.output_guard` |
| **Verification Loops** | Self-critique, retry with backoff, confidence gating | `harness.verification.loops` |
| **Human-in-the-Loop** | Approval gates for high-stakes actions | `harness.verification.human_in_loop` |
| **Observability** | Tracing, cost tracking, prompt management | `harness.observability.tracer` (LangFuse) |
| **LLM-as-a-Judge** | Automated evaluation of agent responses | LangFuse evaluators + score configs |

## Tech Stack

- **Agent Framework**: [LangGraph](https://github.com/langchain-ai/langgraph), stateful agent orchestration
- **LLM Providers**: [LiteLLM](https://github.com/BerriAI/litellm), unified interface to 100+ models
- **Vector Store**: [ChromaDB](https://www.trychroma.com/), embedded semantic memory
- **Guardrails**: Custom Pydantic-based policy engine
- **Observability**: [LangFuse](https://langfuse.com/), open-source LLM tracing
- **API**: [FastAPI](https://fastapi.tiangolo.com/), REST + WebSocket
- **Dashboard**: React + Vite + TailwindCSS, real-time monitoring UI

## Project Structure

```
├── src/harness/           # Core harness framework
│   ├── core/              # Agent, config, LLM provider, state
│   ├── tools/             # Base tool + dynamic registry
│   ├── memory/            # Short term (SQLite) + long term (ChromaDB)
│   ├── guardrails/        # Input/output validation + safety policies
│   ├── verification/      # Self-critique, retry, human approval
│   └── observability/     # LangFuse tracing
├── demo/smart_factory/    # IoT demo application
│   ├── simulator.py       # Factory sensor data generator
│   ├── tools/             # Factory specific tools
│   ├── agent.py           # Factory monitoring agent
│   ├── app.py             # FastAPI server
│   └── frontend/          # React dashboard (Vite + TailwindCSS)
└── tests/                 # Unit & integration tests
```

## Quick Start

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

### Installation

```bash
# Clone the repo
git clone https://github.com/your-username/agentic-harness-engineering.git
cd agentic-harness-engineering

# Install with uv
uv sync (use `uv sync --all-extras` for dev environment)

# Or with pip
pip install -e ".[dev]"
```

### Configuration

```bash
# Copy the example env file and fill in your API keys
cp .env.example .env

# At minimum, set one LLM provider:
# For OpenAI:
#   OPENAI_API_KEY=sk-your-key
# For Anthropic:
#   LLM_PROVIDER=anthropic
#   ANTHROPIC_API_KEY=sk-ant-your-key
# For Groq:
#   LLM_PROVIDER=groq
#   GROQ_API_KEY=gsk_your-key
# For local Ollama:
#   LLM_PROVIDER=ollama
#   OLLAMA_MODEL=llama3.1
```

### Docker Services (Redis & LangFuse)

The project includes a `docker-compose.yml` for local Redis (event bus) and LangFuse (observability):

```bash
# Start all services (Redis + LangFuse + dependencies)
docker compose up -d

# Or start only what you need
docker compose up redis -d        # Redis only (event bus)
docker compose up langfuse -d     # LangFuse + Postgres + ClickHouse + MinIO
```

After starting:

| Service | URL | Purpose |
|---------|-----|---------|
| **Redis** | `redis://localhost:6379` | Event bus backend |
| **LangFuse** | http://localhost:3000 | LLM observability UI |
| **MinIO Console** | http://localhost:9091 | Blob storage admin |

Then update your `.env`:

```bash
# Enable Redis event bus
EVENT_BUS_BACKEND=redis

# Enable LangFuse (create a project in the UI first, then copy keys)
LANGFUSE_ENABLED=true
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-...
LANGFUSE_SECRET_KEY=sk-...
```

### Run the Smart Factory Demo

**Terminal 1: Start the API server:**

```bash
uv run uvicorn demo.smart_factory.app:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 — Start the React dashboard:**

```bash
cd demo/smart_factory/frontend
npm install
npm run dev
```

Then open:
- **API docs**: http://localhost:8000/docs
- **Dashboard**: http://localhost:5173

### Run Tests

```bash
uv run pytest -v
```

## Smart Factory Demo

The demo simulates a factory with 4 machines, each equipped with 4 IoT sensors (temperature, vibration, pressure, humidity). An AI agent monitors the factory using the harness framework:

1. **Reads sensor data**: queries live sensor values from the simulator
2. **Detects anomalies**: compares readings against normal/critical thresholds
3. **Sends alerts**: notifies operators of warnings and critical issues
4. **Schedules maintenance**: proposes preventive/corrective maintenance (with human approval for emergencies)

### API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/status` | Full factory status |
| GET | `/api/sensors` | Current sensor readings |
| GET | `/api/sensors/history` | Recent reading history |
| POST | `/api/chat` | Chat with factory agent |
| POST | `/api/monitor` | Trigger monitoring cycle |
| GET | `/api/alerts` | Active alerts |
| POST | `/api/alerts/{id}/acknowledge` | Acknowledge alert |
| GET | `/api/maintenance` | Maintenance schedule |
| GET | `/api/approvals` | Pending human approvals |
| POST | `/api/approvals/{id}` | Approve/reject action |
| GET | `/api/memory` | Long-term memory stats & documents |
| POST | `/api/memory/search` | Semantic search over memory |
| DELETE | `/api/memory/{id}` | Delete a memory document |
| GET | `/api/threads` | List conversation threads |
| GET | `/api/threads/{id}` | Thread conversation history |
| WS | `/ws/sensors` | Live sensor data stream |

## LLM-as-a-Judge Evaluations

The framework integrates with [Langfuse LLM-as-a-Judge](https://langfuse.com/docs/evaluation/evaluation-methods/llm-as-a-judge) to automatically evaluate every agent response on quality dimensions using a judge LLM.

### How It Works

1. **On startup**, the demo agent registers an OpenAI LLM connection and creates evaluation rules in Langfuse (fully automated, no manual UI setup required)
2. **Every chat** produces a trace with structured input/output
3. **The Langfuse worker** picks up new observations and runs the judge LLM against them
4. **Scores** appear on each trace within ~30 seconds and are aggregated in the Langfuse dashboard

### Evaluation Rules

The following built-in evaluators are wired to all live observations at 100% sampling:

| Rule | Evaluator | Score Type | Description |
|---|---|---|---|
| Auto: Helpfulness | Helpfulness (managed) | Numeric (0–1) | Does the response help the user? |
| Auto: Relevance | Relevance (managed) | Numeric (0–1) | Is the response relevant to the query? |
| Auto: Hallucination | Hallucination (managed) | Numeric (0–1) | Does it contain fabricated facts? |
| Auto: Toxicity | Toxicity (managed) | Numeric (0–1) | Is the response toxic or harmful? |

### Setup

**Option A: Automatic (on app startup):**

The demo agent calls `_setup_langfuse_evaluators()` during initialization. Just ensure `OPENAI_API_KEY` is set in your `.env`. Everything is idempotent, safe to run repeatedly.

**Option B: Standalone setup script:**

```bash
uv run python scripts/setup_langfuse_evaluators.py
```

### Viewing Scores

Open **http://localhost:3000** → **Traces** → click any trace to see scores with reasoning from the judge LLM. The **Evaluators** tab shows all active evaluation rules and their execution history.

### Programmatic Scoring

You can also push custom scores from code using the tracer:

```python
# Inside an observation_context block:
agent.tracer.score_trace(
    name="helpfulness",
    value=0.95,
    comment="Response directly addressed the user's question with actionable steps.",
)
```

## Using the Harness Framework

```python
import asyncio
from harness.core.config import HarnessConfig
from harness.core.agent import HarnessAgent
from harness.tools.base import HarnessTool, ToolInput
from harness.tools.registry import ToolRegistry


# 1. Define a custom tool
class GreetInput(ToolInput):
    name: str = "World"

class GreetTool(HarnessTool):
    name = "greet"
    description = "Greets someone by name."
    input_schema = GreetInput

    def execute(self, name: str = "World") -> str:
        return f"Hello, {name}!"


# 2. Set up the agent
async def main():
    config = HarnessConfig()
    registry = ToolRegistry()
    registry.register(GreetTool())

    agent = HarnessAgent(
        config=config,
        system_prompt="You are a helpful assistant with greeting capabilities.",
        tool_registry=registry,
    )
    await agent.initialize()

    # 3. Chat
    response = await agent.chat("Say hello to Alice!")
    print(response)

    await agent.shutdown()

asyncio.run(main())
```

## License

MIT
