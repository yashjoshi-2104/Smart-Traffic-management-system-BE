# backend/state.py
"""
Shared runtime state imported across routes and app lifespan.
"""

import os
import shutil

# ✅ Headless by default (consistent cross-platform & Docker execution);
# opt into sumo-gui via ENABLE_SUMO_GUI=1 (when binary is installed) or per-start payload
_gui_opt_in = os.environ.get("ENABLE_SUMO_GUI", "").lower() in ("1", "true", "yes")
_sumo_gui_available = shutil.which("sumo-gui") is not None

gui_preferences = {
    "baseline": False,
    "rl":       _gui_opt_in and _sumo_gui_available,
}

# Simulation speed multiplier clamped to [0.1, 5.0]
simulation_speed = 1.0
