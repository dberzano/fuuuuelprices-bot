"""France fuel price provider (data.economie.gouv.fr)."""

from datetime import datetime
from urllib.parse import urlencode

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

API_URL = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/prix-des-carburants-en-france-flux-instantane-v2/records"

# Mapping from FR API field names to FuelType
_FUEL_FIELDS: list[tuple[str, str, FuelType]] = [
    ("gazole_prix", "gazole_maj", FuelType.DIESEL),
    ("sp95_prix", "sp95_maj", FuelType.SP95),
    ("sp98_prix", "sp98_maj", FuelType.SP98),
    ("e10_prix", "e10_maj", FuelType.E10),
    ("e85_prix", "e85_maj", FuelType.E85),
    ("gplc_prix", "gplc_maj", FuelType.GPLC),
]


def _parse_station(rec: dict) -> Station:
    """Parse a FR API record into a Station model."""
    prices = []
    for price_field, maj_field, fuel_type in _FUEL_FIELDS:
        price = rec.get(price_field)
        if price is None:
            continue
        maj = rec.get(maj_field)
        updated_at = None
        if maj:
            try:
                updated_at = datetime.fromisoformat(maj)
            except ValueError:
                pass
        prices.append(
            FuelPrice(
                fuel=fuel_type,
                price=float(price),
                currency=Currency.EUR,
                updated_at=updated_at,
            )
        )

    geom = rec.get("geom") or {}
    return Station(
        id=str(rec["id"]),
        address=rec.get("adresse"),
        city=rec.get("ville"),
        postcode=rec.get("cp"),
        latitude=geom.get("lat"),
        longitude=geom.get("lon"),
        country=Country.FR,
        prices=prices,
    )


class FranceProvider(Provider):
    """Fetch fuel prices from the French government open data API."""

    def fetch_stations(self, stations: list[ConfigStation]) -> list[Station]:
        if not stations:
            return []
        ids = [s.id for s in stations]
        id_filter = " OR ".join(f"id={sid}" for sid in ids)
        params = urlencode({"where": id_filter, "limit": len(ids)})
        url = f"{API_URL}?{params}"
        data = api_get(url)
        return [_parse_station(rec) for rec in data["results"]]

    def search(self, cp: str | None = None, ville: str | None = None) -> list[Station]:
        filters = []
        if cp:
            filters.append(f'cp="{cp}"')
        if ville:
            filters.append(f'ville like "{ville}%"')
        if not filters:
            return []
        params = urlencode({"where": " AND ".join(filters), "limit": 20})
        url = f"{API_URL}?{params}"
        data = api_get(url)
        return [_parse_station(rec) for rec in data["results"]]
