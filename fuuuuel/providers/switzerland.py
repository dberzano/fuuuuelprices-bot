"""Switzerland fuel price provider (TCS via Firestore)."""

import math
from datetime import datetime
from urllib.parse import urlencode

import httpx

from fuuuuel.models import (
    ConfigStation,
    Country,
    Currency,
    FuelPrice,
    FuelType,
    Station,
)
from fuuuuel.providers.base import Provider
from fuuuuel.utils import api_get

FIRESTORE_BASE = (
    "https://firestore.googleapis.com/v1/projects/gas-prices-prod/databases/(default)/documents"
)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# TCS fuel names → FuelType
_FUEL_MAP = {
    "DIESEL": FuelType.DIESEL,
    "SP95": FuelType.SP95,
    "SP98": FuelType.SP98,
}


def _firestore_post(url: str, body: dict) -> list | dict:
    """POST JSON to Firestore, return parsed response."""
    resp = httpx.post(url, json=body, headers={"User-Agent": "fuuuuel/0.1"}, timeout=30)
    return resp.json()


def _parse_station(doc: dict) -> Station:
    """Parse a Firestore document into a Station model."""
    fields = doc.get("fields", {})
    doc_id = doc["name"].split("/")[-1]

    # Location
    loc = fields.get("location", {}).get("mapValue", {}).get("fields", {})
    lat = loc.get("lat", {}).get("doubleValue")
    lng = loc.get("lng", {}).get("doubleValue")

    # Prices
    prices = []
    fc = fields.get("fuelCollection", {}).get("mapValue", {}).get("fields", {})
    for fuel_name, fuel_data in fc.items():
        fuel_type = _FUEL_MAP.get(fuel_name)
        if not fuel_type:
            continue
        ff = fuel_data.get("mapValue", {}).get("fields", {})
        # Skip deleted fuels
        if ff.get("isDeleted", {}).get("booleanValue", False):
            continue
        price = ff.get("displayPrice", {}).get("doubleValue")
        if price is None:
            continue
        # Get update time from fiability
        fiab = ff.get("fiability", {}).get("mapValue", {}).get("fields", {})
        updated_at = None
        ts = fiab.get("lastPriceUpdate", {}).get("timestampValue")
        if ts:
            try:
                updated_at = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError:
                pass
        prices.append(
            FuelPrice(
                fuel=fuel_type,
                price=price,
                currency=Currency.CHF,
                updated_at=updated_at,
            )
        )

    # Parse address (formattedAddress is like "Rue du Clos 16, 1800 Vevey")
    formatted = fields.get("formattedAddress", {}).get("stringValue", "")
    address = None
    city = None
    postcode = None
    if formatted:
        parts = formatted.split(", ")
        if len(parts) >= 2:
            address = parts[0]
            # Second part might be "1800 Vevey"
            city_part = parts[-1]
            tokens = city_part.split(" ", 1)
            if len(tokens) == 2 and tokens[0].isdigit():
                postcode = tokens[0]
                city = tokens[1]
            else:
                city = city_part

    return Station(
        id=doc_id,
        name=fields.get("displayName", {}).get("stringValue"),
        brand=fields.get("brand", {}).get("stringValue"),
        address=address,
        city=city,
        postcode=postcode,
        latitude=lat,
        longitude=lng,
        country=Country.CH,
        prices=prices,
    )


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine distance in km."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _geocode(query: str) -> tuple[float, float] | None:
    """Geocode a query using Nominatim. Returns (lat, lng) or None."""
    params = urlencode(
        {
            "q": query,
            "countrycodes": "ch",
            "format": "json",
            "limit": 1,
        }
    )
    url = f"{NOMINATIM_URL}?{params}"
    data = api_get(url)
    if not data:
        return None
    return float(data[0]["lat"]), float(data[0]["lon"])


class SwitzerlandProvider(Provider):
    """Fetch fuel prices from TCS Firestore (public, no auth needed)."""

    def fetch_stations(self, stations: list[ConfigStation]) -> list[Station]:
        if not stations:
            return []
        results = []
        for entry in stations:
            url = f"{FIRESTORE_BASE}/stations/{entry.id}"
            try:
                doc = api_get(url)
                results.append(_parse_station(doc))
            except Exception:
                pass
        return results

    def search(self, cp: str | None = None, ville: str | None = None) -> list[Station]:
        query_parts = []
        if cp:
            query_parts.append(cp)
        if ville:
            query_parts.append(ville)
        if not query_parts:
            return []

        coords = _geocode(" ".join(query_parts))
        if not coords:
            return []

        target_lat, target_lng = coords

        # Fetch all stations with location + basic info, then sort by distance
        # Use a bounding box approximation: ~0.3 degrees ≈ 30km
        # Firestore doesn't support geo queries via REST, so fetch all and filter
        body = {
            "structuredQuery": {
                "from": [{"collectionId": "stations"}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": "isDeleted"},
                        "op": "EQUAL",
                        "value": {"booleanValue": False},
                    }
                },
                "limit": 5000,
            }
        }
        url = f"{FIRESTORE_BASE}:runQuery"
        raw = _firestore_post(url, body)

        stations = []
        for item in raw:
            doc = item.get("document")
            if not doc:
                continue
            st = _parse_station(doc)
            if st.latitude is None or st.longitude is None:
                continue
            dist = _haversine_km(target_lat, target_lng, st.latitude, st.longitude)
            st.distance_km = dist
            stations.append(st)

        # Sort by distance and return closest 50
        stations.sort(key=lambda s: s.distance_km)
        return stations[:50]
