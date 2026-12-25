# backend/config.py
"""
Configuration settings for the backend
"""

# ── Server ────────────────────────────────────────────────────────────────────
API_HOST = "0.0.0.0"
API_PORT = 8000

# ── WebSocket & simulation loop ───────────────────────────────────────────────
WS_BROADCAST_INTERVAL = 1.0     # Broadcast state every 1 second