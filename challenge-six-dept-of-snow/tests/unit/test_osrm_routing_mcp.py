"""Unit tests for OSRM Routing MCP Server and geospatial fallback algorithms."""

from unittest.mock import MagicMock, patch
from app.mcp_servers.osrm_routing import (
    _haversine_distance_miles,
    compute_deadhead_matrix,
    find_nearest_road_point,
    get_plow_route,
)


def test_haversine_calculation():
    """Verify great-circle distance calculation along Richardson Highway."""
    valdez = [-146.3483, 61.1308]        # MP 0
    thompson_pass = [-145.7350, 61.1300] # MP 26 (~20-25 air miles)
    dist = _haversine_distance_miles(valdez, thompson_pass)
    assert 20.0 <= dist <= 26.0


def test_get_plow_route_fallback():
    """Verify routing fallback when OSRM backend container is offline."""
    valdez = [-146.3483, 61.1308]
    thompson_pass = [-145.7350, 61.1300]

    # Without live OSRM, should cleanly fall back to mountain heuristic
    route = get_plow_route(coordinates=[valdez, thompson_pass], profile="truck")
    assert route["status"] == "DEGRADED - ESTIMATED_ROUTING"
    assert route["routing_engine"] == "HAVERSINE_MOUNTAIN_FALLBACK"
    assert route["distance_miles"] > 25.0
    assert route["duration_minutes"] > 50.0  # At 25 mph mountain pace


def test_get_plow_route_hazard_avoidance():
    """Verify hazard avoidance detour is applied when hazard intersects route."""
    valdez = [-146.3483, 61.1308]
    thompson_pass = [-145.7350, 61.1300]
    hazard_pt = [-145.7350, 61.1300]  # Active avalanche at Thompson Pass

    route = get_plow_route(
        coordinates=[valdez, thompson_pass],
        avoid_hazard_coordinates=[hazard_pt],
        profile="truck",
    )
    assert route["hazard_avoidance_applied"] is True


def test_compute_deadhead_matrix():
    """Verify ranking of plows by ETA to incident."""
    plow_valdez = [-146.3483, 61.1308]   # MP 0
    plow_tp = [-145.7350, 61.1300]       # MP 26
    plow_ernestine = [-145.2450, 61.4280] # MP 62

    incident_keystone = [-145.8920, 61.1685]  # MP 15

    matrix = compute_deadhead_matrix(
        plow_coordinates=[plow_valdez, plow_tp, plow_ernestine],
        incident_coordinate=incident_keystone,
    )
    assert "ranked_plow_assignments" in matrix
    ranked = matrix["ranked_plow_assignments"]
    assert len(ranked) == 3

    # Closest plow should have shortest deadhead ETA
    assert ranked[0]["deadhead_eta_minutes"] <= ranked[1]["deadhead_eta_minutes"]
    assert ranked[1]["deadhead_eta_minutes"] <= ranked[2]["deadhead_eta_minutes"]


def test_find_nearest_road_point():
    """Verify snapping GPS coordinate to road point."""
    res = find_nearest_road_point(latitude=61.1308, longitude=-146.3483)
    assert "snapped_location" in res
    assert res["snapped_location"]["latitude"] == 61.1308
    assert res["snapped_location"]["longitude"] == -146.3483


def test_osrm_mock_server_response():
    """Test successful OSRM HTTP response handling when backend is reachable."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "code": "Ok",
        "routes": [
            {
                "distance": 41842.9,  # ~26.0 miles in meters
                "duration": 2800.0,   # seconds
                "geometry": "encoded_polyline_xyz",
                "legs": [{"steps": [{"name": "Richardson Highway", "distance": 41842.9}]}]
            }
        ]
    }

    with patch("httpx.Client.get", return_value=mock_response):
        route = get_plow_route(
            coordinates=[[-146.3483, 61.1308], [-145.7350, 61.1300]],
            profile="truck"
        )
        assert route["status"] == "OPTIMAL"
        assert route["routing_engine"] == "OSRM_DOCKER_ALASKA"
        assert 25.0 <= route["distance_miles"] <= 27.0
        # For truck profile at 25 mph: ~26 miles / 25 mph * 60 = ~62 minutes
        assert 55.0 <= route["duration_minutes"] <= 66.0
