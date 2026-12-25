# backend/ml/state_extractor.py
"""
Canonical 25-value SUMO state extractor shared across inference, training, and evaluation.
Enforces strict feature parity and identical normalization bounds everywhere.
"""

from typing import Dict
import numpy as np

# ── Shared observation/action dimensions & normalization bounds ───────────────
STATE_DIM  = 25
ACTION_DIM = 4

MAX_QUEUE         = 20.0
MAX_WAIT          = 60.0
MAX_SPEED         = 15.0
MAX_TIME_IN_PHASE = 60.0
MAX_VEHICLES      = 1000.0
MAX_TOTAL_WAIT    = 100.0

DIRECTIONS = ("north", "south", "east", "west")


def _safe_lane_queue(conn, lane_id: str) -> float:
    try:
        return float(conn.lane.getLastStepHaltingNumber(lane_id))
    except Exception:
        return 0.0


def _safe_edge_wait(conn, edge_id: str) -> float:
    try:
        vids = conn.edge.getLastStepVehicleIDs(edge_id)
        if not vids:
            return 0.0
        return float(sum(conn.vehicle.getWaitingTime(v) for v in vids) / len(vids))
    except Exception:
        return 0.0


def _safe_edge_speed(conn, edge_id: str) -> float:
    try:
        return float(conn.edge.getLastStepMeanSpeed(edge_id))
    except Exception:
        return 0.0


def _safe_edge_emergency(conn, edge_id: str) -> float:
    try:
        for vid in conn.edge.getLastStepVehicleIDs(edge_id):
            if conn.vehicle.getTypeID(vid) == "emergency":
                return 1.0
        return 0.0
    except Exception:
        return 0.0


def extract_traffic_state(
    conn,
    tls_id: str,
    edges: Dict[str, str],
    lanes: Dict[str, str],
    current_phase: int,
    time_in_phase: int,
) -> np.ndarray:
    """
    Build the normalized 25-float observation vector from a connected TraCI handle:
      - Local directional queues, waits, speeds, and emergency flags (16)
      - Current phase index & normalized phase elapsed steps (2)
      - Neighbor TLS average queue, wait, speed, and count ratio (4)
      - Network-wide active vehicles, mean speed, and cumulative wait (3)
    """
    queues      = [_safe_lane_queue(conn, lanes[d])     for d in DIRECTIONS]
    waits       = [_safe_edge_wait(conn, edges[d])      for d in DIRECTIONS]
    speeds      = [_safe_edge_speed(conn, edges[d])     for d in DIRECTIONS]
    emergencies = [_safe_edge_emergency(conn, edges[d]) for d in DIRECTIONS]

    # Neighbor context (4 values)
    try:
        all_tls = conn.trafficlight.getIDList()
        nq, nw, ns = [], [], []
        for tid in all_tls:
            if tid == tls_id:
                continue
            for lane in conn.trafficlight.getControlledLanes(tid)[:2]:
                nq.append(conn.lane.getLastStepHaltingNumber(lane))
                nw.append(conn.lane.getWaitingTime(lane))
                ns.append(conn.lane.getLastStepMeanSpeed(lane))
        avg_nq = float(np.mean(nq)) if nq else 0.0
        avg_nw = float(np.mean(nw)) if nw else 0.0
        avg_ns = float(np.mean(ns)) if ns else 0.0
        nc     = min(len(all_tls) - 1, 9) / 9.0
    except Exception:
        avg_nq = avg_nw = avg_ns = nc = 0.0

    # Global traffic context (3 values)
    try:
        vids    = conn.vehicle.getIDList()
        total_v = len(vids)
        avg_spd = float(np.mean([conn.vehicle.getSpeed(v) for v in vids])) if vids else 0.0
        tot_w   = float(sum(conn.vehicle.getWaitingTime(v) for v in vids))
    except Exception:
        total_v = 0
        avg_spd = 0.0
        tot_w   = 0.0

    state = np.array([
        *[q / MAX_QUEUE for q in queues],                                      # 4
        *[w / MAX_WAIT  for w in waits],                                       # 4
        *[s / MAX_SPEED for s in speeds],                                      # 4
        *emergencies,                                                          # 4
        current_phase / 3.0,                                                   # 1
        min(time_in_phase, MAX_TIME_IN_PHASE) / MAX_TIME_IN_PHASE,             # 1
        avg_nq / MAX_QUEUE,                                                    # 1
        avg_nw / MAX_WAIT,                                                     # 1
        avg_ns / MAX_SPEED,                                                    # 1
        nc,                                                                    # 1
        total_v / MAX_VEHICLES,                                                # 1
        avg_spd / MAX_SPEED,                                                   # 1
        tot_w   / MAX_TOTAL_WAIT,                                              # 1
    ], dtype=np.float32)                                                       # = 25 total

    return np.clip(state, 0.0, 1.0)
