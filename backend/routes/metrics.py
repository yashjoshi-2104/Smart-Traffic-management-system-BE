# backend/routes/metrics.py
"""
Traffic metrics endpoints
"""

import asyncio
from fastapi import APIRouter, HTTPException, Request
from models import MetricsResponse

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/current", response_model=MetricsResponse)
async def get_current_metrics(request: Request):
    """Get current traffic metrics for both simulations"""
    manager = getattr(request.app.state, "dual_sim_manager", None)
    if manager is None:
        raise HTTPException(status_code=500, detail="Simulation manager not initialized")

    if not manager.is_running:
        raise HTTPException(status_code=400, detail="Simulation not running")

    try:
        metrics = await asyncio.to_thread(manager.get_traffic_metrics)
        return MetricsResponse(**metrics)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get metrics: {str(e)}")
