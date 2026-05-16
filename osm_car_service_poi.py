"""
Collect car service POIs within 1 km of Spixstr. 13, 81539 Munich, Germany
using OpenStreetMap data via the Nominatim and Overpass APIs.

Usage:
    python osm_car_service_poi.py

Requirements:
    pip install requests pandas

Network access:
    - Geocoding:  https://nominatim.openstreetmap.org  (Nominatim)
    - POI data:   https://overpass-api.de              (Overpass API)
"""

import requests
import pandas as pd

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

ADDRESS = "Spixstraße 13, 81539 Munich, Germany"
RADIUS_METERS = 1000

# Pre-geocoded fallback coordinates for Spixstraße 13, 81539 München
# (used when Nominatim is unavailable)
FALLBACK_LAT = 48.1088
FALLBACK_LON = 11.5759

# OSM tag pairs that represent car-related services
CAR_SERVICE_FILTERS = [
    ("shop",    "car_repair"),        # general repair / workshop
    ("shop",    "car"),               # dealerships
    ("shop",    "car_parts"),         # spare parts
    ("shop",    "tyres"),             # tyre fitting
    ("amenity", "fuel"),              # petrol / gas stations
    ("amenity", "car_wash"),          # car washes
    ("amenity", "car_rental"),        # car rental
    ("amenity", "vehicle_inspection"),# TÜV / MOT
]


def geocode_address(address: str) -> tuple[float, float]:
    """Return (lat, lon) for the given free-text address using Nominatim."""
    response = requests.get(
        NOMINATIM_URL,
        params={"q": address, "format": "json", "limit": 1},
        # Nominatim requires a descriptive User-Agent that identifies your app
        headers={"User-Agent": "osm-car-service-poi/1.0 (github.com/your-org/your-repo)"},
        timeout=10,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError(f"Address not found: {address}")
    return float(results[0]["lat"]), float(results[0]["lon"])


def build_overpass_query(lat: float, lon: float, radius: int) -> str:
    """Build an Overpass QL query for car service nodes/ways inside *radius* metres."""
    union_parts = []
    for key, value in CAR_SERVICE_FILTERS:
        # Query both point features (node) and area features (way)
        union_parts.append(f'  node["{key}"="{value}"](around:{radius},{lat},{lon});')
        union_parts.append(f'  way["{key}"="{value}"](around:{radius},{lat},{lon});')

    return f"""
[out:json][timeout:30];
(
{"".join(union_parts)}
);
out center tags;
"""


def fetch_pois(lat: float, lon: float, radius: int) -> list[dict]:
    """Query Overpass API and return a list of normalised POI dicts."""
    query = build_overpass_query(lat, lon, radius)
    response = requests.post(OVERPASS_URL, data={"data": query}, timeout=60)
    response.raise_for_status()

    pois = []
    for el in response.json().get("elements", []):
        tags = el.get("tags", {})

        # Nodes have lat/lon directly; ways expose a centroid under "center"
        if el["type"] == "node":
            poi_lat, poi_lon = el.get("lat"), el.get("lon")
        else:
            center = el.get("center", {})
            poi_lat, poi_lon = center.get("lat"), center.get("lon")

        pois.append({
            "osm_type":      el["type"],
            "osm_id":        el["id"],
            "name":          tags.get("name", ""),
            "category":      tags.get("shop") or tags.get("amenity") or "",
            "brand":         tags.get("brand", ""),
            "opening_hours": tags.get("opening_hours", ""),
            "phone":         tags.get("phone", tags.get("contact:phone", "")),
            "website":       tags.get("website", tags.get("contact:website", "")),
            "street":        tags.get("addr:street", ""),
            "housenumber":   tags.get("addr:housenumber", ""),
            "postcode":      tags.get("addr:postcode", ""),
            "city":          tags.get("addr:city", ""),
            "lat":           poi_lat,
            "lon":           poi_lon,
        })
    return pois


def main():
    # ── Step 1: geocode the origin address ──────────────────────────────────
    try:
        lat, lon = geocode_address(ADDRESS)
        print(f"Geocoded '{ADDRESS}'\n  → lat={lat}, lon={lon}")
    except Exception as exc:
        print(f"Geocoding failed ({exc}). Using pre-geocoded coordinates.")
        lat, lon = FALLBACK_LAT, FALLBACK_LON
        print(f"  → lat={lat}, lon={lon} (fallback)")

    # ── Step 2: query Overpass for POIs ─────────────────────────────────────
    print(f"\nQuerying Overpass API for car service POIs within {RADIUS_METERS} m …")
    try:
        pois = fetch_pois(lat, lon, RADIUS_METERS)
    except Exception as exc:
        print(f"Overpass query failed: {exc}")
        return

    print(f"Found {len(pois)} POI(s).\n")
    if not pois:
        print("No car service POIs found in this area.")
        return

    # ── Step 3: display and save results ────────────────────────────────────
    df = pd.DataFrame(pois).sort_values(["category", "name"]).reset_index(drop=True)

    pd.set_option("display.max_columns", None)
    pd.set_option("display.max_rows", None)
    pd.set_option("display.width", 140)
    print(df[["name", "category", "brand", "street", "housenumber",
              "postcode", "phone", "lat", "lon"]].to_string())

    output_file = "car_service_poi_munich.json"
    df.to_json(output_file, orient="records", force_ascii=False, indent=2)
    print(f"\nFull results saved to '{output_file}'")


if __name__ == "__main__":
    main()
