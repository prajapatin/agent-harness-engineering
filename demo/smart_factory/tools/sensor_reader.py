"""Tool for reading IoT sensor data from the factory simulator."""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import Field

from harness.tools.base import HarnessTool, ToolInput


class SensorReaderInput(ToolInput):
    """Input schema for the sensor reader tool."""

    machine_id: Optional[str] = Field(
        default=None,
        description="Machine ID to read sensors from (e.g., 'machine_01'). If None, reads all machines.",
    )
    sensor_name: Optional[str] = Field(
        default=None,
        description="Specific sensor to read (e.g., 'temperature', 'vibration', 'pressure', 'humidity'). If None, reads all sensors.",
    )


class SensorReaderTool(HarnessTool):
    """Reads current sensor data from factory machines."""

    name = "read_sensors"
    description = (
        "Read current IoT sensor data from factory machines. "
        "Can filter by machine_id and/or sensor_name. "
        "Returns JSON with sensor values, units, and anomaly status."
    )
    input_schema = SensorReaderInput
    requires_approval = False

    def __init__(self, simulator: Any) -> None:
        super().__init__()
        self.simulator = simulator

    def execute(self, machine_id: Optional[str] = None, sensor_name: Optional[str] = None) -> str:
        """Read sensor data from the simulator."""
        status = self.simulator.get_machine_status()

        if machine_id:
            if machine_id not in status:
                return json.dumps({"error": f"Unknown machine: {machine_id}"})
            status = {machine_id: status[machine_id]}

        # Filter by sensor name if specified
        if sensor_name:
            filtered = {}
            for mid, mdata in status.items():
                sensors = mdata.get("sensors", {})
                if sensor_name in sensors:
                    filtered[mid] = {
                        "sensors": {sensor_name: sensors[sensor_name]},
                        "health": mdata["health"],
                        "recent_anomalies": mdata["recent_anomalies"],
                    }
            status = filtered

        if not status:
            return json.dumps({"message": "No matching sensor data found."})

        return json.dumps(status, indent=2)
