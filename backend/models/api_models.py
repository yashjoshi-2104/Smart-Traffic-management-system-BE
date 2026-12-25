# backend/models/api_models.py
"""
Pydantic models for API requests and responses
"""

from typing import Any, Dict, Optional
from pydantic import BaseModel


# ── Request models ────────────────────────────────────────────────────────────
class StartSimulationRequest(BaseModel):
    """Request to start simulation"""
    config_file: Optional[str] = None
    gui_rl:      Optional[bool] = None


class SpeedRequest(BaseModel):
    """Request to adjust simulation speed multiplier"""
    speed: float


class NetworkConfigRequest(BaseModel):
    """Request to configure active SUMO network topology"""
    network: str


# ── Response models ───────────────────────────────────────────────────────────
class SimulationStatus(BaseModel):
    """Current simulation status"""
    is_running:  bool
    step_count:  int
    rl_mode:     str
    sync_status: Dict[str, Any]


class MetricsResponse(BaseModel):
    """Traffic metrics comparison"""
    baseline:   Dict[str, Any]
    rl:         Dict[str, Any]
    comparison: Dict[str, Any]


class MessageResponse(BaseModel):
    """Generic message response"""
    message: str
    success: bool
    data:    Optional[Dict[str, Any]] = None
