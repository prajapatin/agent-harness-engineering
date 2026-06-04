"""Smart Factory demo-specific configuration."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SensorConfig:
    """Configuration for a single IoT sensor."""

    name: str
    unit: str
    normal_min: float
    normal_max: float
    critical_min: float
    critical_max: float
    noise_std: float = 0.5


# Default sensor configurations for a factory environment
TEMPERATURE_SENSOR = SensorConfig(
    name="temperature",
    unit="°C",
    normal_min=60.0,
    normal_max=85.0,
    critical_min=40.0,
    critical_max=100.0,
    noise_std=1.5,
)

VIBRATION_SENSOR = SensorConfig(
    name="vibration",
    unit="mm/s",
    normal_min=0.5,
    normal_max=4.5,
    critical_min=0.0,
    critical_max=7.0,
    noise_std=0.3,
)

PRESSURE_SENSOR = SensorConfig(
    name="pressure",
    unit="bar",
    normal_min=2.0,
    normal_max=6.0,
    critical_min=0.5,
    critical_max=8.0,
    noise_std=0.2,
)

HUMIDITY_SENSOR = SensorConfig(
    name="humidity",
    unit="%",
    normal_min=30.0,
    normal_max=60.0,
    critical_min=10.0,
    critical_max=80.0,
    noise_std=2.0,
)

DEFAULT_SENSORS = [TEMPERATURE_SENSOR, VIBRATION_SENSOR, PRESSURE_SENSOR, HUMIDITY_SENSOR]


@dataclass
class FactoryConfig:
    """Configuration for the smart factory demo."""

    factory_name: str = "Smart Factory Alpha"
    num_machines: int = 4
    sensors: list[SensorConfig] = field(default_factory=lambda: DEFAULT_SENSORS.copy())
    sensor_interval_seconds: float = 2.0
    anomaly_probability: float = 0.05
    alert_cooldown_seconds: float = 30.0
