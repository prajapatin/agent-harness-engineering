"""Smart Factory monitoring agent built on the harness framework.

Wires harness components into a factory-specific agent that:
- Monitors IoT sensor data from the simulator
- Detects anomalies and assesses severity
- Triggers alerts for operators
- Suggests and schedules maintenance with human approval
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from harness.core.agent import HarnessAgent
from harness.core.config import HarnessConfig
from harness.tools.registry import ToolRegistry

from demo.smart_factory.config import FactoryConfig
from demo.smart_factory.simulator import FactorySimulator
from demo.smart_factory.tools.alert_manager import AlertManagerTool
from demo.smart_factory.tools.anomaly_detector import AnomalyDetectorTool
from demo.smart_factory.tools.maintenance import MaintenanceTool
from demo.smart_factory.tools.sensor_reader import SensorReaderTool

logger = logging.getLogger(__name__)

FACTORY_SYSTEM_PROMPT = """You are an AI-powered Smart Factory Monitoring Agent. Your role is to oversee factory operations by monitoring IoT sensor data, detecting anomalies, and recommending maintenance actions.

## Your Capabilities
You have access to the following tools:
1. **read_sensors** — Read current sensor data (temperature, vibration, pressure, humidity) from factory machines.
2. **detect_anomalies** — Analyze sensor readings against normal and critical thresholds.
3. **send_alert** — Send alerts to operators when issues are detected.
4. **schedule_maintenance** — Schedule preventive or corrective maintenance tasks.

## Operating Procedures
1. When asked about machine status or health reports, use read_sensors and detect_anomalies to gather data, then **summarize findings in your response**. Do NOT automatically send alerts or schedule maintenance unless the user explicitly asks you to.
2. Only use send_alert when the user explicitly asks you to alert or notify operators, OR during an automated monitoring cycle.
3. Only use schedule_maintenance when the user explicitly requests maintenance scheduling, OR during an automated monitoring cycle.
4. When asked to schedule or initiate maintenance, ALWAYS call the schedule_maintenance tool directly — do NOT respond with text asking for permission. The system has a built-in approval gate that will automatically intercept tool calls requiring human approval. Your job is to call the tool; the system handles the approval workflow.
5. Always provide clear, actionable recommendations to operators.
6. For health reports and status checks, present the data with your assessment and recommendations — let the user decide whether to act on them.

## Safety Rules
- NEVER recommend ignoring critical anomalies.
- ALWAYS escalate emergency situations with clear severity levels.
- Provide confidence levels with your assessments.
- If unsure about a reading, recommend manual inspection.

## Factory Context
- The factory has 4 machines (machine_01 through machine_04).
- Each machine has 4 sensors: temperature (°C), vibration (mm/s), pressure (bar), humidity (%).
- Normal operating ranges are configured per sensor type.
"""


class FactoryMonitorAgent:
    """Factory-specific agent that uses the harness framework for IoT monitoring."""

    def __init__(
        self,
        harness_config: Optional[HarnessConfig] = None,
        factory_config: Optional[FactoryConfig] = None,
    ) -> None:
        self.harness_config = harness_config or HarnessConfig()
        self.factory_config = factory_config or FactoryConfig()

        # Create simulator
        self.simulator = FactorySimulator(self.factory_config)

        # Create tools
        self.sensor_reader = SensorReaderTool(self.simulator)
        self.anomaly_detector = AnomalyDetectorTool(self.simulator)
        self.alert_manager = AlertManagerTool()
        self.maintenance_tool = MaintenanceTool()

        # Build tool registry
        self.tool_registry = ToolRegistry()
        self.tool_registry.register(self.sensor_reader)
        self.tool_registry.register(self.anomaly_detector)
        self.tool_registry.register(self.alert_manager)
        self.tool_registry.register(self.maintenance_tool)

        # Create harness agent
        self.agent = HarnessAgent(
            config=self.harness_config,
            system_prompt=FACTORY_SYSTEM_PROMPT,
            tool_registry=self.tool_registry,
            langfuse_prompt_name="smart-factory-system-prompt",
        )

    async def initialize(self) -> None:
        """Initialize the agent and start the simulator."""
        await self.agent.initialize()
        self._seed_domain_knowledge()
        self._setup_langfuse_evaluators()
        logger.info("Factory Monitor Agent initialized with %d tools.", len(self.tool_registry))

    def _seed_domain_knowledge(self) -> None:
        """Populate long-term memory with factory domain knowledge.

        Uses stable document IDs so repeated calls are idempotent (upserts).
        """
        mem = self.agent.long_term_memory
        docs: list[tuple[str, str, dict]] = [
            # --- Machine specifications ---
            (
                "factory-spec-machine-01",
                "Machine 01 (CNC Milling Center): Model X-400, installed 2019. "
                "Primary workload: precision aluminum milling. Typical runtime 16 h/day. "
                "Known issue: coolant pump seals wear every ~18 months.",
                {"type": "domain", "category": "machine_spec", "machine_id": "machine_01"},
            ),
            (
                "factory-spec-machine-02",
                "Machine 02 (Injection Molder): Model IM-220T, installed 2020. "
                "Primary workload: ABS and nylon part molding, cycle time ~45 s. "
                "Known issue: barrel heater zones drift after prolonged runs.",
                {"type": "domain", "category": "machine_spec", "machine_id": "machine_02"},
            ),
            (
                "factory-spec-machine-03",
                "Machine 03 (Robotic Welding Cell): Model RW-6A, installed 2021. "
                "Primary workload: steel frame welding, duty cycle 60%. "
                "Known issue: wire feed motor overheats above 35 °C ambient.",
                {"type": "domain", "category": "machine_spec", "machine_id": "machine_03"},
            ),
            (
                "factory-spec-machine-04",
                "Machine 04 (Automated Press Brake): Model PB-300, installed 2022. "
                "Primary workload: sheet metal bending up to 3 mm steel. "
                "Known issue: hydraulic oil viscosity drops in high-humidity conditions.",
                {"type": "domain", "category": "machine_spec", "machine_id": "machine_04"},
            ),
            # --- Sensor threshold reference ---
            (
                "factory-thresholds-temperature",
                "Temperature sensor thresholds: normal range 60–85 °C, "
                "warning below 60 °C or above 85 °C, critical below 40 °C or above 100 °C. "
                "Rapid rise >5 °C/min usually indicates cooling system failure.",
                {"type": "domain", "category": "sensor_reference"},
            ),
            (
                "factory-thresholds-vibration",
                "Vibration sensor thresholds: normal range 0.5–4.5 mm/s, "
                "critical above 7.0 mm/s. Sustained vibration above 5.0 mm/s indicates "
                "bearing wear or imbalance requiring inspection within 48 h.",
                {"type": "domain", "category": "sensor_reference"},
            ),
            (
                "factory-thresholds-pressure",
                "Pressure sensor thresholds: normal range 2.0–6.0 bar, "
                "critical below 0.5 bar or above 8.0 bar. Sudden pressure drops "
                "may indicate a line leak — shut down and inspect immediately.",
                {"type": "domain", "category": "sensor_reference"},
            ),
            (
                "factory-thresholds-humidity",
                "Humidity sensor thresholds: normal range 30–60%, "
                "critical below 10% or above 80%. High humidity accelerates "
                "corrosion and can cause electrical faults in control cabinets.",
                {"type": "domain", "category": "sensor_reference"},
            ),
            # --- Maintenance best practices ---
            (
                "factory-maintenance-schedule",
                "Preventive maintenance schedule: CNC machines — lubrication every 500 h, "
                "spindle alignment check every 2000 h. Injection molders — barrel and "
                "screw inspection every 1000 h. Welding cells — tip dress every 200 welds, "
                "full torch rebuild every 5000 welds. Press brakes — hydraulic oil "
                "change every 3000 h.",
                {"type": "domain", "category": "maintenance"},
            ),
            # --- Historical incidents ---
            (
                "factory-incident-2025-01",
                "Incident (Jan 2025): Machine 02 barrel zone 3 overheated to 112 °C "
                "due to a faulty thermocouple. Root cause: corroded connector. "
                "Resolution: replaced thermocouple and upgraded to shielded connectors "
                "on all zones. Downtime: 6 hours.",
                {"type": "domain", "category": "incident_history", "machine_id": "machine_02"},
            ),
            (
                "factory-incident-2024-08",
                "Incident (Aug 2024): Machine 01 coolant pump failed, causing spindle "
                "temperature to reach 98 °C. Emergency shutdown triggered automatically. "
                "Root cause: seal degradation. Resolution: replaced pump and added "
                "monthly seal inspection to preventive schedule. Downtime: 12 hours.",
                {"type": "domain", "category": "incident_history", "machine_id": "machine_01"},
            ),
        ]

        for doc_id, text, metadata in docs:
            mem.store(text=text, metadata=metadata, doc_id=doc_id)

        logger.info("Seeded %d domain knowledge documents into long-term memory.", len(docs))

    def _setup_langfuse_evaluators(self) -> None:
        """Register an LLM connection and evaluation rules in Langfuse.

        This enables LLM-as-a-Judge evaluations: the Langfuse worker will
        automatically score every new observation using the configured
        built-in evaluators (Helpfulness, Relevance, Hallucination, Toxicity).
        """
        tracer = self.agent.tracer
        if not tracer.enabled:
            return

        openai_key = os.getenv("OPENAI_API_KEY", "")
        if openai_key:
            tracer.setup_llm_connection(
                provider="openai",
                adapter="openai",
                api_key=openai_key,
                custom_models=["gpt-4.1-mini", "gpt-4.1"],
            )

        tracer.setup_evaluation_rules(
            evaluator_names=["Helpfulness", "Relevance", "Hallucination", "Toxicity"],
        )

    async def chat(self, message: str, thread_id: str = "factory_default") -> str:
        """Send a message to the factory agent."""
        return await self.agent.chat(message, thread_id=thread_id)

    async def run_monitoring_cycle(self) -> str:
        """Run a single automated monitoring cycle.

        The agent reads sensors, detects anomalies, and takes appropriate action.
        """
        prompt = (
            "Perform a routine monitoring check: "
            "1) Read all sensor data, "
            "2) Detect any anomalies, "
            "3) Send alerts for any warnings or critical issues, "
            "4) Recommend maintenance if needed. "
            "Provide a summary of the factory status."
        )
        return await self.agent.chat(prompt, thread_id="monitoring_cycle")

    def get_factory_status(self) -> dict:
        """Get current factory status from the simulator."""
        return {
            "machines": self.simulator.get_machine_status(),
            "active_alerts": self.alert_manager.get_alerts_summary(),
            "maintenance": self.maintenance_tool.get_maintenance_summary(),
            "pending_approvals": [
                {
                    "id": req.id,
                    "action": req.action_type,
                    "description": req.description,
                    "status": req.status.value,
                }
                for req in self.agent.human_in_loop.get_pending_requests()
            ],
        }

    async def shutdown(self) -> None:
        """Shutdown the agent and simulator."""
        self.simulator.stop()
        await self.agent.shutdown()
        logger.info("Factory Monitor Agent shut down.")
