// ─── WebSocket & Domain State ──────────────────────────────────────────────
export interface VehicleState {
  id: string;
  x: number;
  y: number;
  speed: number;
  lane: string;
  type: string;
  is_emergency?: boolean;
}

export interface TrafficLightState {
  id: string;
  phase: number;
  state: string;
  time_in_phase: number;
}

export interface SimulationState {
  step: number;
  vehicles: VehicleState[];
  traffic_lights: TrafficLightState[];
  metrics: MetricsSnapshot;
  controller_mode: "fixed" | "rl";
  timestamp: number;
}

export interface DualSimState {
  baseline: SimulationState | null;
  rl: SimulationState | null;
  sync_diff: number;
  is_running: boolean;
}

// ─── Emergency Telemetry ───────────────────────────────────────────────────
export interface EmergencyStatus {
  has_emergency: boolean;
  count: number;
  by_direction: {
    north?: number;
    south?: number;
    east?: number;
    west?: number;
  };
  override_active?: boolean;
  forced_phase?: number | null;
}

export interface EmergencyData {
  baseline: EmergencyStatus;
  rl: EmergencyStatus;
}

// ─── Raw Backend WebSocket Payload ─────────────────────────────────────────
export interface BackendVehiclePayload {
  speed?: number;
  position?: [number, number];
  lane?: string;
  waiting_time?: number;
  type?: string;
  is_emergency?: boolean;
}

export interface BackendMetricsBranch {
  vehicle_count?: number;
  avg_speed?: number;
  avg_waiting_time?: number;
  total_waiting_time?: number;
  stopped_vehicles?: number;
  stopped_percentage?: number;
}

export interface BackendStateMessage {
  type: "state_update";
  timestamp?: number;
  step?: number;
  baseline?: {
    vehicle_count?: number;
    vehicles?: Record<string, BackendVehiclePayload>;
  };
  rl?: {
    vehicle_count?: number;
    vehicles?: Record<string, BackendVehiclePayload>;
  };
  metrics?: {
    baseline?: BackendMetricsBranch;
    rl?: BackendMetricsBranch;
  };
  traffic_lights?: Record<string, { baseline?: number; rl?: number }>;
  rl_mode?: string;
  emergency?: EmergencyData;
  sync_diff?: number;
  is_running?: boolean;
}

// ─── Metrics ───────────────────────────────────────────────────────────────
export interface MetricsSnapshot {
  avg_speed: number;
  avg_waiting_time: number;
  queue_length: number;
  throughput: number;
  stopped_ratio: number;
  vehicle_count: number;
  step?: number;
}

export interface MetricsHistory {
  timestamps: number[];
  baseline: {
    avg_speed: number[];
    avg_waiting_time: number[];
    queue_length: number[];
    throughput: number[];
  };
  rl: {
    avg_speed: number[];
    avg_waiting_time: number[];
    queue_length: number[];
    throughput: number[];
  };
}

// ─── API Models ────────────────────────────────────────────────────────────
export interface TrafficLight {
  id: string;
  phases?: string[];
  current_phase?: number;
  state?: string;
}

export interface TrafficLightListResponse {
  success: boolean;
  traffic_lights: string[];
  count: number;
}

export interface NetworkInfo {
  id: string;
  name: string;
  description: string;
  intersections: number;
  complexity: string;
}

export interface NetworksResponse {
  networks: NetworkInfo[];
  current: string;
}

// ─── UI State ──────────────────────────────────────────────────────────────
export type ConnectionStatus = "connected" | "disconnected" | "connecting";
