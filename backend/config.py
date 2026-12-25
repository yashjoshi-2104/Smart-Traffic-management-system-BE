# backend/config.py
"""
Configuration settings for the backend
"""

from pathlib import Path

# ── Path resolution ───────────────────────────────────────────────────────────
# ✅ Anchor all defaults to repo root so startup works from any working directory
BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

# ── SUMO paths ────────────────────────────────────────────────────────────────
DEFAULT_CONFIG_FILE = str(REPO_ROOT / "sumo" / "configs" / "tls_test.sumocfg")
DEFAULT_NETWORK_FILE = str(REPO_ROOT / "sumo" / "networks" / "single_tls_intersection.net.xml")
DEFAULT_ROUTE_FILE = str(REPO_ROOT / "sumo" / "routes" / "continuous_traffic.rou.xml")

# ── Server ────────────────────────────────────────────────────────────────────
API_HOST = "0.0.0.0"
API_PORT = 8000
CORS_ORIGINS = [
    "http://localhost:3000",  # React dev server
    "http://localhost:5173",  # Vite dev server
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
]

# ── WebSocket & simulation loop ───────────────────────────────────────────────
WS_BROADCAST_INTERVAL = 1.0     # Broadcast state every 1 second
SIMULATION_STEP_DURATION = 1.0  # 1 second per step