import axios from "axios";
import type {
  NetworksResponse,
  TrafficLight,
  TrafficLightListResponse,
} from "../types";

export const API_BASE_URL =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export const WS_URL =
  import.meta.env.VITE_WS_URL ?? "ws://localhost:8000/ws";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: { "Content-Type": "application/json" },
});

// ─── Simulation ────────────────────────────────────────────────────────────
export const startSimulation = () =>
  api.post("/api/simulation/start", {}).then((r) => r.data);

export const stopSimulation = () =>
  api.post<{ status: string }>("/api/simulation/stop").then((r) => r.data);

export const getNetworks = () =>
  api.get<NetworksResponse>("/api/simulation/networks").then((r) => r.data);

export const configureNetwork = (network: string) =>
  api
    .post<{ status: string; network: string; message: string }>(
      "/api/simulation/configure",
      { network }
    )
    .then((r) => r.data);

// ─── Control ───────────────────────────────────────────────────────────────
export const getTrafficLights = async (): Promise<TrafficLight[]> => {
  const { data } = await api.get<TrafficLightListResponse>(
    "/api/control/traffic_lights"
  );
  return (data.traffic_lights ?? []).map((id) => ({ id }));
};

// ─── Grouped API objects ───────────────────────────────────────────────────
export const simulationAPI = {
  start: startSimulation,
  stop: stopSimulation,
  getNetworks,
  configure: configureNetwork,
  setSpeed: (speed: number) =>
    api.post("/api/simulation/set_speed", { speed }).then((r) => r.data),
};
