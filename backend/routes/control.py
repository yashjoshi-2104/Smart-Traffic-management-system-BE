# backend/routes/control.py
"""
Traffic signal control endpoints
"""

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/api/control", tags=["control"])


@router.get("/traffic_lights")
async def get_traffic_lights(request: Request):
    """Get list of traffic lights in simulation"""
    manager = getattr(request.app.state, "dual_sim_manager", None)
    if manager is None:
        raise HTTPException(status_code=500, detail="Simulation manager not initialized")

    if not manager.is_running:
        raise HTTPException(status_code=400, detail="Simulation not running")

    try:
        tls_ids = manager.baseline_controller.get_traffic_light_ids()
        return {
            "success":        True,
            "traffic_lights": tls_ids,
            "count":          len(tls_ids),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get traffic lights: {str(e)}")
