# backend/networks.py
"""
Network topology registry, fixed-time cycles, phase mappings, and emergency configs
"""

from pathlib import Path

# ── Repository path resolution ────────────────────────────────────────────────
BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT   = BACKEND_DIR.parent
SUMO_DIR    = REPO_ROOT / "sumo"

# ── Urban arterial B1 phase definitions ───────────────────────────────────────
B1_URBAN_CYCLE = [
    (0, 33), (1, 3),
    (2, 6),  (3, 3),
    (4, 33), (5, 3),
    (6, 6),  (7, 3),
]

# Agent actions (0-3) -> SUMO green phase indices for B1
B1_PHASE_MAP = {0: 0, 1: 2, 2: 4, 3: 6}

# ── Network configuration registry ────────────────────────────────────────────
NETWORK_CONFIGS = {
    "simple_intersection": {
        "name":         "Simple Intersection",
        "description":  "Single 4-way intersection",
        "intersections": 1,
        "complexity":   "Simple",
        "config_file":  str(SUMO_DIR / "configs" / "tls_test.sumocfg"),
        "tls_id":       "center",
        "all_tls_ids":  ["center"],
        "edges": {
            "north": "north_in",
            "south": "south_in",
            "east":  "east_in",
            "west":  "west_in",
        },
        "lanes": {
            "north": "north_in_0",
            "south": "south_in_0",
            "east":  "east_in_0",
            "west":  "west_in_0",
        },
        "model_path":   str(BACKEND_DIR / "ml" / "ddqn_simple.pth"),
        "phase_map":    None,
        "fixed_cycle":  None,
    },
    "urban_arterial": {
        "name":         "Urban Arterial (NGSIM)",
        "description":  "5-TLS 3x3 urban arterial calibrated from NGSIM US-101 data",
        "intersections": 5,
        "complexity":   "Urban",
        "config_file":  str(SUMO_DIR / "configs" / "urban_arterial.sumocfg"),
        "tls_id":       "B1",
        "all_tls_ids":  ["A1", "B0", "B1", "B2", "C1"],
        "edges": {
            "north": "B2B1",
            "south": "A1B1",
            "east":  "C1B1",
            "west":  "B0B1",
        },
        "lanes": {
            "north": "B2B1_0",
            "south": "A1B1_0",
            "east":  "C1B1_0",
            "west":  "B0B1_0",
        },
        "model_path":   str(BACKEND_DIR / "ml" / "ddqn_urban.pth"),
        "phase_map":    B1_PHASE_MAP,
        "fixed_cycle":  B1_URBAN_CYCLE,
    },
}

# ── Network-aware emergency direction -> phase mapping ────────────────────────
# Never send a phase index outside the network's SUMO TLS phase count
EMERGENCY_DIRECTION_PHASE = {
    "simple_intersection": {"NS": 0, "EW": 2},
    "urban_arterial":      {"NS": 0, "EW": 4},
}

# ── Gateway teleport map (urban arterial only) ────────────────────────────────
# Substring match -> (target_edge, target_lane, target_pos_m)
GATEWAY_TELEPORT_MAP = {
    "A1B1": ("B1C1", 0, 20.0),
    "C1B1": ("B1A1", 0, 20.0),
    "A0A1": ("A1B1", 0, 20.0),
    "C2C1": ("C1B1", 0, 20.0),
}


def get_network_catalog():
    """Return frontend-facing network list derived from NETWORK_CONFIGS."""
    return [
        {
            "id":            net_id,
            "name":          cfg["name"],
            "description":   cfg["description"],
            "intersections": cfg["intersections"],
            "complexity":    cfg["complexity"],
        }
        for net_id, cfg in NETWORK_CONFIGS.items()
    ]
