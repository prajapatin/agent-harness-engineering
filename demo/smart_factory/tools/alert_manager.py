"""Tool for managing factory alerts and notifications."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from pydantic import Field

from harness.tools.base import HarnessTool, ToolInput

logger = logging.getLogger(__name__)


class SendAlertInput(ToolInput):
    """Input schema for sending an alert."""

    severity: str = Field(
        description="Alert severity: 'info', 'warning', 'critical', or 'emergency'.",
    )
    machine_id: str = Field(
        description="Machine ID the alert is about.",
    )
    message: str = Field(
        description="Human-readable alert message describing the issue.",
    )
    recommended_action: str = Field(
        default="",
        description="Recommended action to resolve the issue.",
    )


class AlertManagerTool(HarnessTool):
    """Sends and manages factory alerts for anomalous conditions."""

    name = "send_alert"
    description = (
        "Send a factory alert notification. Creates a timestamped alert record "
        "with severity level, affected machine, description, and recommended action. "
        "Use this when sensor anomalies require operator attention."
    )
    input_schema = SendAlertInput
    requires_approval = False

    def __init__(self) -> None:
        super().__init__()
        self.alerts: list[dict[str, Any]] = []

    def execute(
        self,
        severity: str = "warning",
        machine_id: str = "",
        message: str = "",
        recommended_action: str = "",
    ) -> str:
        """Send an alert and store it in the alert log."""
        alert = {
            "id": str(uuid4())[:8],
            "severity": severity,
            "machine_id": machine_id,
            "message": message,
            "recommended_action": recommended_action,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "acknowledged": False,
        }

        self.alerts.append(alert)
        logger.warning("FACTORY ALERT [%s] %s: %s", severity.upper(), machine_id, message)

        return json.dumps(
            {
                "status": "alert_sent",
                "alert": alert,
                "total_active_alerts": len([a for a in self.alerts if not a["acknowledged"]]),
            },
            indent=2,
        )

    def get_active_alerts(self) -> list[dict[str, Any]]:
        """Return all unacknowledged alerts."""
        return [a for a in self.alerts if not a["acknowledged"]]

    def acknowledge_alert(self, alert_id: str) -> bool:
        """Mark an alert as acknowledged."""
        for alert in self.alerts:
            if alert["id"] == alert_id:
                alert["acknowledged"] = True
                return True
        return False

    def get_alerts_summary(self) -> dict[str, Any]:
        """Get a summary of all alerts."""
        active = [a for a in self.alerts if not a["acknowledged"]]
        return {
            "total_alerts": len(self.alerts),
            "active_alerts": len(active),
            "by_severity": {
                "emergency": len([a for a in active if a["severity"] == "emergency"]),
                "critical": len([a for a in active if a["severity"] == "critical"]),
                "warning": len([a for a in active if a["severity"] == "warning"]),
                "info": len([a for a in active if a["severity"] == "info"]),
            },
        }
