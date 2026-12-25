# backend/main.py
"""
FastAPI entrypoint — wires routers, CORS, lifespan startup/shutdown, and passive /ws listener.
"""

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from config import API_HOST, API_PORT
import routes.control as control_routes
import routes.metrics as metrics_routes
import routes.simulation as simulation_routes
from services.dual_sim_manager import DualSimManager
from services.websocket_handler import ws_manager
import state


# ── App lifespan (startup / shutdown) ─────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("\n🚀 Starting Traffic Management API...")
    print("=" * 60)

    app.state.dual_sim_manager = DualSimManager(
        network_name="simple_intersection",
        rl_model_path=None,
        gui_baseline=False,
        gui_rl=state.gui_preferences["rl"],
    )
    app.state.sim_task = None

    print("✅ Simulation manager initialized")
    print(f"✅ API ready at http://{API_HOST}:{API_PORT}")
    print(f"✅ WebSocket ready at ws://{API_HOST}:{API_PORT}/ws")
    print(f"✅ Docs at http://{API_HOST}:{API_PORT}/docs")
    print("=" * 60 + "\n")

    yield

    print("\n🛑 Shutting down...")
    manager = getattr(app.state, "dual_sim_manager", None)
    if manager and manager.is_running:
        await asyncio.to_thread(manager.stop)
    await simulation_routes.cancel_simulation_task(app)
    print("✅ Cleanup complete\n")


# ── FastAPI app & CORS ────────────────────────────────────────────────────────
app = FastAPI(
    title="Smart Traffic Management API",
    description="Real-time dual simulation — D-DQN RL agent vs Fixed-time baseline",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(simulation_routes.router)
app.include_router(control_routes.router)
app.include_router(metrics_routes.router)


# ── Health & info endpoints ───────────────────────────────────────────────────
@app.get("/")
async def root():
    return {
        "message":   "Smart Traffic Management API",
        "version":   "1.0.0",
        "docs":      "/docs",
        "websocket": "/ws",
    }


@app.get("/health")
async def health_check(request: Request):
    manager = getattr(request.app.state, "dual_sim_manager", None)
    return {
        "status":             "healthy",
        "simulation_running": manager.is_running if manager else False,
    }


# ── Passive WebSocket endpoint (simulation loop drives broadcasts) ────────────
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        print(f"⚠️  WebSocket error: {e}")
        ws_manager.disconnect(websocket)


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=API_HOST, port=API_PORT, reload=True, log_level="info")
