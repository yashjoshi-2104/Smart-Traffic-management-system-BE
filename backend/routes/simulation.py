# backend/routes/simulation.py
"""
Simulation lifecycle, configuration, and speed control endpoints.
Steps SUMO on a worker thread (asyncio.to_thread) and pushes telemetry snapshots
directly to WebSocket clients without polling TraCI on the event loop.
"""

import asyncio
import time
from fastapi import APIRouter, HTTPException, Request

from config import WS_BROADCAST_INTERVAL
from models import (
    MessageResponse,
    NetworkConfigRequest,
    SimulationStatus,
    SpeedRequest,
    StartSimulationRequest,
)
from networks import NETWORK_CONFIGS, get_network_catalog
from services.dual_sim_manager import DualSimManager
from services.websocket_handler import ws_manager
import state

router = APIRouter(prefix="/api/simulation", tags=["simulation"])


async def cancel_simulation_task(app) -> None:
    """Cancel and await any running simulation loop task cleanly."""
    task = getattr(app.state, "sim_task", None)
    app.state.sim_task = None
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


async def _simulation_loop(app) -> None:
    """
    Continuously step both SUMO instances on a worker thread while active
    and emit one immutable WebSocket telemetry snapshot per broadcast interval.
    """
    print("▶ Simulation loop started")
    last_broadcast = 0.0

    try:
        while True:
            manager = getattr(app.state, "dual_sim_manager", None)
            if not manager or not manager.is_running:
                break

            now = time.monotonic()
            should_broadcast = (
                len(ws_manager.active_connections) > 0
                and (now - last_broadcast) >= WS_BROADCAST_INTERVAL
            )

            try:
                _, _, payload = await asyncio.to_thread(
                    manager.step_and_snapshot,
                    include_telemetry=should_broadcast,
                )
            except Exception as e:
                print(f"⚠️  Step error: {e}")
                break

            if payload is not None:
                last_broadcast = time.monotonic()
                try:
                    await ws_manager.broadcast(payload)
                except Exception as e:
                    print(f"⚠️  Broadcast error: {e}")

            delay = 0.1 / state.simulation_speed
            await asyncio.sleep(delay)
    except asyncio.CancelledError:
        pass
    finally:
        print("■ Simulation loop stopped")


@router.post("/start", response_model=MessageResponse)
async def start_simulation(req: StartSimulationRequest, request: Request):
    app     = request.app
    manager = getattr(app.state, "dual_sim_manager", None)
    if manager is None:
        raise HTTPException(status_code=500, detail="Simulation manager not initialized")
    if manager.is_running:
        raise HTTPException(status_code=400, detail="Simulation already running")

    try:
        manager.gui_baseline = False
        manager.gui_rl       = (
            bool(req.gui_rl) and state._sumo_gui_available
            if req.gui_rl is not None
            else state.gui_preferences["rl"]
        )

        print("👁️  GUI state at start:")
        print("   • Baseline: headless")
        print(f"   • RL:       {'GUI' if manager.gui_rl else 'headless'}")

        await asyncio.to_thread(manager.start)
        await cancel_simulation_task(app)
        app.state.sim_task = asyncio.create_task(_simulation_loop(app))

        return MessageResponse(
            message="Simulations started successfully",
            success=True,
            data={
                "config_file":  manager.config_file,
                "step_count":   manager.step_count,
                "gui_baseline": manager.gui_baseline,
                "gui_rl":       manager.gui_rl,
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start simulation: {str(e)}")


@router.post("/stop", response_model=MessageResponse)
async def stop_simulation(request: Request):
    app     = request.app
    manager = getattr(app.state, "dual_sim_manager", None)
    if manager is None:
        raise HTTPException(status_code=500, detail="Simulation manager not initialized")
    if not manager.is_running:
        raise HTTPException(status_code=400, detail="Simulation not running")

    try:
        await asyncio.to_thread(manager.stop)
        await cancel_simulation_task(app)
        return MessageResponse(
            message="Simulations stopped successfully",
            success=True,
            data={"final_step": manager.step_count},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop simulation: {str(e)}")


@router.get("/status", response_model=SimulationStatus)
async def get_status(request: Request):
    manager = getattr(request.app.state, "dual_sim_manager", None)
    if manager is None:
        raise HTTPException(status_code=500, detail="Simulation manager not initialized")

    sync_status = await asyncio.to_thread(manager.get_sync_status) if manager.is_running else {}
    return SimulationStatus(
        is_running=manager.is_running,
        step_count=manager.step_count,
        rl_mode=manager.rl_mode,
        sync_status=sync_status,
    )


@router.post("/set_speed")
async def set_simulation_speed(body: SpeedRequest):
    # Clamp speed multiplier to safe range — prevents busy-loop CPU spikes
    state.simulation_speed = max(0.1, min(5.0, body.speed))
    return {"success": True, "speed": state.simulation_speed}


@router.get("/speed")
async def get_simulation_speed():
    return {"speed": state.simulation_speed}


@router.post("/configure")
async def configure_network(body: NetworkConfigRequest, request: Request):
    app = request.app
    if body.network not in NETWORK_CONFIGS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid network. Must be one of: {list(NETWORK_CONFIGS.keys())}",
        )

    current = getattr(app.state, "dual_sim_manager", None)
    if current and current.is_running:
        await asyncio.to_thread(current.stop)
    await cancel_simulation_task(app)

    try:
        app.state.dual_sim_manager = DualSimManager(
            rl_model_path=None,
            network_name=body.network,
            gui_baseline=False,
            gui_rl=state.gui_preferences["rl"],
        )
        return {
            "status":  "success",
            "network": body.network,
            "message": f"Network configured to: {body.network}",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to configure network: {str(e)}")


@router.get("/networks")
async def get_available_networks(request: Request):
    manager = getattr(request.app.state, "dual_sim_manager", None)
    return {
        "networks": get_network_catalog(),
        "current":  manager.network_name if manager else "simple_intersection",
    }
