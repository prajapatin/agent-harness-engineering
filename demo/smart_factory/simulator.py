"""IoT sensor data simulator for the Smart Factory demo.

Generates realistic streaming sensor data with configurable anomaly injection.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

from demo.smart_factory.config import FactoryConfig, SensorConfig

logger = logging.getLogger(__name__)


@dataclass
class SensorReading:
    """A single sensor reading from a factory machine."""

    machine_id: str
    sensor_name: str
    value: float
    unit: str
    timestamp: str
    is_anomaly: bool = False
    anomaly_type: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "machine_id": self.machine_id,
            "sensor_name": self.sensor_name,
            "value": round(self.value, 2),
            "unit": self.unit,
            "timestamp": self.timestamp,
            "is_anomaly": self.is_anomaly,
            "anomaly_type": self.anomaly_type,
        }


class FactorySimulator:
    """Simulates a factory floor with multiple machines and sensors.

    Each machine has multiple sensors that produce readings at regular intervals.
    Anomalies are injected randomly based on configured probability.
    """

    def __init__(self, config: Optional[FactoryConfig] = None) -> None:
        self.config = config or FactoryConfig()
        self._running = False
        self._readings_buffer: list[SensorReading] = []
        self._max_buffer_size = 1000
        self._callbacks: list = []

        # Internal state per machine-sensor
        self._sensor_states: dict[str, float] = {}
        self._initialize_states()

    def _initialize_states(self) -> None:
        """Initialize sensor states to normal midpoint values."""
        for machine_idx in range(self.config.num_machines):
            machine_id = f"machine_{machine_idx + 1:02d}"
            for sensor in self.config.sensors:
                key = f"{machine_id}_{sensor.name}"
                midpoint = (sensor.normal_min + sensor.normal_max) / 2
                self._sensor_states[key] = midpoint

    def on_reading(self, callback) -> None:
        """Register a callback for new sensor readings."""
        self._callbacks.append(callback)

    def _generate_reading(
        self,
        machine_id: str,
        sensor: SensorConfig,
        inject_anomaly: bool = False,
    ) -> SensorReading:
        """Generate a single sensor reading with optional anomaly injection."""
        key = f"{machine_id}_{sensor.name}"
        current_value = self._sensor_states[key]

        if inject_anomaly:
            anomaly_type = random.choice(["spike", "drift", "dropout"])

            if anomaly_type == "spike":
                # Sudden spike above or below critical thresholds
                direction = random.choice([-1, 1])
                value = (
                    sensor.critical_max + random.uniform(1, 5)
                    if direction > 0
                    else sensor.critical_min - random.uniform(1, 5)
                )
            elif anomaly_type == "drift":
                # Gradual drift toward critical range
                drift = random.uniform(2, 5) * random.choice([-1, 1])
                value = current_value + drift
            else:  # dropout
                # Sensor reads zero or near-zero
                value = random.uniform(0, 0.1)

            self._sensor_states[key] = value
            return SensorReading(
                machine_id=machine_id,
                sensor_name=sensor.name,
                value=value,
                unit=sensor.unit,
                timestamp=datetime.now(timezone.utc).isoformat(),
                is_anomaly=True,
                anomaly_type=anomaly_type,
            )

        # Normal reading: random walk around current value
        noise = np.random.normal(0, sensor.noise_std)
        new_value = current_value + noise

        # Mean-revert toward normal range midpoint
        midpoint = (sensor.normal_min + sensor.normal_max) / 2
        reversion_strength = 0.1
        new_value += (midpoint - new_value) * reversion_strength

        # Clamp to reasonable physical bounds
        new_value = max(sensor.critical_min * 0.5, min(sensor.critical_max * 1.5, new_value))

        self._sensor_states[key] = new_value

        # Check if reading naturally fell outside normal range
        is_anomaly = new_value < sensor.normal_min or new_value > sensor.normal_max

        return SensorReading(
            machine_id=machine_id,
            sensor_name=sensor.name,
            value=new_value,
            unit=sensor.unit,
            timestamp=datetime.now(timezone.utc).isoformat(),
            is_anomaly=is_anomaly,
            anomaly_type="natural_drift" if is_anomaly else None,
        )

    def generate_batch(self) -> list[SensorReading]:
        """Generate a single batch of readings for all machines and sensors."""
        readings = []

        for machine_idx in range(self.config.num_machines):
            machine_id = f"machine_{machine_idx + 1:02d}"

            for sensor in self.config.sensors:
                inject = random.random() < self.config.anomaly_probability
                reading = self._generate_reading(machine_id, sensor, inject_anomaly=inject)
                readings.append(reading)

        return readings

    async def start(self) -> None:
        """Start the continuous sensor data generation loop."""
        self._running = True
        logger.info(
            "Factory simulator started: %d machines, %d sensors each, interval=%.1fs",
            self.config.num_machines,
            len(self.config.sensors),
            self.config.sensor_interval_seconds,
        )

        while self._running:
            batch = self.generate_batch()

            # Buffer readings
            self._readings_buffer.extend(batch)
            if len(self._readings_buffer) > self._max_buffer_size:
                self._readings_buffer = self._readings_buffer[-self._max_buffer_size :]

            # Notify callbacks
            for callback in self._callbacks:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(batch)
                    else:
                        callback(batch)
                except Exception as e:
                    logger.error("Callback error: %s", e)

            await asyncio.sleep(self.config.sensor_interval_seconds)

    def stop(self) -> None:
        """Stop the simulator."""
        self._running = False
        logger.info("Factory simulator stopped.")

    def get_latest_readings(self, machine_id: Optional[str] = None) -> list[SensorReading]:
        """Get the most recent readings, optionally filtered by machine."""
        if machine_id:
            return [r for r in self._readings_buffer[-50:] if r.machine_id == machine_id]
        return self._readings_buffer[-50:]

    def get_machine_status(self) -> dict[str, dict[str, Any]]:
        """Get current status summary for all machines."""
        status = {}
        for machine_idx in range(self.config.num_machines):
            machine_id = f"machine_{machine_idx + 1:02d}"
            machine_readings = [
                r for r in self._readings_buffer[-20:] if r.machine_id == machine_id
            ]
            anomaly_count = sum(1 for r in machine_readings if r.is_anomaly)

            sensor_values = {}
            for sensor in self.config.sensors:
                key = f"{machine_id}_{sensor.name}"
                sensor_values[sensor.name] = {
                    "value": round(self._sensor_states.get(key, 0), 2),
                    "unit": sensor.unit,
                }

            status[machine_id] = {
                "sensors": sensor_values,
                "recent_anomalies": anomaly_count,
                "health": "critical" if anomaly_count > 3 else "warning" if anomaly_count > 0 else "healthy",
            }

        return status
