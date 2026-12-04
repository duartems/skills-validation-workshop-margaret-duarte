"""Unit tests for ADS Backend MCP Server tools and mock database."""

from app.mcp_servers.ads_backend import (
    db,
    dispatch_plow,
    get_crew_status,
    get_fleet_telemetry,
    get_road_segments,
    get_rwis_sensors,
    list_covered_corridors,
    resolve_landmark,
    resolve_segment,
    update_road_status,
)


def test_seed_data_loaded():
    """Verify that all seed files populated SQLite tables on startup."""
    cursor = db.conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM plows")
    assert cursor.fetchone()[0] == 6

    cursor.execute("SELECT COUNT(*) FROM crews")
    assert cursor.fetchone()[0] == 6

    cursor.execute("SELECT COUNT(*) FROM rwis_sensors")
    assert cursor.fetchone()[0] == 5

    cursor.execute("SELECT COUNT(*) FROM road_segments")
    assert cursor.fetchone()[0] == 7


def test_get_fleet_telemetry_all():
    """Test querying all active plows on Richardson Highway."""
    result = get_fleet_telemetry()
    assert result["plow_count"] == 6
    plow_ids = {p["plow_id"] for p in result["plows"]}
    assert "Plow-101" in plow_ids
    assert "Plow-102" in plow_ids
    assert "Plow-103" in plow_ids


def test_get_fleet_telemetry_filtered():
    """Test querying specific plow IDs."""
    result = get_fleet_telemetry(plow_ids=["Plow-102", "Plow-103"])
    assert result["plow_count"] == 2
    for p in result["plows"]:
        assert p["station_id"] == "THOMPSON_PASS_CAMP"


def test_get_crew_status():
    """Test crew shift and fatigue tracking."""
    result = get_crew_status(station_id="THOMPSON_PASS_CAMP")
    assert result["crew_count"] == 2
    for c in result["crews"]:
        assert c["station_id"] == "THOMPSON_PASS_CAMP"
        assert c["consecutive_driving_hours"] <= 12.0
        assert c["fit_for_duty"] is True


def test_get_rwis_sensors_filtering():
    """Test RWIS sensor queries with milepost bounds."""
    # Query Thompson Pass corridor (MP 20 to MP 40)
    result = get_rwis_sensors(milepost_min=20.0, milepost_max=40.0)
    sensor_ids = [s["sensor_id"] for s in result["sensors"]]
    assert "RWIS-TP26" in sensor_ids
    assert "RWIS-TR35" in sensor_ids
    assert "RWIS-ER62" not in sensor_ids


def test_get_road_segments():
    """Test retrieving highway priority tiers and segments."""
    result = get_road_segments(highway="Richardson Hwy")
    assert result["segment_count"] == 7
    # Verify Keystone Canyon and Thompson Pass are Tier 1
    keystone = next(s for s in result["segments"] if s["segment_id"] == "SEG-RICH-02")
    assert keystone["priority_tier"] == 1
    assert "CHAINS_REQUIRED" in keystone["status"]


def test_dispatch_plow_unapproved_rejected():
    """HITL Security Test: dispatch_plow without approval token must be rejected."""
    result = dispatch_plow(
        plow_id="Plow-101",
        target_segment="SEG-RICH-01",
        blade_mode="DOWN_PLOWING",
        spreader_rate_lbs_per_mile=250,
        approval_token="",  # Missing token
    )
    assert result["success"] is False
    assert result["error_code"] == "HITL_APPROVAL_REQUIRED"

    # Verify state in DB was NOT mutated
    cursor = db.conn.cursor()
    cursor.execute("SELECT status FROM plows WHERE plow_id = 'Plow-101'")
    assert cursor.fetchone()[0] == "AVAILABLE"


def test_dispatch_plow_approved_success():
    """HITL Security Test: dispatch_plow with valid approval token must succeed and mutate DB."""
    valid_token = "tok_test_dispatch_plow101"
    result = dispatch_plow(
        plow_id="Plow-101",
        target_segment="SEG-RICH-01",
        blade_mode="DOWN_PLOWING",
        spreader_rate_lbs_per_mile=250,
        approval_token=valid_token,
    )
    assert result["success"] is True
    assert result["status"] == "DISPATCH_CONFIRMED"
    assert "Plow-101" in result["dispatch_id"]

    # Verify state in DB was mutated
    cursor = db.conn.cursor()
    cursor.execute("SELECT blade_status, status FROM plows WHERE plow_id = 'Plow-101'")
    row = cursor.fetchone()
    assert row["blade_status"] == "DOWN_PLOWING"
    assert row["status"] == "ACTIVE_DISPATCHED"

    # Verify audit log entry was written
    cursor.execute("SELECT * FROM audit_log WHERE approval_token = ?", (valid_token,))
    audit = cursor.fetchone()
    assert audit is not None
    assert audit["action_type"] == "DISPATCH_PLOW"


def test_update_road_status_unapproved_rejected():
    """HITL Security Test: update_road_status without approval token must be rejected."""
    result = update_road_status(
        highway="Richardson Hwy",
        start_mp=18.0,
        end_mp=35.0,
        status="CLOSED",
        restriction="Blizzard avalanche danger",
        approval_token="invalid_token_no_prefix",
    )
    assert result["success"] is False
    assert result["error_code"] == "HITL_APPROVAL_REQUIRED"


def test_update_road_status_approved_success():
    """HITL Security Test: update_road_status with valid token updates DB and audit log."""
    valid_token = "tok_test_close_thompson_pass"
    result = update_road_status(
        highway="Richardson Hwy",
        start_mp=18.0,
        end_mp=35.0,
        status="CLOSED",
        restriction="Blizzard avalanche danger",
        approval_token=valid_token,
    )
    assert result["success"] is True
    assert result["new_status"] == "CLOSED"

    # Verify segment updated in DB
    cursor = db.conn.cursor()
    cursor.execute("SELECT status FROM road_segments WHERE segment_id = 'SEG-RICH-03'")
    assert cursor.fetchone()[0] == "CLOSED"

    # Verify audit log
    cursor.execute("SELECT * FROM audit_log WHERE approval_token = ?", (valid_token,))
    assert cursor.fetchone() is not None


def test_list_covered_corridors():
    """Test listing covered and uncovered highway corridors."""
    result = list_covered_corridors()
    assert result["total_corridors"] >= 2
    corridors = {c["highway_name"]: c for c in result["corridors"]}
    assert "Richardson Highway" in corridors
    assert corridors["Richardson Highway"]["covered"] is True
    assert "Glenn Highway" in corridors
    assert corridors["Glenn Highway"]["covered"] is False


def test_resolve_landmark_success_and_alias():
    """Test resolving landmark names and aliases."""
    # Direct match
    res1 = resolve_landmark("Thompson Pass")
    assert res1["resolved"] is True
    assert res1["milepost"] == 26.0

    # Alias match
    res2 = resolve_landmark("Valdez Camp")
    assert res2["resolved"] is True
    assert res2["milepost"] == 0.0

    # Case insensitive match
    res3 = resolve_landmark("keystone canyon")
    assert res3["resolved"] is True
    assert res3["milepost"] == 14.0


def test_resolve_landmark_unknown():
    """Test resolving unknown landmark returns UNKNOWN_LANDMARK error."""
    res = resolve_landmark("Fairbanks Airport")
    assert res["resolved"] is False
    assert res["error_code"] == "UNKNOWN_LANDMARK"


def test_resolve_segment_valid():
    """Test resolving valid highway segment into waypoints."""
    res = resolve_segment("Richardson Hwy", 18.0, 35.0)
    assert res["resolved"] is True
    assert res["highway"] == "Richardson Highway"
    assert len(res["waypoints"]) >= 2


def test_resolve_segment_unknown_highway():
    """Test resolve_segment for non-existent highway."""
    res = resolve_segment("Seward Hwy", 0.0, 50.0)
    assert res["resolved"] is False
    assert res["error_code"] == "UNKNOWN_HIGHWAY"


def test_resolve_segment_not_covered():
    """Test resolve_segment for known but uncovered highway."""
    res = resolve_segment("Glenn Highway", 10.0, 50.0)
    assert res["resolved"] is False
    assert res["error_code"] == "NOT_COVERED"
    assert "Richardson Highway" in res["message"]


def test_resolve_segment_out_of_range():
    """Test resolve_segment for mileposts outside covered extents."""
    res = resolve_segment("Richardson Hwy", 300.0, 350.0)
    assert res["resolved"] is False
    assert res["error_code"] == "OUT_OF_RANGE"
