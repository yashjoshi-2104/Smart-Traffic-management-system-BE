import axios from "axios";
import type { TrafficLight } from "../types";

const api = axios.create({
  baseURL: "http://localhost:8000",
  timeout: 10000,
  headers: { "Content-Type": "application/json" },
});

// ─── Simulation ────────────────────────────────────────────────────────────
export const startSimulation = () =>
  api.post("/api/simulation/start", {}).then((r) => r.data);

export const stopSimulation = () =>
  api.post<{ status: string }>("/api/simulation/stop").then((r) => r.data);

// ─── Control ───────────────────────────────────────────────────────────────
export const getTrafficLights = () =>
  api.get<TrafficLight[]>("/api/control/traffic_lights").then((r) => r.data);

// ─── Grouped API objects ───────────────────────────────────────────────────
export const simulationAPI = {
  start: startSimulation,
  stop:  stopSimulation,
  setSpeed: (speed: number) =>
    api.post("/api/simulation/set_speed", { speed }).then((r) => r.data),
};