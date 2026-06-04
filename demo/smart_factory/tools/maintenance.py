"""Tool for scheduling and managing factory maintenance tasks."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import uuid4

from pydantic import Field

from harness.tools.base import HarnessTool, ToolInput

logger = logging.getLogger(__name__)


class ScheduleMaintenanceInput(ToolInput):
    """Input schema for scheduling maintenance."""

    machine_id: str = Field(
        description="Machine ID to schedule maintenance for.",
    )
    maintenance_type: str = Field(
        description="Type: 'preventive', 'corrective', 'emergency', or 'inspection'.",
    )
    description: str = Field(
        description="Description of the maintenance task.",
    )
    priority: str = Field(
        default="medium",
        description="Priority: 'low', 'medium', 'high', or 'critical'.",
    )
    estimated_duration_hours: float = Field(
        default=2.0,
        description="Estimated time to complete in hours.",
    )


class MaintenanceTool(HarnessTool):
    """Schedules and tracks factory maintenance tasks.

    This tool requires human approval for emergency maintenance,
    as it may involve machine shutdowns.
    """

    name = "schedule_maintenance"
    description = (
        "Schedule a maintenance task for a factory machine. Supports preventive, "
        "corrective, emergency, and inspection types. Emergency maintenance requires "
        "human approval before execution. Returns the maintenance schedule entry."
    )
    input_schema = ScheduleMaintenanceInput
    requires_approval = True  # Human must approve maintenance actions

    def __init__(self) -> None:
        super().__init__()
        self.maintenance_log: list[dict[str, Any]] = []

    def execute(
        self,
        machine_id: str = "",
        maintenance_type: str = "preventive",
        description: str = "",
        priority: str = "medium",
        estimated_duration_hours: float = 2.0,
    ) -> str:
        """Schedule a maintenance task."""
        now = datetime.now(timezone.utc)

        # Calculate scheduled time based on priority
        delay_map = {
            "critical": timedelta(hours=0),
            "high": timedelta(hours=4),
            "medium": timedelta(days=1),
            "low": timedelta(days=7),
        }
        scheduled_time = now + delay_map.get(priority, timedelta(days=1))

        task = {
            "id": str(uuid4())[:8],
            "machine_id": machine_id,
            "type": maintenance_type,
            "description": description,
            "priority": priority,
            "status": "scheduled",
            "estimated_duration_hours": estimated_duration_hours,
            "created_at": now.isoformat(),
            "scheduled_for": scheduled_time.isoformat(),
            "requires_shutdown": maintenance_type in ("corrective", "emergency"),
        }

        self.maintenance_log.append(task)

        logger.info(
            "Maintenance scheduled: machine='%s', type='%s', priority='%s', scheduled='%s'",
            machine_id,
            maintenance_type,
            priority,
            scheduled_time.isoformat(),
        )

        return json.dumps(
            {
                "status": "maintenance_scheduled",
                "task": task,
                "note": (
                    "⚠️ This maintenance requires machine shutdown."
                    if task["requires_shutdown"]
                    else "Machine can remain operational during maintenance."
                ),
            },
            indent=2,
        )

    def get_scheduled_tasks(self, machine_id: Optional[str] = None) -> list[dict[str, Any]]:
        """Get all scheduled maintenance tasks."""
        tasks = [t for t in self.maintenance_log if t["status"] == "scheduled"]
        if machine_id:
            tasks = [t for t in tasks if t["machine_id"] == machine_id]
        return tasks

    def complete_task(self, task_id: str) -> bool:
        """Mark a maintenance task as completed."""
        for task in self.maintenance_log:
            if task["id"] == task_id:
                task["status"] = "completed"
                task["completed_at"] = datetime.now(timezone.utc).isoformat()
                return True
        return False

    def get_maintenance_summary(self) -> dict[str, Any]:
        """Get a summary of maintenance activities."""
        return {
            "total_tasks": len(self.maintenance_log),
            "scheduled": len([t for t in self.maintenance_log if t["status"] == "scheduled"]),
            "completed": len([t for t in self.maintenance_log if t["status"] == "completed"]),
            "by_type": {
                mtype: len([t for t in self.maintenance_log if t["type"] == mtype])
                for mtype in ("preventive", "corrective", "emergency", "inspection")
            },
        }
