"""Custom MCP Server wrapping Dog API v2.

This server provides tools to search, filter, compare, and get detailed
information about dog breeds and breed groups, as well as random dog facts.
Uses FastMCP with stdio transport.
"""

import json
import time
from typing import Any

import httpx

try:
    from mcp.server.fastmcp import FastMCP
except (ImportError, ModuleNotFoundError):
    from mcp.server.mcpserver import MCPServer as FastMCP

# Initialize FastMCP server
mcp = FastMCP("Dog API v2")

DOG_API_BASE = "https://dogapi.dog/api/v2"
CACHE_TTL_SECONDS = 300  # 5 minutes in-memory cache

# In-memory cache store
_CACHE: dict[str, Any] = {
    "last_fetched": 0.0,
    "breeds": [],
    "groups": [],
    "group_id_map": {},
}


def _flatten_breed(
    breed_record: dict[str, Any], group_id_map: dict[str, str]
) -> dict[str, Any]:
    """Flatten JSON:API breed record into a simplified dictionary structure."""
    breed_id = breed_record.get("id", "")
    attrs = breed_record.get("attributes", {})
    rels = breed_record.get("relationships", {})

    # Resolve group name from relationships
    group_data = rels.get("group", {}).get("data")
    group_id = group_data.get("id") if group_data else None
    group_name = group_id_map.get(group_id, "Unknown") if group_id else "Unknown"

    # Flatten images with attribution
    raw_images = attrs.get("images", [])
    images = []
    for img in raw_images:
        images.append(
            {
                "id": img.get("id"),
                "url": img.get("url"),
                "thumb": img.get("thumb"),
                "medium": img.get("medium"),
                "large": img.get("large"),
                "attribution": img.get("attribution", {}),
            }
        )

    traits = attrs.get("traits", {})

    return {
        "id": breed_id,
        "name": attrs.get("name", ""),
        "description": attrs.get("description", ""),
        "group": group_name,
        "group_id": group_id,
        "hypoallergenic": attrs.get("hypoallergenic", False),
        "life": attrs.get("life", {}),  # {"min": int, "max": int}
        "weight_male": attrs.get("male_weight", {}),
        "weight_female": attrs.get("female_weight", {}),
        "height_male": attrs.get("male_height", {}),
        "height_female": attrs.get("female_height", {}),
        "coat": attrs.get("coat", {}),
        "origin": attrs.get("origin", {}),
        "traits": traits,  # energy, barking, shedding, grooming, trainability, apartment_friendly, etc.
        "other_names": attrs.get("other_names", []),
        "recognized_by": attrs.get("recognized_by", []),
        "sources": attrs.get("sources", []),
        "images": images,
    }


def _flatten_group(group_record: dict[str, Any]) -> dict[str, Any]:
    """Flatten JSON:API group record into a simplified dictionary structure."""
    group_id = group_record.get("id", "")
    attrs = group_record.get("attributes", {})
    rels = group_record.get("relationships", {})
    breed_rels = rels.get("breeds", {}).get("data", [])

    return {
        "id": group_id,
        "name": attrs.get("name", ""),
        "breed_count": len(breed_rels),
        "breed_ids": [b.get("id") for b in breed_rels if isinstance(b, dict)],
    }


def _ensure_cache_updated() -> None:
    """Fetch and update cached breeds and groups if cache expired (> 5 minutes)."""
    now = time.time()
    if now - _CACHE["last_fetched"] < CACHE_TTL_SECONDS and _CACHE["breeds"]:
        return

    with httpx.Client(timeout=15.0) as client:
        # Fetch groups first to build group_id -> group_name mapping
        groups_res = client.get(f"{DOG_API_BASE}/groups")
        groups_res.raise_for_status()
        groups_json = groups_res.json().get("data", [])

        flat_groups = []
        group_id_map = {}
        for g in groups_json:
            fg = _flatten_group(g)
            flat_groups.append(fg)
            group_id_map[fg["id"]] = fg["name"]

        # Fetch breeds (page[size]=1000)
        breeds_res = client.get(f"{DOG_API_BASE}/breeds?page[size]=1000")
        breeds_res.raise_for_status()
        breeds_json = breeds_res.json().get("data", [])

        flat_breeds = []
        for b in breeds_json:
            flat_breeds.append(_flatten_breed(b, group_id_map))

        _CACHE["groups"] = flat_groups
        _CACHE["group_id_map"] = group_id_map
        _CACHE["breeds"] = flat_breeds
        _CACHE["last_fetched"] = now


@mcp.tool()
def search_breeds(query: str) -> str:
    """Search dog breeds by keyword across breed name, description, temperament, or origin.

    Args:
        query: Keyword to search for (e.g., 'poodle', 'retriever', 'calm', 'germany').

    Returns:
        JSON string containing a list of matching breed dicts with flattened attributes, traits, and images.
    """
    _ensure_cache_updated()
    q = query.strip().lower()
    if not q:
        return json.dumps(_CACHE["breeds"][:10], indent=2)

    matches = []
    for b in _CACHE["breeds"]:
        name_match = q in b["name"].lower()
        desc_match = q in b["description"].lower()
        other_match = any(q in alias.lower() for alias in b.get("other_names", []))
        origin_match = any(
            q in str(val).lower() for val in b.get("origin", {}).values()
        )

        temperament = b.get("traits", {}).get("temperament", [])
        temp_match = False
        if isinstance(temperament, list):
            temp_match = any(q in t.lower() for t in temperament)
        elif isinstance(temperament, str):
            temp_match = q in temperament.lower()

        if name_match or desc_match or other_match or origin_match or temp_match:
            matches.append(b)

    return json.dumps(matches, indent=2)


@mcp.tool()
def find_breeds(
    min_apartment_friendly: int | None = None,
    max_barking: int | None = None,
    max_shedding: int | None = None,
    min_good_with_children: int | None = None,
    min_good_with_dogs: int | None = None,
    min_energy: int | None = None,
    max_energy: int | None = None,
    min_trainability: int | None = None,
    max_grooming: int | None = None,
    hypoallergenic: bool | None = None,
    group_name: str | None = None,
) -> str:
    """Filter breeds based on trait rating thresholds (1-5 scale, 5 = highest/most), hypoallergenic status, or group.

    Note on Trait Ratings (1 to 5 scale):
    - 5 means MORE of that trait (e.g. energy=5 is high energy, barking=5 is frequent barker, apartment_friendly=5 is great for apartments, shedding=1 is low shedding).

    Args:
        min_apartment_friendly: Minimum apartment suitability (1-5).
        max_barking: Maximum barking level (1-5, e.g. 1-2 for quiet breeds).
        max_shedding: Maximum shedding level (1-5, e.g. 1-2 for low shedding).
        min_good_with_children: Minimum friendliness with kids (1-5).
        min_good_with_dogs: Minimum friendliness with other dogs (1-5).
        min_energy: Minimum energy level (1-5).
        max_energy: Maximum energy level (1-5).
        min_trainability: Minimum trainability rating (1-5).
        max_grooming: Maximum grooming maintenance rating (1-5).
        hypoallergenic: Filter by hypoallergenic status (True or False).
        group_name: Name of group (e.g. 'Toy Group', 'Herding Group', 'Terrier Group').

    Returns:
        JSON string containing list of matching breed dicts with traits, description, and images.
    """
    _ensure_cache_updated()
    results = []

    for b in _CACHE["breeds"]:
        traits = b.get("traits", {})

        if (
            min_apartment_friendly is not None
            and traits.get("apartment_friendly", 0) < min_apartment_friendly
        ):
            continue
        if max_barking is not None and traits.get("barking", 5) > max_barking:
            continue
        if max_shedding is not None and traits.get("shedding", 5) > max_shedding:
            continue
        if (
            min_good_with_children is not None
            and traits.get("good_with_children", 0) < min_good_with_children
        ):
            continue
        if (
            min_good_with_dogs is not None
            and traits.get("good_with_dogs", 0) < min_good_with_dogs
        ):
            continue
        if min_energy is not None and traits.get("energy", 0) < min_energy:
            continue
        if max_energy is not None and traits.get("energy", 5) > max_energy:
            continue
        if (
            min_trainability is not None
            and traits.get("trainability", 0) < min_trainability
        ):
            continue
        if max_grooming is not None and traits.get("grooming", 5) > max_grooming:
            continue
        if hypoallergenic is not None and b.get("hypoallergenic") != hypoallergenic:
            continue
        if group_name and group_name.strip().lower() not in b.get("group", "").lower():
            continue

        results.append(b)

    return json.dumps(results, indent=2)


@mcp.tool()
def get_breed(breed_id_or_name: str) -> str:
    """Get full details for a specific breed by ID or name.

    Args:
        breed_id_or_name: The breed UUID or breed name (case-insensitive, e.g. 'Golden Retriever' or 'beagle').

    Returns:
        JSON string of flattened breed dictionary including full traits, coat, origin, images with attribution, or error dict.
    """
    _ensure_cache_updated()
    target = breed_id_or_name.strip().lower()

    # Exact ID match
    for b in _CACHE["breeds"]:
        if b["id"].lower() == target:
            return json.dumps(b, indent=2)

    # Exact name match
    for b in _CACHE["breeds"]:
        if b["name"].lower() == target:
            return json.dumps(b, indent=2)

    # Substring name match
    for b in _CACHE["breeds"]:
        if target in b["name"].lower():
            return json.dumps(b, indent=2)

    return json.dumps({"error": f"Breed '{breed_id_or_name}' not found."}, indent=2)


@mcp.tool()
def compare_breeds(breed_identifiers: list[str]) -> str:
    """Compare two or more dog breeds side-by-side by their names or IDs.

    Args:
        breed_identifiers: List of breed names or IDs (e.g., ['Corgi', 'Beagle']).

    Returns:
        JSON string of comparison dict containing side-by-side traits, size, life span, coat, hypoallergenic status, and images.
    """
    _ensure_cache_updated()
    found_breeds = []
    missing = []

    for item in breed_identifiers:
        raw_res = get_breed(item)
        b_dict = json.loads(raw_res)
        if "error" in b_dict:
            missing.append(item)
        else:
            found_breeds.append(b_dict)

    if not found_breeds:
        return json.dumps(
            {"error": "None of the specified breeds were found.", "missing": missing},
            indent=2,
        )

    comparison: dict[str, Any] = {
        "breeds_compared": [b["name"] for b in found_breeds],
        "missing_query": missing,
        "comparison_table": [],
    }

    for b in found_breeds:
        comparison["comparison_table"].append(
            {
                "id": b["id"],
                "name": b["name"],
                "group": b["group"],
                "hypoallergenic": b["hypoallergenic"],
                "life_expectancy": f"{b['life'].get('min', '?')}-{b['life'].get('max', '?')} years",
                "weight_male_kg": f"{b['weight_male'].get('min', '?')}-{b['weight_male'].get('max', '?')} kg",
                "height_male_cm": f"{b['height_male'].get('min', '?')}-{b['height_male'].get('max', '?')} cm",
                "coat_type": b["coat"].get("type", "Unknown"),
                "traits": b["traits"],
                "primary_image": b["images"][0] if b.get("images") else None,
            }
        )

    return json.dumps(comparison, indent=2)


@mcp.tool()
def list_groups() -> str:
    """List all dog breed groups from Dog API v2.

    Returns:
        JSON string of group dicts with group ID, group name, breed count, and breed IDs.
    """
    _ensure_cache_updated()
    return json.dumps(_CACHE["groups"], indent=2)


@mcp.tool()
def random_dog_facts(limit: int = 1) -> str:
    """Fetch uncached random dog facts from the Dog API v2.

    Args:
        limit: Number of facts to fetch (1 to 5).

    Returns:
        JSON string containing list of fact strings.
    """
    num_facts = max(1, min(5, limit))
    with httpx.Client(timeout=10.0) as client:
        res = client.get(f"{DOG_API_BASE}/facts?limit={num_facts}")
        res.raise_for_status()
        data = res.json().get("data", [])
        facts = []
        for item in data:
            body = item.get("attributes", {}).get("body")
            if body:
                facts.append(body)
        return json.dumps(facts, indent=2)


if __name__ == "__main__":
    mcp.run(transport="stdio")
