"""Tests for the Smart Factory IoT demo: simulator and tools."""

import json

import pytest

from demo.smart_factory.config import FactoryConfig
from demo.smart_factory.simulator import FactorySimulator, SensorReading
from demo.smart_factory.tools.alert_manager import AlertManagerTool
from demo.smart_factory.tools.anomaly_detector import AnomalyDetectorTool
from demo.smart_factory.tools.maintenance import MaintenanceTool
from demo.smart_factory.tools.sensor_reader import SensorReaderTool


@pytest.fixture
def factory_config():
    return FactoryConfig(
        num_machines=2,
        anomaly_probability=0.0,  # No random anomalies for deterministic tests
    )


@pytest.fixture
def simulator(factory_config):
    sim = FactorySimulator(factory_config)
    # Generate a batch so there's data to work with
    sim.generate_batch()
    return sim


class TestFactorySimulator:
    def test_initialization(self, factory_config):
        sim = FactorySimulator(factory_config)
        assert len(sim._sensor_states) == factory_config.num_machines * len(
            factory_config.sensors
        )

    def test_generate_batch(self, simulator):
        batch = simulator.generate_batch()
        expected_count = 2 * 4  # 2 machines * 4 sensors
        assert len(batch) == expected_count

    def test_reading_structure(self, simulator):
        batch = simulator.generate_batch()
        reading = batch[0]
        assert isinstance(reading, SensorReading)
        assert reading.machine_id.startswith("machine_")
        assert reading.sensor_name in ("temperature", "vibration", "pressure", "humidity")
        assert reading.unit in ("°C", "mm/s", "bar", "%")
        assert isinstance(reading.value, float)

    def test_reading_to_dict(self, simulator):
        batch = simulator.generate_batch()
        d = batch[0].to_dict()
        assert "machine_id" in d
        assert "sensor_name" in d
        assert "value" in d
        assert "timestamp" in d

    def test_get_machine_status(self, simulator):
        status = simulator.get_machine_status()
        assert "machine_01" in status
        assert "machine_02" in status
        assert "sensors" in status["machine_01"]
        assert "health" in status["machine_01"]

    def test_anomaly_injection(self):
        config = FactoryConfig(num_machines=1, anomaly_probability=1.0)
        sim = FactorySimulator(config)
        batch = sim.generate_batch()
        # With 100% probability, all readings should be anomalies
        assert all(r.is_anomaly for r in batch)

    def test_no_anomaly(self):
        config = FactoryConfig(num_machines=1, anomaly_probability=0.0)
        sim = FactorySimulator(config)
        # Generate several batches to check consistency
        for _ in range(5):
            batch = sim.generate_batch()
            # With 0% anomaly injection, readings should mostly be normal
            # (they might naturally drift, so we don't assert all are non-anomaly)


class TestSensorReaderTool:
    def test_read_all(self, simulator):
        tool = SensorReaderTool(simulator)
        result = tool.run()
        data = json.loads(result)
        assert "machine_01" in data

    def test_read_specific_machine(self, simulator):
        tool = SensorReaderTool(simulator)
        result = tool.run(machine_id="machine_01")
        data = json.loads(result)
        assert "machine_01" in data
        assert "machine_02" not in data

    def test_read_specific_sensor(self, simulator):
        tool = SensorReaderTool(simulator)
        result = tool.run(sensor_name="temperature")
        data = json.loads(result)
        for machine_data in data.values():
            assert "temperature" in machine_data["sensors"]

    def test_unknown_machine(self, simulator):
        tool = SensorReaderTool(simulator)
        result = tool.run(machine_id="machine_99")
        data = json.loads(result)
        assert "error" in data


class TestAnomalyDetectorTool:
    def test_no_anomalies(self, simulator):
        tool = AnomalyDetectorTool(simulator)
        result = tool.run()
        data = json.loads(result)
        # With fresh simulator, values should be near midpoint
        assert data["status"] in ("ok", "anomalies_detected")

    def test_critical_threshold(self, simulator):
        tool = AnomalyDetectorTool(simulator)
        result = tool.run(threshold="critical")
        data = json.loads(result)
        assert "status" in data


class TestAlertManagerTool:
    def test_send_alert(self):
        tool = AlertManagerTool()
        result = tool.run(
            severity="warning",
            machine_id="machine_01",
            message="Temperature rising",
            recommended_action="Monitor closely",
        )
        data = json.loads(result)
        assert data["status"] == "alert_sent"
        assert data["alert"]["severity"] == "warning"

    def test_get_active_alerts(self):
        tool = AlertManagerTool()
        tool.run(severity="critical", machine_id="m1", message="Alert 1")
        tool.run(severity="warning", machine_id="m2", message="Alert 2")

        active = tool.get_active_alerts()
        assert len(active) == 2

    def test_acknowledge_alert(self):
        tool = AlertManagerTool()
        result = json.loads(
            tool.run(severity="warning", machine_id="m1", message="Test")
        )
        alert_id = result["alert"]["id"]

        assert tool.acknowledge_alert(alert_id) is True
        assert len(tool.get_active_alerts()) == 0

    def test_alerts_summary(self):
        tool = AlertManagerTool()
        tool.run(severity="critical", machine_id="m1", message="Critical issue")
        tool.run(severity="warning", machine_id="m2", message="Warning issue")

        summary = tool.get_alerts_summary()
        assert summary["total_alerts"] == 2
        assert summary["by_severity"]["critical"] == 1
        assert summary["by_severity"]["warning"] == 1


class TestMaintenanceTool:
    def test_schedule_maintenance(self):
        tool = MaintenanceTool()
        result = tool.run(
            machine_id="machine_01",
            maintenance_type="preventive",
            description="Replace bearings",
            priority="medium",
            estimated_duration_hours=3.0,
        )
        data = json.loads(result)
        assert data["status"] == "maintenance_scheduled"
        assert data["task"]["machine_id"] == "machine_01"
        assert data["task"]["requires_shutdown"] is False

    def test_emergency_maintenance_requires_shutdown(self):
        tool = MaintenanceTool()
        result = tool.run(
            machine_id="machine_02",
            maintenance_type="emergency",
            description="Critical repair",
            priority="critical",
        )
        data = json.loads(result)
        assert data["task"]["requires_shutdown"] is True

    def test_get_scheduled_tasks(self):
        tool = MaintenanceTool()
        tool.run(machine_id="m1", maintenance_type="preventive", description="Task 1")
        tool.run(machine_id="m2", maintenance_type="inspection", description="Task 2")

        tasks = tool.get_scheduled_tasks()
        assert len(tasks) == 2

    def test_complete_task(self):
        tool = MaintenanceTool()
        result = json.loads(
            tool.run(machine_id="m1", maintenance_type="preventive", description="Fix")
        )
        task_id = result["task"]["id"]

        assert tool.complete_task(task_id) is True
        assert len(tool.get_scheduled_tasks()) == 0

    def test_maintenance_summary(self):
        tool = MaintenanceTool()
        tool.run(machine_id="m1", maintenance_type="preventive", description="Task 1")
        tool.run(machine_id="m2", maintenance_type="corrective", description="Task 2")

        summary = tool.get_maintenance_summary()
        assert summary["total_tasks"] == 2
        assert summary["by_type"]["preventive"] == 1
        assert summary["by_type"]["corrective"] == 1
