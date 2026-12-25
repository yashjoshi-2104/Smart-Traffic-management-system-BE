# backend/controllers/emergency.py
"""
Emergency vehicle detection, speed preemption, and SUMO gateway teleportation.

In urban_arterial, SUMO generates internal priority gateway junctions between
intersections (e.g., A1B1.230.00) whose junction logic cannot be overridden via
TraCI setSpeed(). Moving stalled emergency vehicles onto the immediate outgoing
edge preserves emergency clearance without modifying the compiled .net.xml graph.
"""

from typing import Optional, Set, Tuple
from networks import EMERGENCY_DIRECTION_PHASE, GATEWAY_TELEPORT_MAP


def detect_emergency_axis(road_or_lane: str) -> Optional[str]:
    """
    Detect approach axis ("NS" or "EW") from an edge or lane ID.
    Supports simple_intersection edges, urban_arterial edges, gateway edges,
    and outer approach edges (A0A1, C2C1).
    """
    if "A1B1" in road_or_lane or "C1B1" in road_or_lane or "A0A1" in road_or_lane or "C2C1" in road_or_lane:
        return "EW"
    if "B2B1" in road_or_lane or "B0B1" in road_or_lane:
        return "NS"
    if "north_in" in road_or_lane or "south_in" in road_or_lane:
        return "NS"
    if "east_in" in road_or_lane or "west_in" in road_or_lane:
        return "EW"
    return None


def detect_cardinal_direction(road_or_lane: str) -> Optional[str]:
    """
    Map an edge or lane ID to a cardinal direction ("north", "south", "east", "west")
    for dashboard emergency status readouts across both networks.
    """
    if "north_in" in road_or_lane or "B2B1" in road_or_lane:
        return "north"
    if "south_in" in road_or_lane or "B0B1" in road_or_lane:
        return "south"
    if "east_in" in road_or_lane or "C1B1" in road_or_lane or "C2C1" in road_or_lane:
        return "east"
    if "west_in" in road_or_lane or "A1B1" in road_or_lane or "A0A1" in road_or_lane:
        return "west"
    return None


def apply_emergency_preemption(
    conn,
    network_name: str,
    teleported_set: Set[str],
) -> Tuple[bool, Optional[int]]:
    """
    Scan connected SUMO vehicles for type == "emergency", force priority speed,
    teleport across blocked urban gateways when stuck, and return (active, forced_phase).
    """
    try:
        vids = conn.vehicle.getIDList()
    except Exception:
        return False, None

    # Prune vehicles that have already exited the network
    teleported_set.intersection_update(set(vids))

    network_phases = EMERGENCY_DIRECTION_PHASE.get(
        network_name,
        {"NS": 0, "EW": 2},
    )

    for vid in vids:
        try:
            if conn.vehicle.getTypeID(vid) != "emergency":
                continue

            road  = conn.vehicle.getRoadID(vid)
            speed = conn.vehicle.getSpeed(vid)

            conn.vehicle.setSpeedMode(vid, 0)
            conn.vehicle.setSpeed(vid, 12.0)

            if network_name == "urban_arterial" and speed < 0.5 and vid not in teleported_set:
                for gateway_key, (target_edge, target_lane, target_pos) in GATEWAY_TELEPORT_MAP.items():
                    if gateway_key in road:
                        try:
                            conn.vehicle.moveTo(vid, f"{target_edge}_{target_lane}", target_pos)
                            teleported_set.add(vid)
                            print(
                                f"🚑 GATEWAY TELEPORT | {vid} | "
                                f"stuck on '{road}' -> '{target_edge}' "
                                f"lane {target_lane} pos {target_pos}m"
                            )
                        except Exception as te:
                            print(f"⚠️  Teleport failed for {vid}: {te}")
                        break

            axis = detect_emergency_axis(road)
            if axis is not None:
                return True, network_phases.get(axis)
        except Exception:
            continue

    return False, None
