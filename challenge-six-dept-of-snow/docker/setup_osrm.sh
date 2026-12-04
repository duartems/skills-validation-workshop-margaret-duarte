#!/usr/bin/env bash
set -euo pipefail

# Setup script for OSRM Alaska Heavy-Vehicle Routing Engine
DATA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/data"
mkdir -p "${DATA_DIR}"

echo "=== Alaska OSRM Data Setup ==="
cd "${DATA_DIR}"

if [ ! -f "alaska-latest.osm.pbf" ]; then
    echo "Downloading Alaska OpenStreetMap extract..."
    curl -L -O https://download.geofabrik.de/north-america/us/alaska-latest.osm.pbf
fi

if [ ! -f "alaska-latest.osrm" ]; then
    echo "Processing OSM data with OSRM backend container (MLD algorithm)..."
    docker run -t -v "${DATA_DIR}:/data" osrm/osrm-backend:latest osrm-extract -p /opt/car.lua /data/alaska-latest.osm.pbf
    docker run -t -v "${DATA_DIR}:/data" osrm/osrm-backend:latest osrm-partition /data/alaska-latest.osrm
    docker run -t -v "${DATA_DIR}:/data" osrm/osrm-backend:latest osrm-customize /data/alaska-latest.osrm
fi

echo "OSRM Alaska data prepared successfully at ${DATA_DIR}."
echo "Run 'docker compose -f docker/docker-compose.yml up -d' to start the routing engine."
