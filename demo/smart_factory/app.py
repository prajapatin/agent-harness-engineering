"""FastAPI server for the Smart Factory IoT Monitor demo.

Provides REST endpoints for sensor data, agent chat, alerts, and
WebSocket for live sensor updates.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from harness.core.config import HarnessConfig
from harness.core.event_bus import EventBus, create_event_bus
from demo.smart_factory.agent import FactoryMonitorAgent
from demo.smart_factory.config import FactoryConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Global state
factory_agent: FactoryMonitorAgent | None = None
event_bus: EventBus | None = None
ws_clients: set[WebSocket] = set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: start simulator and agent, shutdown gracefully."""
    global factory_agent

    config = HarnessConfig()

    global event_bus
    event_bus = create_event_bus(
        backend=config.event_bus_backend,
        redis_url=config.redis_url,
        redis_channel=config.redis_channel,
    )

    factory_config = FactoryConfig(
        sensor_interval_seconds=config.factory_sensor_interval_seconds,
        anomaly_probability=config.factory_anomaly_probability,
    )

    factory_agent = FactoryMonitorAgent(
        harness_config=config,
        factory_config=factory_config,
    )

    await factory_agent.initialize()

    # Register WebSocket broadcast callback
    factory_agent.simulator.on_reading(broadcast_readings)

    # Start simulator in background
    simulator_task = asyncio.create_task(factory_agent.simulator.start())

    logger.info("Smart Factory demo started.")
    yield

    # Shutdown
    factory_agent.simulator.stop()
    simulator_task.cancel()
    await factory_agent.shutdown()
    if event_bus:
        await event_bus.shutdown()
    logger.info("Smart Factory demo stopped.")


app = FastAPI(
    title="Smart Factory IoT Monitor",
    description="Agent harness-powered factory monitoring with AI-driven anomaly detection.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Request/Response Models ---

class ChatRequest(BaseModel):
    message: str
    thread_id: str = "default"


class ChatResponse(BaseModel):
    response: str
    thread_id: str


class ApprovalAction(BaseModel):
    action: str  # "approve" or "reject"
    reason: str = ""


class MemorySearchRequest(BaseModel):
    query: str
    n_results: int = 10


# --- REST Endpoints ---

@app.get("/")
async def root():
    return {
        "service": "Smart Factory IoT Monitor",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/api/status")
async def get_factory_status():
    """Get comprehensive factory status including machines, alerts, and maintenance."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    return factory_agent.get_factory_status()


@app.get("/api/threads")
async def list_threads():
    """List all conversation thread IDs."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    threads = await factory_agent.agent.short_term_memory.list_threads()
    return {"threads": threads}


@app.get("/api/threads/{thread_id}")
async def get_thread_history(thread_id: str):
    """Get full conversation history for a thread."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    messages = await factory_agent.agent.short_term_memory.get_thread_history(thread_id)
    return {"thread_id": thread_id, "messages": messages}


# --- Memory endpoints ---

@app.get("/api/memory")
async def get_memory():
    """Get long-term memory stats and all stored documents."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    mem = factory_agent.agent.long_term_memory
    total = mem.count()

    # Fetch all documents (ChromaDB get with no IDs returns everything)
    all_docs = mem.collection.get(include=["documents", "metadatas"])
    documents = []
    type_counts: dict[str, int] = {}
    for i, doc_id in enumerate(all_docs["ids"]):
        meta = all_docs["metadatas"][i] if all_docs["metadatas"] else {}
        doc_type = meta.get("type", "unknown")
        type_counts[doc_type] = type_counts.get(doc_type, 0) + 1
        documents.append({
            "id": doc_id,
            "document": all_docs["documents"][i] if all_docs["documents"] else "",
            "metadata": meta,
        })

    return {
        "total": total,
        "by_type": type_counts,
        "documents": documents,
    }


@app.post("/api/memory/search")
async def search_memory(request: MemorySearchRequest):
    """Semantic search over long-term memory."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    mem = factory_agent.agent.long_term_memory
    if mem.count() == 0:
        return {"results": []}

    results = mem.query(
        query_text=request.query,
        n_results=min(request.n_results, mem.count()),
    )
    return {"results": results}


@app.delete("/api/memory/{doc_id}")
async def delete_memory(doc_id: str):
    """Delete a specific document from long-term memory."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    try:
        factory_agent.agent.long_term_memory.delete(doc_id)
        return {"status": "deleted", "id": doc_id}
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/sensors")
async def get_sensor_data(machine_id: str | None = None):
    """Get current sensor readings, optionally filtered by machine."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    status = factory_agent.simulator.get_machine_status()
    if machine_id:
        if machine_id not in status:
            raise HTTPException(status_code=404, detail=f"Unknown machine: {machine_id}")
        return {machine_id: status[machine_id]}
    return status


@app.get("/api/sensors/history")
async def get_sensor_history(machine_id: str | None = None):
    """Get recent sensor reading history."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    readings = factory_agent.simulator.get_latest_readings(machine_id)
    return {"readings": [r.to_dict() for r in readings]}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Chat with the factory monitoring agent."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    try:
        response = await factory_agent.chat(request.message, thread_id=request.thread_id)

        # If new approval requests were created, notify via SSE
        pending = factory_agent.agent.human_in_loop.get_pending_requests()
        if pending and event_bus:
            await event_bus.publish("approval_required", {
                "count": len(pending),
                "thread_id": request.thread_id,
                "requests": [
                    {"id": r.id, "action_type": r.action_type, "description": r.description}
                    for r in pending
                ],
            })

        return ChatResponse(response=response, thread_id=request.thread_id)
    except Exception as e:
        logger.error("Chat error: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/monitor")
async def run_monitoring_cycle():
    """Trigger a manual monitoring cycle."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    try:
        result = await factory_agent.run_monitoring_cycle()
        return {"status": "completed", "report": result}
    except Exception as e:
        logger.error("Monitoring cycle error: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/alerts")
async def get_alerts():
    """Get all active alerts."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    return {
        "alerts": factory_agent.alert_manager.get_active_alerts(),
        "summary": factory_agent.alert_manager.get_alerts_summary(),
    }


@app.post("/api/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: str):
    """Acknowledge an alert."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    success = factory_agent.alert_manager.acknowledge_alert(alert_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Alert not found: {alert_id}")
    return {"status": "acknowledged", "alert_id": alert_id}


@app.get("/api/maintenance")
async def get_maintenance():
    """Get maintenance tasks and summary."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    return {
        "tasks": factory_agent.maintenance_tool.get_scheduled_tasks(),
        "summary": factory_agent.maintenance_tool.get_maintenance_summary(),
    }


@app.get("/api/approvals")
async def get_pending_approvals():
    """Get pending human approval requests."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    requests = factory_agent.agent.human_in_loop.get_pending_requests()
    return {
        "pending": [
            {
                "id": r.id,
                "action_type": r.action_type,
                "description": r.description,
                "details": r.details,
                "thread_id": r.thread_id,
                "created_at": r.created_at.isoformat(),
            }
            for r in requests
        ]
    }


@app.post("/api/approvals/{request_id}")
async def handle_approval(request_id: str, action: ApprovalAction):
    """Approve or reject a pending approval request, then resume the agent."""
    if not factory_agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    try:
        approved = action.action == "approve"

        # Look up the request BEFORE resolving to capture the thread_id
        req_obj = factory_agent.agent.human_in_loop.get_request(request_id)
        if not req_obj:
            raise HTTPException(status_code=404, detail=f"Unknown request: {request_id}")
        thread_id = req_obj.thread_id

        if approved:
            result = factory_agent.agent.human_in_loop.approve(request_id)
        elif action.action == "reject":
            result = factory_agent.agent.human_in_loop.reject(request_id, reason=action.reason)
        else:
            raise HTTPException(status_code=400, detail="Action must be 'approve' or 'reject'")

        # Log to Langfuse
        factory_agent.agent.tracer.log_event(
            name="approval_resolved",
            level="DEFAULT",
            input={"request_id": request_id, "action": action.action},
            output={"status": result.status.value},
            metadata={"reason": action.reason, "thread_id": thread_id},
        )

        # Notify SSE subscribers of the decision
        if event_bus:
            await event_bus.publish("approval_resolved", {
                "request_id": request_id,
                "decision": action.action,
                "thread_id": thread_id,
            })

        # If no more pending requests, fire-and-forget the agent resume
        remaining_pending = factory_agent.agent.human_in_loop.get_pending_requests()
        if not remaining_pending:
            asyncio.create_task(_resume_agent_after_approval(approved, thread_id))

        return {
            "status": result.status.value,
            "request_id": request_id,
            "thread_id": thread_id,
            "agent_resuming": not remaining_pending,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


async def _resume_agent_after_approval(approved: bool, thread_id: str | None = None) -> None:
    """Background task: resume the agent on the originating thread and push the result via SSE."""
    if not factory_agent or not event_bus:
        return
    resume_thread = thread_id or "factory_default"
    try:
        await event_bus.publish("agent_resuming", {
            "status": "running",
            "thread_id": resume_thread,
        })
        response = await factory_agent.agent.resume_after_approval(
            thread_id=resume_thread,
            approved=approved,
        )
        await event_bus.publish("agent_resumed", {
            "status": "completed",
            "response": response,
            "approved": approved,
            "thread_id": resume_thread,
        })
    except Exception as e:
        logger.error("Agent resume failed: %s", e)
        await event_bus.publish("agent_resumed", {
            "status": "error",
            "error": str(e),
            "thread_id": resume_thread,
        })


@app.get("/api/events")
async def sse_events(request: Request):
    """Server-Sent Events endpoint for real-time agent notifications."""
    if not event_bus:
        raise HTTPException(status_code=503, detail="Event bus not initialized")

    async def event_generator():
        async for payload in event_bus.subscribe():
            if await request.is_disconnected():
                break
            yield {"data": payload}

    return EventSourceResponse(event_generator())


# --- WebSocket for Live Sensor Data ---


async def broadcast_readings(readings):
    """Broadcast new sensor readings to all connected WebSocket clients."""
    global ws_clients

    if not ws_clients:
        return

    data = json.dumps({
        "type": "sensor_update",
        "readings": [r.to_dict() for r in readings],
    })

    disconnected = set()
    for ws in ws_clients:
        try:
            await ws.send_text(data)
        except Exception:
            disconnected.add(ws)

    ws_clients -= disconnected


@app.websocket("/ws/sensors")
async def websocket_sensor_feed(websocket: WebSocket):
    """WebSocket endpoint for real-time sensor data streaming."""
    await websocket.accept()
    ws_clients.add(websocket)
    logger.info("WebSocket client connected. Total: %d", len(ws_clients))

    try:
        while True:
            # Keep connection alive; client can send messages too
            data = await websocket.receive_text()
            # Echo back or handle client commands
            if data == "status":
                if factory_agent:
                    status = factory_agent.get_factory_status()
                    await websocket.send_text(json.dumps({"type": "status", "data": status}))
    except WebSocketDisconnect:
        ws_clients.discard(websocket)
        logger.info("WebSocket client disconnected. Total: %d", len(ws_clients))


# --- Entry Point ---

if __name__ == "__main__":
    import uvicorn

    config = HarnessConfig()
    uvicorn.run(
        "demo.smart_factory.app:app",
        host=config.fastapi_host,
        port=config.fastapi_port,
        reload=True,
    )
