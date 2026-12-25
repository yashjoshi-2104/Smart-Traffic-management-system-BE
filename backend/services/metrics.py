# backend/services/metrics.py
"""
Pure traffic metrics aggregation and baseline vs RL comparison helpers.
"""

from typing import Any, Dict


EMPTY_METRICS: Dict[str, Any] = {
    "vehicle_count":      0,
    "avg_speed":          0.0,
    "avg_waiting_time":   0.0,
    "total_waiting_time": 0.0,
    "stopped_vehicles":   0,
    "stopped_percentage": 0.0,
}


def compute_vehicle_metrics(vehicles: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Compute per-step aggregate metrics from a vehicle state dict."""
    if not vehicles:
        return dict(EMPTY_METRICS)

    total_speed = 0.0
    total_wait  = 0.0
    stopped     = 0

    for vdata in vehicles.values():
        speed = float(vdata.get("speed", 0.0))
        total_speed += speed
        total_wait  += float(vdata.get("waiting_time", 0.0))
        if speed < 0.1:
            stopped += 1

    count = len(vehicles)
    return {
        "vehicle_count":      count,
        "avg_speed":          total_speed / count,
        "avg_waiting_time":   total_wait / count,
        "total_waiting_time": total_wait,
        "stopped_vehicles":   stopped,
        "stopped_percentage": (stopped / count) * 100.0,
    }


def compare_metrics(
    baseline_metrics: Dict[str, Any],
    rl_metrics: Dict[str, Any],
) -> Dict[str, float]:
    """Compute percentage improvements of RL relative to baseline."""
    b_wait  = float(baseline_metrics.get("avg_waiting_time", 0.0))
    r_wait  = float(rl_metrics.get("avg_waiting_time", 0.0))
    b_speed = float(baseline_metrics.get("avg_speed", 0.0))
    r_speed = float(rl_metrics.get("avg_speed", 0.0))

    return {
        "waiting_time_improvement": (
            ((b_wait - r_wait) / b_wait) * 100.0 if b_wait > 0 else 0.0
        ),
        "speed_improvement": (
            ((r_speed - b_speed) / b_speed) * 100.0 if b_speed > 0 else 0.0
        ),
    }
