"""Tool for detecting anomalies in factory sensor data."""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import Field

from harness.tools.base import HarnessTool, ToolInput


class AnomalyDetectorInput(ToolInput):
    """Input schema for the anomaly detector tool."""

    machine_id: Optional[str] = Field(
        default=None,
        description="Specific machine to check. If None, checks all machines.",
    )
    threshold: str = Field(
        default="normal",
        description="Detection sensitivity: 'normal' (outside normal range) or 'critical' (outside critical range).",
    )


class AnomalyDetectorTool(HarnessTool):
    """Detects anomalies in factory sensor readings by comparing values against configured thresholds."""

    name = "detect_anomalies"
    description = (
        "Analyze factory sensor data for anomalies. Compares current sensor values "
        "against normal and critical thresholds. Returns a list of detected anomalies "
        "with severity levels and recommended actions."
    )
    input_schema = AnomalyDetectorInput
    requires_approval = False

    def __init__(self, simulator: Any) -> None:
        super().__init__()
        self.simulator = simulator

    def execute(self, machine_id: Optional[str] = None, threshold: str = "normal") -> str:
        """Detect anomalies in current sensor readings."""
        from demo.smart_factory.config import DEFAULT_SENSORS

        sensor_configs = {s.name: s for s in DEFAULT_SENSORS}
        status = self.simulator.get_machine_status()

        if machine_id:
            if machine_id not in status:
                return json.dumps({"error": f"Unknown machine: {machine_id}"})
            status = {machine_id: status[machine_id]}

        anomalies = []

        for mid, mdata in status.items():
            for sensor_name, sensor_data in mdata.get("sensors", {}).items():
                config = sensor_configs.get(sensor_name)
                if not config:
                    continue

                value = sensor_data["value"]
                severity = "normal"
                details = None

                if threshold == "critical":
                    if value < config.critical_min or value > config.critical_max:
                        severity = "critical"
                        details = (
                            f"Value {value}{config.unit} is outside critical range "
                            f"[{config.critical_min}, {config.critical_max}]"
                        )
                else:
                    if value < config.critical_min or value > config.critical_max:
                        severity = "critical"
                        details = (
                            f"Value {value}{config.unit} is outside critical range "
                            f"[{config.critical_min}, {config.critical_max}]"
                        )
                    elif value < config.normal_min or value > config.normal_max:
                        severity = "warning"
                        details = (
                            f"Value {value}{config.unit} is outside normal range "
                            f"[{config.normal_min}, {config.normal_max}]"
                        )

                if details:
                    action = self._recommend_action(severity, sensor_name)
                    anomalies.append(
                        {
                            "machine_id": mid,
                            "sensor": sensor_name,
                            "value": value,
                            "unit": config.unit,
                            "severity": severity,
                            "details": details,
                            "recommended_action": action,
                        }
                    )

        if not anomalies:
            return json.dumps(
                {"status": "ok", "message": "No anomalies detected. All sensors within normal range."}
            )

        return json.dumps(
            {
                "status": "anomalies_detected",
                "count": len(anomalies),
                "anomalies": anomalies,
            },
            indent=2,
        )

    @staticmethod
    def _recommend_action(severity: str, sensor_name: str) -> str:
        """Generate a recommended action based on severity and sensor type."""
        if severity == "critical":
            actions = {
                "temperature": "URGENT: Initiate emergency cooling. Consider machine shutdown.",
                "vibration": "URGENT: Stop machine immediately. Inspect bearings and alignment.",
                "pressure": "URGENT: Check for leaks. Relieve pressure or shut down line.",
                "humidity": "URGENT: Activate dehumidification. Check for water ingress.",
            }
        else:
            actions = {
                "temperature": "Monitor closely. Schedule preventive cooling system check.",
                "vibration": "Schedule vibration analysis. Check mounting bolts.",
                "pressure": "Check pressure regulators. Monitor for trends.",
                "humidity": "Adjust HVAC settings. Check seals and enclosures.",
            }
        return actions.get(sensor_name, "Investigate and monitor.")
