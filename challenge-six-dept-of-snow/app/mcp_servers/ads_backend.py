"""ADS Backend MCP Server.

Provides mock fleet telematics, RWIS sensor readings, crew shifts, and road segment
statuses for the Richardson Highway / Thompson Pass corridor (MP 0 - 130).
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
import sqlite3
from typing import Any

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("ads_backend")

SEED_DATA_DIR = Path(__file__).parent / "mock_data"


class ADSBackendDB:
    """In-memory SQLite database seeded with ADS mock winter operations data."""

    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()
        self._seed_data()

    def _init_db(self) -> None:
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS plows (
                    plow_id TEXT PRIMARY KEY,
                    vehicle_type TEXT,
                    station_id TEXT,
                    latitude REAL,
                    longitude REAL,
                    milepost REAL,
                    highway TEXT,
                    blade_status TEXT,
                    spreader_material TEXT,
                    spreader_level_pct REAL,
                    spreader_capacity_tons REAL,
                    discharge_rate_lbs_per_mile INTEGER,
                    fuel_level_pct REAL,
                    operator_id TEXT,
                    status TEXT,
                    updated_at TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS crews (
                    operator_id TEXT PRIMARY KEY,
                    name TEXT,
                    station_id TEXT,
                    assigned_plow TEXT,
                    shift_start TEXT,
                    consecutive_driving_hours REAL,
                    max_allowable_shift_hours REAL,
                    mandatory_rest_due_in_hours REAL,
                    fit_for_duty INTEGER
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS rwis_sensors (
                    sensor_id TEXT PRIMARY KEY,
                    location_name TEXT,
                    milepost REAL,
                    longitude REAL,
                    latitude REAL,
                    air_temp_f REAL,
                    surface_temp_f REAL,
                    surface_condition TEXT,
                    wind_speed_mph REAL,
                    wind_gust_mph REAL,
                    visibility_miles REAL,
                    snow_depth_inches REAL,
                    precipitation_rate_in_per_hr REAL,
                    timestamp TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS road_segments (
                    segment_id TEXT PRIMARY KEY,
                    name TEXT,
                    highway TEXT,
                    start_milepost REAL,
                    end_milepost REAL,
                    priority_tier INTEGER,
                    status TEXT,
                    restrictions TEXT,
                    coordinates_json TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS corridors (
                    corridor_id TEXT PRIMARY KEY,
                    highway_name TEXT,
                    route_number TEXT,
                    covered INTEGER,
                    start_milepost REAL,
                    end_milepost REAL,
                    start_location TEXT,
                    end_location TEXT,
                    capabilities_json TEXT,
                    description TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS landmarks (
                    landmark_id TEXT PRIMARY KEY,
                    name TEXT,
                    aliases_json TEXT,
                    highway TEXT,
                    milepost REAL,
                    latitude REAL,
                    longitude REAL
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_type TEXT,
                    details_json TEXT,
                    approval_token TEXT,
                    timestamp TEXT
                )
            """)

    def _seed_data(self) -> None:
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Seed plows
        fleet_file = SEED_DATA_DIR / "fleet_seed.json"
        if fleet_file.exists():
            with open(fleet_file, "r") as f:
                plows = json.load(f)
                for p in plows:
                    self.conn.execute("""
                        INSERT OR REPLACE INTO plows VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                    """, (
                        p["plow_id"], p["vehicle_type"], p["station_id"],
                        p["current_location"]["latitude"], p["current_location"]["longitude"],
                        p["current_location"]["milepost"], p["current_location"]["highway"],
                        p["blade_status"], p["spreader"]["material_type"],
                        p["spreader"]["current_level_pct"], p["spreader"]["capacity_tons"],
                        p["spreader"]["discharge_rate_lbs_per_mile"], p["fuel_level_pct"],
                        p["operator_id"], p["status"], now_iso
                    ))

        # Seed crews
        crew_file = SEED_DATA_DIR / "crew_seed.json"
        if crew_file.exists():
            with open(crew_file, "r") as f:
                crews = json.load(f)
                for c in crews:
                    self.conn.execute("""
                        INSERT OR REPLACE INTO crews VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                    """, (
                        c["operator_id"], c["name"], c["station_id"],
                        c["assigned_plow"], c["shift_start"],
                        c["consecutive_driving_hours"], c["max_allowable_shift_hours"],
                        c["mandatory_rest_due_in_hours"], 1 if c["fit_for_duty"] else 0
                    ))

        # Seed RWIS
        rwis_file = SEED_DATA_DIR / "rwis_seed.json"
        if rwis_file.exists():
            with open(rwis_file, "r") as f:
                sensors = json.load(f)
                for s in sensors:
                    self.conn.execute("""
                        INSERT OR REPLACE INTO rwis_sensors VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                    """, (
                        s["sensor_id"], s["location_name"], s["milepost"],
                        s["coordinates"][0], s["coordinates"][1],
                        s["air_temp_f"], s["surface_temp_f"], s["surface_condition"],
                        s["wind_speed_mph"], s["wind_gust_mph"], s["visibility_miles"],
                        s["snow_depth_inches"], s["precipitation_rate_in_per_hr"],
                        s["timestamp"]
                    ))

        # Seed road segments
        seg_file = SEED_DATA_DIR / "road_segments.json"
        if seg_file.exists():
            with open(seg_file, "r") as f:
                segs = json.load(f)
                for sg in segs:
                    self.conn.execute("""
                        INSERT OR REPLACE INTO road_segments VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                    """, (
                        sg["segment_id"], sg["name"], sg["highway"],
                        sg["start_milepost"], sg["end_milepost"],
                        sg["priority_tier"], sg["status"], sg["restrictions"],
                        json.dumps(sg["coordinates"])
                    ))

        # Seed corridors
        corridors_file = SEED_DATA_DIR / "corridors_seed.json"
        if corridors_file.exists():
            with open(corridors_file, "r") as f:
                corridors = json.load(f)
                for c in corridors:
                    self.conn.execute("""
                        INSERT OR REPLACE INTO corridors VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                    """, (
                        c["corridor_id"], c["highway_name"], c["route_number"],
                        1 if c["covered"] else 0, c["start_milepost"], c["end_milepost"],
                        c["start_location"], c["end_location"],
                        c["capabilities_json"], c["description"]
                    ))

        # Seed landmarks
        landmarks_file = SEED_DATA_DIR / "landmarks_seed.json"
        if landmarks_file.exists():
            with open(landmarks_file, "r") as f:
                landmarks = json.load(f)
                for lm in landmarks:
                    self.conn.execute("""
                        INSERT OR REPLACE INTO landmarks VALUES (
                            ?, ?, ?, ?, ?, ?, ?
                        )
                    """, (
                        lm["landmark_id"], lm["name"], lm["aliases_json"],
                        lm["highway"], lm["milepost"], lm["latitude"], lm["longitude"]
                    ))
        self.conn.commit()


# Instantiate singleton backend store
db = ADSBackendDB()


@mcp.tool()
def list_covered_corridors() -> dict[str, Any]:
    """Lists all highway corridors in ADS territory, their extents, data coverage status, and capabilities.

    Returns:
        dict: List of corridors with covered status, milepost extents, and supported capabilities.
    """
    cursor = db.conn.cursor()
    cursor.execute("SELECT * FROM corridors")
    rows = cursor.fetchall()
    corridors = []
    for r in rows:
        corridors.append({
            "corridor_id": r["corridor_id"],
            "highway_name": r["highway_name"],
            "route_number": r["route_number"],
            "covered": bool(r["covered"]),
            "start_milepost": r["start_milepost"],
            "end_milepost": r["end_milepost"],
            "start_location": r["start_location"],
            "end_location": r["end_location"],
            "capabilities": json.loads(r["capabilities_json"]),
            "description": r["description"],
        })
    return {
        "corridors": corridors,
        "total_corridors": len(corridors),
    }


@mcp.tool()
def resolve_landmark(name: str) -> dict[str, Any]:
    """Resolves a landmark name or alias into geographic coordinates, highway, and milepost.

    Args:
        name: Name or alias of landmark (e.g. 'Thompson Pass', 'Valdez', 'Keystone Canyon').

    Returns:
        dict: Geographic coordinates [longitude, latitude], highway, and milepost, or UNKNOWN_LANDMARK error.
    """
    query_clean = name.strip().lower()
    cursor = db.conn.cursor()
    cursor.execute("SELECT * FROM landmarks")
    rows = cursor.fetchall()

    for r in rows:
        lname = r["name"].lower()
        aliases = [a.lower() for a in json.loads(r["aliases_json"])]
        if query_clean == lname or query_clean in aliases or any(query_clean == a or (len(query_clean) > 3 and query_clean in a) for a in aliases + [lname]):
            return {
                "resolved": True,
                "landmark_id": r["landmark_id"],
                "name": r["name"],
                "highway": r["highway"],
                "milepost": r["milepost"],
                "coordinates": [r["longitude"], r["latitude"]],
            }

    return {
        "resolved": False,
        "error_code": "UNKNOWN_LANDMARK",
        "landmark_name": name,
        "message": f"Landmark '{name}' was not found in the ADS location database.",
    }


@mcp.tool()
def resolve_segment(highway: str, milepost_start: float, milepost_end: float) -> dict[str, Any]:
    """Resolves a highway name and milepost range into geographic coordinates and ordered waypoints.

    Args:
        highway: Name of highway (e.g. 'Richardson Hwy', 'Richardson Highway', 'Glenn Hwy').
        milepost_start: Starting milepost.
        milepost_end: Ending milepost.

    Returns:
        dict: Start/end coordinates and waypoints, or structured error (UNKNOWN_HIGHWAY, NOT_COVERED, OUT_OF_RANGE).
    """
    hw_clean = highway.strip().lower().replace("hwy", "highway").replace("  ", " ")
    hw_core = hw_clean.replace("highway", "").strip()

    cursor = db.conn.cursor()
    cursor.execute("SELECT * FROM corridors")
    rows = cursor.fetchall()

    corridor = None
    for r in rows:
        hname = r["highway_name"].lower()
        rnum = r["route_number"].lower()
        hcore = hname.replace("highway", "").strip()

        if hw_clean == hname or hw_clean == rnum or (hw_core and hw_core in hcore):
            corridor = r
            break

    if not corridor:
        return {
            "resolved": False,
            "error_code": "UNKNOWN_HIGHWAY",
            "highway": highway,
            "message": f"Highway '{highway}' is not recognized in ADS network. Available corridors: Richardson Highway.",
        }

    if not corridor["covered"]:
        return {
            "resolved": False,
            "error_code": "NOT_COVERED",
            "highway": corridor["highway_name"],
            "message": (
                f"Corridor '{corridor['highway_name']}' is not currently covered by ADS telemetry or routing data. "
                "Current coverage is limited to Richardson Highway (Valdez to Delta Junction, MP 0-266)."
            ),
        }

    c_min = float(corridor["start_milepost"])
    c_max = float(corridor["end_milepost"])
    mp_min = min(milepost_start, milepost_end)
    mp_max = max(milepost_start, milepost_end)

    if mp_min < c_min or mp_max > c_max:
        return {
            "resolved": False,
            "error_code": "OUT_OF_RANGE",
            "highway": corridor["highway_name"],
            "requested_range": [milepost_start, milepost_end],
            "covered_range": [c_min, c_max],
            "message": f"Requested range MP {milepost_start}-{milepost_end} is outside covered extents MP {c_min}-{c_max}.",
        }

    # Fetch landmarks within range or interpolate
    cursor.execute("SELECT * FROM landmarks WHERE milepost >= ? AND milepost <= ? ORDER BY milepost ASC", (mp_min, mp_max))
    lm_rows = cursor.fetchall()

    waypoints = []
    if lm_rows:
        if milepost_start <= milepost_end:
            for lr in lm_rows:
                waypoints.append([lr["longitude"], lr["latitude"]])
        else:
            for lr in reversed(lm_rows):
                waypoints.append([lr["longitude"], lr["latitude"]])

    if not waypoints:
        start_ratio = (milepost_start - c_min) / (c_max - c_min)
        end_ratio = (milepost_end - c_min) / (c_max - c_min)
        start_lon = -146.3483 + start_ratio * (-145.7308 - (-146.3483))
        start_lat = 61.1308 + start_ratio * (64.0378 - 61.1308)
        end_lon = -146.3483 + end_ratio * (-145.7308 - (-146.3483))
        end_lat = 61.1308 + end_ratio * (64.0378 - 61.1308)
        waypoints = [[start_lon, start_lat], [end_lon, end_lat]]

    return {
        "resolved": True,
        "highway": corridor["highway_name"],
        "start_milepost": milepost_start,
        "end_milepost": milepost_end,
        "start_coordinates": waypoints[0],
        "end_coordinates": waypoints[-1],
        "waypoints": waypoints,
    }


@mcp.tool()
def get_fleet_telemetry(plow_ids: list[str] | None = None) -> dict[str, Any]:
    """Retrieves real-time telematics for active ADS snowplows along Richardson Highway.

    Args:
        plow_ids: Optional list of plow IDs (e.g. ['Plow-101', 'Plow-102']). If omitted, returns all.

    Returns:
        dict: Plow locations, blade status, spreader material levels, fuel, and assigned operator.
    """
    cursor = db.conn.cursor()
    if plow_ids:
        placeholders = ",".join("?" for _ in plow_ids)
        cursor.execute(f"SELECT * FROM plows WHERE plow_id IN ({placeholders})", plow_ids)
    else:
        cursor.execute("SELECT * FROM plows")

    rows = cursor.fetchall()
    plows = []
    for r in rows:
        plows.append({
            "plow_id": r["plow_id"],
            "vehicle_type": r["vehicle_type"],
            "station_id": r["station_id"],
            "current_location": {
                "latitude": r["latitude"],
                "longitude": r["longitude"],
                "milepost": r["milepost"],
                "highway": r["highway"],
            },
            "blade_status": r["blade_status"],
            "spreader": {
                "material_type": r["spreader_material"],
                "current_level_pct": r["spreader_level_pct"],
                "capacity_tons": r["spreader_capacity_tons"],
                "discharge_rate_lbs_per_mile": r["discharge_rate_lbs_per_mile"],
            },
            "fuel_level_pct": r["fuel_level_pct"],
            "operator_id": r["operator_id"],
            "status": r["status"],
            "telemetry_source": "ADS_AVL_GPS_FEED",
            "last_updated": r["updated_at"],
        })

    return {
        "corridor": "Richardson Highway (Valdez to Glennallen MP 0-130)",
        "plow_count": len(plows),
        "plows": plows,
    }


@mcp.tool()
def get_crew_status(station_id: str | None = None) -> dict[str, Any]:
    """Retrieves crew shift hours, fatigue limits, and duty readiness for ADS maintenance stations.

    Args:
        station_id: Optional filter: 'VALDEZ_CAMP', 'THOMPSON_PASS_CAMP', or 'ERNESTINE_CAMP'.

    Returns:
        dict: Operator hours-of-service, consecutive driving hours, and fit-for-duty status.
    """
    cursor = db.conn.cursor()
    if station_id:
        cursor.execute("SELECT * FROM crews WHERE station_id = ?", (station_id,))
    else:
        cursor.execute("SELECT * FROM crews")

    rows = cursor.fetchall()
    crews = []
    for r in rows:
        crews.append({
            "operator_id": r["operator_id"],
            "name": r["name"],
            "station_id": r["station_id"],
            "assigned_plow": r["assigned_plow"],
            "shift_start": r["shift_start"],
            "consecutive_driving_hours": r["consecutive_driving_hours"],
            "max_allowable_shift_hours": r["max_allowable_shift_hours"],
            "mandatory_rest_due_in_hours": r["mandatory_rest_due_in_hours"],
            "fit_for_duty": bool(r["fit_for_duty"]),
            "fatigue_risk_level": "HIGH" if r["consecutive_driving_hours"] >= 10.0 else "NORMAL",
        })

    return {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "crew_count": len(crews),
        "crews": crews,
    }


@mcp.tool()
def get_rwis_sensors(milepost_min: float | None = None, milepost_max: float | None = None) -> dict[str, Any]:
    """Retrieves Road Weather Information System (RWIS) telemetry along Richardson Highway.

    Args:
        milepost_min: Minimum milepost filter (e.g. 10.0)
        milepost_max: Maximum milepost filter (e.g. 40.0)

    Returns:
        dict: Real-time air/surface temperature, surface condition, wind speed/gust, and snow depth.
    """
    cursor = db.conn.cursor()
    query = "SELECT * FROM rwis_sensors WHERE 1=1"
    params: list[Any] = []
    if milepost_min is not None:
        query += " AND milepost >= ?"
        params.append(milepost_min)
    if milepost_max is not None:
        query += " AND milepost <= ?"
        params.append(milepost_max)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    sensors = []
    now = datetime.datetime.now(datetime.timezone.utc)

    for r in rows:
        # Check staleness
        try:
            reading_time = datetime.datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00"))
            age_minutes = (now - reading_time).total_seconds() / 60.0
        except Exception:
            age_minutes = 0.0

        is_stale = age_minutes > 15.0

        sensors.append({
            "sensor_id": r["sensor_id"],
            "location_name": r["location_name"],
            "milepost": r["milepost"],
            "coordinates": [r["longitude"], r["latitude"]],
            "air_temp_f": r["air_temp_f"],
            "surface_temp_f": r["surface_temp_f"],
            "surface_condition": r["surface_condition"],
            "wind_speed_mph": r["wind_speed_mph"],
            "wind_gust_mph": r["wind_gust_mph"],
            "visibility_miles": r["visibility_miles"],
            "snow_depth_inches": r["snow_depth_inches"],
            "precipitation_rate_in_per_hr": r["precipitation_rate_in_per_hr"],
            "timestamp": r["timestamp"],
            "telemetry_freshness": f"STALE ({round(age_minutes)}m old)" if is_stale else "LIVE (<15m)",
        })

    return {
        "sensor_count": len(sensors),
        "sensors": sensors,
    }


@mcp.tool()
def get_road_segments(highway: str = "Richardson Hwy") -> dict[str, Any]:
    """Retrieves road priority classifications (Tier 1-4), status, and active restrictions.

    Args:
        highway: Name of the highway corridor (default 'Richardson Hwy').

    Returns:
        dict: Priority tiers, closure/chain status, and corridor segments.
    """
    cursor = db.conn.cursor()
    cursor.execute("SELECT * FROM road_segments WHERE highway = ? ORDER BY start_milepost ASC", (highway,))
    rows = cursor.fetchall()
    segments = []
    for r in rows:
        segments.append({
            "segment_id": r["segment_id"],
            "name": r["name"],
            "highway": r["highway"],
            "start_milepost": r["start_milepost"],
            "end_milepost": r["end_milepost"],
            "priority_tier": r["priority_tier"],
            "status": r["status"],
            "restrictions": r["restrictions"],
            "coordinates": json.loads(r["coordinates_json"]),
        })

    return {
        "highway": highway,
        "segment_count": len(segments),
        "segments": segments,
    }


@mcp.tool()
def dispatch_plow(
    plow_id: str,
    target_segment: str,
    blade_mode: str,
    spreader_rate_lbs_per_mile: int,
    approval_token: str = "",
) -> dict[str, Any]:
    """[MUTATING - GATED] Dispatches a snowplow to an active highway segment.

    Requires an operator HITL approval token to execute.

    Args:
        plow_id: ID of the snowplow (e.g. 'Plow-102').
        target_segment: Target segment name or ID.
        blade_mode: 'DOWN_PLOWING', 'WING_EXTENDED', or 'ROTARY_BLOWING'.
        spreader_rate_lbs_per_mile: Discharge rate (0 to 500 lbs/mile).
        approval_token: Ephemeral approval token signed by operator.

    Returns:
        dict: Dispatch confirmation or rejection with error details.
    """
    if not approval_token or not (approval_token.startswith("tok_") or approval_token.startswith("ACT-")):
        return {
            "success": False,
            "error_code": "HITL_APPROVAL_REQUIRED",
            "message": (
                f"Action dispatch_plow for {plow_id} requires explicit human operator confirmation. "
                "Approval token is missing or invalid."
            ),
        }

    cursor = db.conn.cursor()
    cursor.execute("SELECT * FROM plows WHERE plow_id = ?", (plow_id,))
    plow = cursor.fetchone()
    if not plow:
        return {"success": False, "error_code": "PLOW_NOT_FOUND", "message": f"Plow '{plow_id}' not found."}

    # Update plow state in DB
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    dispatch_id = f"DSP-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}-{plow_id}"

    with db.conn:
        db.conn.execute("""
            UPDATE plows
            SET blade_status = ?, discharge_rate_lbs_per_mile = ?, status = 'ACTIVE_DISPATCHED', updated_at = ?
            WHERE plow_id = ?
        """, (blade_mode, spreader_rate_lbs_per_mile, now_iso, plow_id))

        db.conn.execute("""
            INSERT INTO audit_log (action_type, details_json, approval_token, timestamp)
            VALUES (?, ?, ?, ?)
        """, (
            "DISPATCH_PLOW",
            json.dumps({
                "dispatch_id": dispatch_id,
                "plow_id": plow_id,
                "target_segment": target_segment,
                "blade_mode": blade_mode,
                "spreader_rate_lbs_per_mile": spreader_rate_lbs_per_mile,
            }),
            approval_token,
            now_iso
        ))

    return {
        "success": True,
        "dispatch_id": dispatch_id,
        "plow_id": plow_id,
        "target_segment": target_segment,
        "blade_mode": blade_mode,
        "spreader_rate_lbs_per_mile": spreader_rate_lbs_per_mile,
        "status": "DISPATCH_CONFIRMED",
        "timestamp": now_iso,
        "message": f"Plow {plow_id} successfully dispatched to {target_segment}.",
    }


@mcp.tool()
def update_road_status(
    highway: str,
    start_mp: float,
    end_mp: float,
    status: str,
    restriction: str,
    approval_token: str = "",
) -> dict[str, Any]:
    """[MUTATING - GATED] Updates highway operational status, closures, or restrictions.

    Requires an operator HITL approval token to execute.

    Args:
        highway: Highway name (e.g. 'Richardson Hwy').
        start_mp: Starting milepost.
        end_mp: Ending milepost.
        status: 'OPEN', 'CHAINS_REQUIRED', 'CONVOY_ONLY', or 'CLOSED'.
        restriction: Specific restriction narrative.
        approval_token: Ephemeral approval token signed by operator.

    Returns:
        dict: Update confirmation or rejection details.
    """
    if not approval_token or not (approval_token.startswith("tok_") or approval_token.startswith("ACT-")):
        return {
            "success": False,
            "error_code": "HITL_APPROVAL_REQUIRED",
            "message": (
                f"Action update_road_status for {highway} MP {start_mp}-{end_mp} requires explicit "
                "human operator confirmation. Approval token is missing or invalid."
            ),
        }

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    update_id = f"UPD-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"

    with db.conn:
        db.conn.execute("""
            UPDATE road_segments
            SET status = ?, restrictions = ?
            WHERE highway = ? AND start_milepost >= ? AND end_milepost <= ?
        """, (status, restriction, highway, start_mp - 1.0, end_mp + 1.0))

        db.conn.execute("""
            INSERT INTO audit_log (action_type, details_json, approval_token, timestamp)
            VALUES (?, ?, ?, ?)
        """, (
            "UPDATE_ROAD_STATUS",
            json.dumps({
                "update_id": update_id,
                "highway": highway,
                "start_mp": start_mp,
                "end_mp": end_mp,
                "status": status,
                "restriction": restriction,
            }),
            approval_token,
            now_iso
        ))

    return {
        "success": True,
        "update_id": update_id,
        "highway": highway,
        "milepost_range": f"MP {start_mp} to MP {end_mp}",
        "new_status": status,
        "restriction": restriction,
        "timestamp": now_iso,
        "message": f"Road status for {highway} MP {start_mp}-{end_mp} updated to {status}.",
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
