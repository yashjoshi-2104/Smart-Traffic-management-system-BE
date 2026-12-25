# backend/services/sumo_controller.py
"""
SumoController - Manages a single SUMO simulation subprocess and TraCI socket.
Tracks the OS process handle for deterministic cleanup and supports single-pass
per-step vehicle telemetry snapshots.
"""

import os
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional
import traci

# Add SUMO tools to path if configured
if "SUMO_HOME" in os.environ:
    tools = os.path.join(os.environ["SUMO_HOME"], "tools")
    if tools not in sys.path:
        sys.path.append(tools)


class SumoController:
    """
    Controls a single SUMO simulation instance via TraCI.
    """

    def __init__(
        self,
        config_file: Optional[str] = None,
        net_file: Optional[str] = None,
        route_file: Optional[str] = None,
        port: int = 8813,
        gui: bool = False,
    ):
        self.config_file = config_file
        self.net_file    = net_file
        self.route_file  = route_file
        self.port        = port
        self.gui         = gui

        self.is_running = False
        self.step_count = 0
        self.conn       = None
        self.process: Optional[subprocess.Popen] = None
        self.label      = f"sim_{port}"

        if not config_file and not (net_file and route_file):
            raise ValueError("Must provide either config_file OR (net_file AND route_file)")

    # ── Process & socket lifecycle ────────────────────────────────────────────
    def start(self) -> None:
        """Spawn SUMO and poll TraCI until connected (terminating subprocess on failure)."""
        if self.is_running:
            print(f"⚠️  Simulation already running on port {self.port}")
            return

        sumo_binary = "sumo-gui" if self.gui else "sumo"

        if self.config_file:
            sumo_cmd = [sumo_binary, "-c", self.config_file, "--remote-port", str(self.port)]
        else:
            sumo_cmd = [
                sumo_binary,
                "--net-file", self.net_file,
                "--route-files", self.route_file,
                "--remote-port", str(self.port),
            ]

        # ✅ Keep GUI step length identical to headless (default 1.0s) so A/B sims stay synchronized
        if self.gui:
            sumo_cmd.extend(["--start", "--quit-on-end", "--delay", "0"])

        print(f"🚀 Starting SUMO ({'GUI' if self.gui else 'headless'}) on port {self.port}...")
        self.process = subprocess.Popen(
            sumo_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        try:
            self.conn = traci.connect(
                port=self.port,
                numRetries=20,
                waitBetweenRetries=0.5,
                proc=self.process,
            )
            self.is_running = True
            self.step_count = 0
            print(f"✅ SUMO connected on port {self.port}")
        except Exception as e:
            self._terminate_process()
            print(f"❌ Failed to connect to SUMO on port {self.port}: {e}")
            raise

    def close(self) -> None:
        """Close TraCI socket and reap the SUMO child process cleanly."""
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception as e:
                print(f"⚠️  TraCI close warning (port {self.port}): {e}")
            finally:
                self.conn = None

        was_running = self.is_running
        self.is_running = False
        self._terminate_process()
        if was_running:
            print(f"✅ SUMO stopped (port {self.port})")

    def _terminate_process(self) -> None:
        if self.process is None:
            return
        try:
            if self.process.poll() is None:
                self.process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self.process.kill()
        except Exception:
            pass
        finally:
            self.process = None

    def __del__(self):
        try:
            if self.is_running or self.process is not None:
                self.close()
        except Exception:
            pass

    # ── Simulation stepping ───────────────────────────────────────────────────
    def step(self) -> None:
        if not self.is_running:
            raise Exception("Simulation not running. Call start() first.")
        self.conn.simulationStep()
        self.step_count += 1

    # ── Single-pass state + emergency snapshot ────────────────────────────────
    def collect_snapshot(
        self,
        direction_resolver: Optional[Callable[[str], Optional[str]]] = None,
    ) -> Dict[str, Any]:
        """
        Capture time, per-vehicle details, and emergency telemetry in one pass over
        vehicle.getIDList() instead of polling TraCI separately for each summary.
        """
        if not self.is_running:
            raise Exception("Simulation not running")

        sim_time    = self.conn.simulation.getTime()
        vehicle_ids = self.conn.vehicle.getIDList()

        vehicles_detail: Dict[str, Dict[str, Any]] = {}
        emerg_dirs      = {"north": 0, "south": 0, "east": 0, "west": 0}
        emerg_list: List[Dict[str, Any]] = []

        for vid in vehicle_ids:
            try:
                veh_type = self.conn.vehicle.getTypeID(vid)
                speed    = self.conn.vehicle.getSpeed(vid)
                pos      = self.conn.vehicle.getPosition(vid)
                lane     = self.conn.vehicle.getLaneID(vid)
                wait     = self.conn.vehicle.getWaitingTime(vid)
            except Exception:
                continue

            is_emerg = veh_type == "emergency"
            vehicles_detail[vid] = {
                "speed":        speed,
                "position":     pos,
                "lane":         lane,
                "waiting_time": wait,
                "type":         veh_type,
                "is_emergency": is_emerg,
            }

            if is_emerg:
                emerg_list.append({
                    "id":           vid,
                    "position":     pos,
                    "speed":        speed,
                    "lane":         lane,
                    "waiting_time": wait,
                })
                direction = (
                    direction_resolver(lane)
                    if direction_resolver is not None
                    else _default_direction(lane)
                )
                if direction in emerg_dirs:
                    emerg_dirs[direction] += 1

        return {
            "time":          sim_time,
            "step":          self.step_count,
            "vehicle_count": len(vehicles_detail),
            "vehicles":      vehicles_detail,
            "emergency": {
                "has_emergency": len(emerg_list) > 0,
                "count":         len(emerg_list),
                "by_direction":  emerg_dirs,
                "vehicles":      emerg_list,
            },
        }

    # ── Compatibility accessors ───────────────────────────────────────────────
    def get_state(self) -> Dict[str, Any]:
        if not self.is_running:
            raise Exception("Simulation not running")
        vehicle_ids = self.conn.vehicle.getIDList()
        return {
            "time":          self.conn.simulation.getTime(),
            "step":          self.step_count,
            "vehicle_count": len(vehicle_ids),
            "vehicles":      list(vehicle_ids),
        }

    def get_detailed_state(
        self,
        direction_resolver: Optional[Callable[[str], Optional[str]]] = None,
    ) -> Dict[str, Any]:
        snap = self.collect_snapshot(direction_resolver=direction_resolver)
        return {
            "time":          snap["time"],
            "step":          snap["step"],
            "vehicle_count": snap["vehicle_count"],
            "vehicles":      snap["vehicles"],
            "emergency":     snap["emergency"],
        }

    def get_traffic_light_ids(self) -> List[str]:
        if not self.is_running:
            raise Exception("Simulation not running")
        return list(self.conn.trafficlight.getIDList())

    def get_traffic_light_phase(self, tls_id: str) -> int:
        if not self.is_running:
            raise Exception("Simulation not running")
        return self.conn.trafficlight.getPhase(tls_id)

    def set_traffic_light_phase(self, tls_id: str, phase_index: int) -> None:
        if not self.is_running:
            raise Exception("Simulation not running")
        self.conn.trafficlight.setPhase(tls_id, phase_index)

    def set_manual_control(self, tls_id: str) -> None:
        if not self.is_running:
            raise Exception("Simulation not running")
        print(f"🚦 Traffic light {tls_id} ready for external control")

    def get_lane_queue_length(self, lane_id: str) -> int:
        if not self.is_running:
            raise Exception("Simulation not running")
        return self.conn.lane.getLastStepHaltingNumber(lane_id)

    def get_average_waiting_time_by_edge(self, edge_id: str) -> float:
        if not self.is_running:
            raise Exception("Simulation not running")
        vehicle_ids = self.conn.edge.getLastStepVehicleIDs(edge_id)
        if not vehicle_ids:
            return 0.0
        return sum(self.conn.vehicle.getWaitingTime(vid) for vid in vehicle_ids) / len(vehicle_ids)

    def get_average_speed_by_edge(self, edge_id: str) -> float:
        if not self.is_running:
            raise Exception("Simulation not running")
        vehicle_ids = self.conn.edge.getLastStepVehicleIDs(edge_id)
        if not vehicle_ids:
            return 0.0
        return sum(self.conn.vehicle.getSpeed(vid) for vid in vehicle_ids) / len(vehicle_ids)

    def get_total_vehicles_passed(self) -> int:
        if not self.is_running:
            raise Exception("Simulation not running")
        return self.conn.simulation.getArrivedNumber()


def _default_direction(lane: str) -> Optional[str]:
    if "north_in" in lane:
        return "north"
    if "south_in" in lane:
        return "south"
    if "east_in" in lane:
        return "east"
    if "west_in" in lane:
        return "west"
    return None
