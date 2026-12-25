// store/normalizeState.ts
import type {
  BackendMetricsBranch,
  BackendStateMessage,
  BackendVehiclePayload,
  DualSimState,
  EmergencyData,
  SimulationState,
  TrafficLightState,
  VehicleState,
} from "../types";

export interface NormalizedUpdate {
  baseline: SimulationState | null;
  rl: SimulationState | null;
  syncDiff: number;
  isRunning: boolean;
  emergency: EmergencyData | null;
}

function isBackendStateMessage(
  raw: DualSimState | BackendStateMessage
): raw is BackendStateMessage {
  return "type" in raw && raw.type === "state_update";
}

function mapVehicles(
  vehicles: Record<string, BackendVehiclePayload> | undefined
): VehicleState[] {
  return Object.entries(vehicles ?? {}).map(([id, v]) => ({
    id,
    x:            v.position?.[0] ?? 0,
    y:            v.position?.[1] ?? 0,
    speed:        v.speed ?? 0,
    lane:         v.lane ?? "",
    type:         v.type ?? "passenger",
    is_emergency: v.is_emergency ?? false,
  }));
}

function mapTlsPhases(
  tlsObj: Record<string, { baseline?: number; rl?: number }>,
  side: "baseline" | "rl"
): TrafficLightState[] {
  return Object.entries(tlsObj).map(([id, val]) => {
    const phase = val?.[side] ?? 0;
    return {
      id,
      phase,
      state:         String(phase),
      time_in_phase: 0,
    };
  });
}

function buildBranchState(
  step: number,
  timestamp: number,
  mode: "fixed" | "rl",
  vehicles: VehicleState[],
  trafficLights: TrafficLightState[],
  branchMetrics: BackendMetricsBranch | undefined,
  vehicleCount: number | undefined
): SimulationState {
  return {
    step,
    timestamp,
    controller_mode: mode,
    vehicles,
    traffic_lights:  trafficLights,
    metrics: {
      avg_speed:        branchMetrics?.avg_speed ?? 0,
      avg_waiting_time: branchMetrics?.avg_waiting_time ?? 0,
      queue_length:     branchMetrics?.stopped_vehicles ?? 0,
      throughput:       branchMetrics?.vehicle_count ?? 0,
      stopped_ratio:    branchMetrics?.stopped_percentage ?? 0,
      vehicle_count:    vehicleCount ?? 0,
    },
  };
}

/**
 * Normalize either direct DualSimState or flat backend WS state_update messages
 * into typed SimulationState snapshots for the Zustand store.
 */
export function normalizeDualSimMessage(
  raw: DualSimState | BackendStateMessage
): NormalizedUpdate {
  if (!isBackendStateMessage(raw)) {
    return {
      baseline:  raw.baseline,
      rl:        raw.rl,
      syncDiff:  raw.sync_diff ?? 0,
      isRunning: raw.is_running ?? true,
      emergency: null,
    };
  }

  const tlsObj    = raw.traffic_lights ?? {};
  const step      = raw.step ?? 0;
  const timestamp = raw.timestamp ?? Date.now();

  return {
    isRunning: true,
    syncDiff:  raw.sync_diff ?? 0,
    emergency: raw.emergency ?? null,
    baseline: buildBranchState(
      step,
      timestamp,
      "fixed",
      mapVehicles(raw.baseline?.vehicles),
      mapTlsPhases(tlsObj, "baseline"),
      raw.metrics?.baseline,
      raw.baseline?.vehicle_count
    ),
    rl: buildBranchState(
      step,
      timestamp,
      "rl",
      mapVehicles(raw.rl?.vehicles),
      mapTlsPhases(tlsObj, "rl"),
      raw.metrics?.rl,
      raw.rl?.vehicle_count
    ),
  };
}
