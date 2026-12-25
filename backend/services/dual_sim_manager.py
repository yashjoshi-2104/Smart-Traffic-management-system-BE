# backend/services/dual_sim_manager.py
"""
DualSimManager - Orchestrates two parallel SUMO simulations in lockstep:
one Fixed-Time baseline vs. one DDQN RL controller (with fixed-time fallback if weights fail).
"""

import threading
from typing import Any, Dict, Optional, Set

from controllers.emergency import apply_emergency_preemption, detect_cardinal_direction
from controllers.fixed_time import FixedTimeController
from networks import NETWORK_CONFIGS
from services.metrics import compare_metrics, compute_vehicle_metrics
from services.sumo_controller import SumoController


class DualSimManager:
    """
    Manages two synchronized SUMO instances for deterministic A/B comparison.
    """

    def __init__(
        self,
        config_file: Optional[str] = None,
        net_file: Optional[str] = None,
        route_file: Optional[str] = None,
        tls_id: Optional[str] = None,
        rl_model_path: Optional[str] = None,
        network_name: str = "simple_intersection",
        gui_baseline: bool = False,
        gui_rl: bool = False,
    ):
        self._net_cfg     = NETWORK_CONFIGS.get(network_name, NETWORK_CONFIGS["simple_intersection"])
        self.network_name = network_name if network_name in NETWORK_CONFIGS else "simple_intersection"
        self.config_file  = config_file or self._net_cfg["config_file"]
        self.tls_id       = tls_id or self._net_cfg["tls_id"]
        self.all_tls_ids  = self._net_cfg.get("all_tls_ids", [self.tls_id])
        self.edges        = self._net_cfg.get("edges", {})
        self.lanes        = self._net_cfg.get("lanes", {})

        self.net_file     = net_file
        self.route_file   = route_file
        self.gui_baseline = gui_baseline
        self.gui_rl       = gui_rl

        self.baseline_sumo: Optional[SumoController] = None
        self.rl_sumo: Optional[SumoController]       = None

        self.baseline_controller: Optional[FixedTimeController] = None
        self.rl_fallback_controller: Optional[FixedTimeController] = None
        self.rl_agent_controller = None

        self.is_running        = False
        self.step_count        = 0
        self.rl_model_path     = rl_model_path
        self.has_trained_model = False

        self.neighbor_phase_steps: Dict[str, int] = {}
        self.neighbor_phases: Dict[str, int]      = {}
        self._neighbor_logics: Dict[str, list]    = {}

        self._baseline_emergency_active = False
        self._baseline_forced_phase: Optional[int] = None
        self._rl_emergency_active       = False
        self._rl_forced_phase: Optional[int]       = None

        self._baseline_teleported: Set[str] = set()
        self._rl_teleported: Set[str]       = set()

        # Thread lock serializes TraCI stepping/telemetry access across asyncio.to_thread and routes
        self._lock = threading.RLock()
        self._latest_ws_payload: Optional[Dict[str, Any]] = None
        self._latest_metrics: Optional[Dict[str, Any]]    = None

    @property
    def rl_mode(self) -> str:
        """Read-only effective mode reported in API status and telemetry payloads."""
        return "rl" if (self.has_trained_model and self.rl_agent_controller is not None) else "fixed"

    # ── Start / Stop ──────────────────────────────────────────────────────────
    def start(self) -> None:
        with self._lock:
            if self.is_running:
                raise Exception("Simulations already running")

            print("\n🚀 Starting Dual Simulation Manager...")
            print(f"   Network : {self.network_name}")
            print(f"   TLS ID  : {self.tls_id}")
            print(f"   Config  : {self.config_file}")
            print("=" * 60)

            self.baseline_sumo = self._build_sumo(port=8813, gui=self.gui_baseline)
            self.rl_sumo       = self._build_sumo(port=8814, gui=self.gui_rl)

            try:
                print(f"\n📌 Starting baseline simulation ({'GUI' if self.gui_baseline else 'headless'})...")
                self.baseline_sumo.start()

                print(f"\n📌 Starting RL simulation ({'GUI' if self.gui_rl else 'headless'})...")
                self.rl_sumo.start()
            except Exception:
                # Ensure already-started baseline subprocess is terminated if second SUMO fails
                self.baseline_sumo.close()
                self.rl_sumo.close()
                raise

            self.baseline_sumo.set_manual_control(self.tls_id)
            self.rl_sumo.set_manual_control(self.tls_id)
            self._init_neighbor_logics()
            self._init_controllers()

            self.is_running        = True
            self.step_count        = 0
            self._baseline_teleported.clear()
            self._rl_teleported.clear()
            self._baseline_emergency_active = False
            self._baseline_forced_phase     = None
            self._rl_emergency_active       = False
            self._rl_forced_phase           = None
            self._latest_ws_payload         = None
            self._latest_metrics            = None

            print("\n✅ Both simulations started successfully!")
            print("=" * 60)

    def stop(self) -> None:
        with self._lock:
            if not self.is_running:
                return
            print("\n🛑 Stopping simulations...")
            if self.baseline_sumo:
                self.baseline_sumo.close()
            if self.rl_sumo:
                self.rl_sumo.close()
            self.is_running         = False
            self._latest_ws_payload = None
            self._latest_metrics    = None
            print("✅ Both simulations stopped")

    def _build_sumo(self, port: int, gui: bool) -> SumoController:
        if self.config_file:
            return SumoController(config_file=self.config_file, port=port, gui=gui)
        return SumoController(net_file=self.net_file, route_file=self.route_file, port=port, gui=gui)

    def _init_neighbor_logics(self) -> None:
        self.neighbor_phase_steps.clear()
        self.neighbor_phases.clear()
        self._neighbor_logics.clear()

        for tid in self.all_tls_ids:
            if tid == self.tls_id:
                continue
            self.neighbor_phase_steps[tid] = 0
            self.neighbor_phases[tid]      = 0
            try:
                logics = self.baseline_sumo.conn.trafficlight.getAllProgramLogics(tid)
                self._neighbor_logics[tid] = [int(ph.duration) for ph in logics[0].phases]
                print(
                    f"  🔄 Neighbor '{tid}': {len(self._neighbor_logics[tid])} phases "
                    f"— durations {self._neighbor_logics[tid]}"
                )
            except Exception as e:
                self._neighbor_logics[tid] = [38, 3, 6, 3, 37, 3]
                print(f"  ⚠️  Neighbor '{tid}': fallback durations ({e})")

    def _init_controllers(self) -> None:
        print("\n🎮 Initializing controllers...")
        fixed_cycle = self._net_cfg.get("fixed_cycle")

        self.baseline_controller    = FixedTimeController(self.tls_id, cycle=fixed_cycle)
        self.rl_fallback_controller = FixedTimeController(self.tls_id, cycle=fixed_cycle)
        print(f"  ✅ Baseline: FixedTimeController ({self.network_name})")

        try:
            from ml.ddqn_controller import DDQNController

            model_path = self.rl_model_path or self._net_cfg.get("model_path")
            phase_map  = self._net_cfg.get("phase_map")

            print(f"  📂 Loading model: {model_path} for {self.network_name}")
            self.rl_agent_controller = DDQNController(
                sumo_controller=self.rl_sumo,
                model_path=model_path,
                tls_id=self.tls_id,
                edges=self.edges,
                lanes=self.lanes,
                phase_map=phase_map,
            )
            self.has_trained_model = True
            print("  ✅ RL: DDQN Controller loaded")
        except Exception as e:
            print(f"  ⚠️  No trained model — falling back to fixed-time controller. Error: {e}")
            self.rl_agent_controller = None
            self.has_trained_model   = False

        print(f"  ✅ RL: Active controller mode = {self.rl_mode}")

    # ── Neighbor TLS cycling ──────────────────────────────────────────────────
    def _step_neighbor_tls(self, sumo: SumoController) -> None:
        for tid in self.all_tls_ids:
            if tid == self.tls_id:
                continue

            steps      = self.neighbor_phase_steps.get(tid, 0)
            phase      = self.neighbor_phases.get(tid, 0)
            durations  = self._neighbor_logics.get(tid, [38, 3, 6, 3, 37, 3])
            num_phases = len(durations)
            duration   = durations[phase] if phase < num_phases else 33

            if steps >= duration:
                phase = (phase + 1) % num_phases
                self.neighbor_phases[tid]      = phase
                self.neighbor_phase_steps[tid] = 0
            else:
                self.neighbor_phase_steps[tid] = steps + 1

            try:
                sumo.conn.trafficlight.setPhase(tid, phase)
            except Exception:
                pass

    # ── Lockstep step + optional telemetry snapshot ───────────────────────────
    def step(self) -> tuple:
        b_state, r_state, _ = self.step_and_snapshot(include_telemetry=False)
        return b_state, r_state

    def step_and_snapshot(self, include_telemetry: bool = True) -> tuple:
        """
        Advance both SUMO simulations by one synchronized step under self._lock.
        When include_telemetry=True, captures a single-pass telemetry payload for WS broadcast.
        """
        with self._lock:
            if not self.is_running:
                raise Exception("Simulations not running. Call start() first.")

            # 1. Emergency vehicle preemption before normal phase decisions
            self._baseline_emergency_active, self._baseline_forced_phase = apply_emergency_preemption(
                self.baseline_sumo.conn, self.network_name, self._baseline_teleported
            )
            self._rl_emergency_active, self._rl_forced_phase = apply_emergency_preemption(
                self.rl_sumo.conn, self.network_name, self._rl_teleported
            )

            # 2. Baseline decision
            if self._baseline_emergency_active and self._baseline_forced_phase is not None:
                baseline_phase = self._baseline_forced_phase
            else:
                baseline_phase = self.baseline_controller.get_action()

            # 3. RL decision (DDQN or fixed-time fallback if weights unavailable)
            if self._rl_emergency_active and self._rl_forced_phase is not None:
                rl_phase = self._rl_forced_phase
            elif self.has_trained_model and self.rl_agent_controller is not None:
                rl_phase = self.rl_agent_controller.get_action()
            else:
                rl_phase = self.rl_fallback_controller.get_action()

            # 4. Apply primary & neighbor phases
            self.baseline_sumo.set_traffic_light_phase(self.tls_id, baseline_phase)
            self.rl_sumo.set_traffic_light_phase(self.tls_id, rl_phase)
            self._step_neighbor_tls(self.baseline_sumo)
            self._step_neighbor_tls(self.rl_sumo)

            # 5. Advance simulations by 1 step
            self.baseline_sumo.step()
            self.rl_sumo.step()

            # 6. Verify simulation clock alignment
            b_state = self.baseline_sumo.get_state()
            r_state = self.rl_sumo.get_state()
            time_diff = abs(b_state["time"] - r_state["time"])
            if time_diff > 0.1:
                print(f"⚠️  WARNING: Simulations desynchronized! Δ={time_diff:.3f}s")
                while self.baseline_sumo.get_state()["time"] < self.rl_sumo.get_state()["time"]:
                    self.baseline_sumo.step()
                while self.rl_sumo.get_state()["time"] < self.baseline_sumo.get_state()["time"]:
                    self.rl_sumo.step()

            self.step_count += 1

            payload = None
            if include_telemetry:
                payload = self._build_ws_payload_locked()
            return b_state, r_state, payload

    def _build_ws_payload_locked(self) -> Dict[str, Any]:
        """Collect all dashboard telemetry in one TraCI pass per sim and cache metrics."""
        b_snap = self.baseline_sumo.collect_snapshot(direction_resolver=detect_cardinal_direction)
        r_snap = self.rl_sumo.collect_snapshot(direction_resolver=detect_cardinal_direction)

        b_metrics = compute_vehicle_metrics(b_snap["vehicles"])
        r_metrics = compute_vehicle_metrics(r_snap["vehicles"])
        metrics = {
            "baseline":   b_metrics,
            "rl":         r_metrics,
            "comparison": compare_metrics(b_metrics, r_metrics),
        }
        self._latest_metrics = metrics

        tls_phases = {}
        for tid in self.all_tls_ids:
            try:
                tls_phases[tid] = {
                    "baseline": self.baseline_sumo.get_traffic_light_phase(tid),
                    "rl":       self.rl_sumo.get_traffic_light_phase(tid),
                }
            except Exception:
                pass

        emergency_status = {
            "baseline": {
                **b_snap["emergency"],
                "override_active": self._baseline_emergency_active,
                "forced_phase":    self._baseline_forced_phase,
            },
            "rl": {
                **r_snap["emergency"],
                "override_active": self._rl_emergency_active,
                "forced_phase":    self._rl_forced_phase,
            },
        }

        payload = {
            "type":           "state_update",
            "timestamp":      b_snap["time"],
            "step":           self.step_count,
            "baseline":       {"vehicle_count": b_snap["vehicle_count"], "vehicles": b_snap["vehicles"]},
            "rl":             {"vehicle_count": r_snap["vehicle_count"], "vehicles": r_snap["vehicles"]},
            "metrics":        metrics,
            "traffic_lights": tls_phases,
            "rl_mode":        self.rl_mode,
            "emergency":      emergency_status,
        }
        self._latest_ws_payload = payload
        return payload

    # ── Status & Metrics accessors (thread-safe) ──────────────────────────────
    def get_detailed_states(self) -> tuple:
        with self._lock:
            if not self.is_running:
                raise Exception("Simulations not running")
            return (
                self.baseline_sumo.get_detailed_state(direction_resolver=detect_cardinal_direction),
                self.rl_sumo.get_detailed_state(direction_resolver=detect_cardinal_direction),
            )

    def get_traffic_metrics(self) -> Dict[str, Any]:
        with self._lock:
            if not self.is_running:
                raise Exception("Simulations not running")
            if self._latest_metrics is not None:
                return self._latest_metrics
            b_snap    = self.baseline_sumo.collect_snapshot(direction_resolver=detect_cardinal_direction)
            r_snap    = self.rl_sumo.collect_snapshot(direction_resolver=detect_cardinal_direction)
            b_metrics = compute_vehicle_metrics(b_snap["vehicles"])
            r_metrics = compute_vehicle_metrics(r_snap["vehicles"])
            return {
                "baseline":   b_metrics,
                "rl":         r_metrics,
                "comparison": compare_metrics(b_metrics, r_metrics),
            }

    def get_emergency_status(self) -> Dict[str, Any]:
        with self._lock:
            if not self.is_running:
                return {
                    "baseline": {"has_emergency": False, "count": 0, "by_direction": {}},
                    "rl":       {"has_emergency": False, "count": 0, "by_direction": {}},
                }
            if self._latest_ws_payload is not None:
                return self._latest_ws_payload["emergency"]
            b_snap = self.baseline_sumo.collect_snapshot(direction_resolver=detect_cardinal_direction)
            r_snap = self.rl_sumo.collect_snapshot(direction_resolver=detect_cardinal_direction)
            return {
                "baseline": {**b_snap["emergency"], "override_active": self._baseline_emergency_active, "forced_phase": self._baseline_forced_phase},
                "rl":       {**r_snap["emergency"], "override_active": self._rl_emergency_active,       "forced_phase": self._rl_forced_phase},
            }

    def get_sync_status(self) -> Dict[str, Any]:
        with self._lock:
            if not self.is_running:
                return {"synchronized": False, "reason": "Not running"}
            bt   = self.baseline_sumo.get_state()["time"]
            rt   = self.rl_sumo.get_state()["time"]
            diff = abs(bt - rt)
            return {
                "synchronized":    diff < 0.1,
                "baseline_time":   bt,
                "rl_time":         rt,
                "time_difference": diff,
            }

    def __del__(self):
        try:
            if self.is_running:
                self.stop()
        except Exception:
            pass
