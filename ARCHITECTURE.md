# fuuuuel — Architecture

## Overview

```
fuuuuel/
├── __init__.py          # Package entry, re-exports main
├── cli.py              # CLI (argparse), display logic, config loading
├── models.py           # Pydantic models (shared across all providers)
├── utils.py            # Shared helpers (api_get)
└── providers/
    ├── __init__.py     # Exports Provider base + all implementations
    ├── base.py         # Abstract base class
    ├── france.py       # FranceProvider
    └── switzerland.py  # SwitzerlandProvider
```

## Models (`models.py`)

| Model | Purpose |
|-------|---------|
| `Country` | Enum: `FR`, `CH`, ... |
| `Currency` | Enum: `EUR`, `CHF`, ... |
| `FuelType` | Enum: `DIESEL`, `SP95`, `SP98`, `E10`, `E85`, `GPLC`. Has `.parse()` classmethod with aliases (e.g. "gazole" → DIESEL) |
| `FuelPrice` | One price entry: fuel type + price (float) + currency + updated_at |
| `Station` | Unified station: id, name, brand, address, city, postcode, lat, lng, country, prices[], distance_km |
| `ConfigStation` | What's stored in config.json: id, label, country |

## Provider interface (`providers/base.py`)

```python
class Provider(ABC):
    def fetch_stations(self, stations: list[ConfigStation]) -> list[Station]: ...
    def search(self, cp: str | None, ville: str | None) -> list[Station]: ...
```

Every provider must implement these two methods:
- **`fetch_stations`**: Given configured station entries, fetch current prices and return `Station` models
- **`search`**: Given postcode and/or city, find stations and return `Station` models

## Adding a new country

1. **Create `fuuuuel/providers/yourcountry.py`**

   ```python
   from fuuuuel.models import ConfigStation, Country, Currency, FuelPrice, FuelType, Station
   from fuuuuel.providers.base import Provider
   from fuuuuel.utils import api_get

   class YourCountryProvider(Provider):
       def fetch_stations(self, stations: list[ConfigStation]) -> list[Station]:
           # Call your API, map response to Station models
           # Set currency to the native currency of prices
           ...

       def search(self, cp: str | None = None, ville: str | None = None) -> list[Station]:
           # Search by postcode/city, return Station models
           ...
   ```

2. **Add your country to enums in `models.py`**

   ```python
   class Country(str, Enum):
       FR = "FR"
       CH = "CH"
       DE = "DE"  # new

   class Currency(str, Enum):
       EUR = "EUR"
       CHF = "CHF"
       # EUR already covers DE, no change needed
   ```

3. **Register in `providers/__init__.py`**

   ```python
   from fuuuuel.providers.yourcountry import YourCountryProvider
   __all__ = [..., "YourCountryProvider"]
   ```

4. **Register in `cli.py` PROVIDERS dict**

   ```python
   PROVIDERS = {
       Country.FR: FranceProvider(),
       Country.CH: SwitzerlandProvider(),
       Country.DE: YourCountryProvider(),  # new
   }
   ```

5. **Add stations to `config.json`**

   ```json
   {"id": "some-id", "label": "Aral Konstanz", "country": "DE"}
   ```

That's it. The CLI, display logic, and currency conversion all work generically on `Station` models — no country-specific display code needed.

## Key design decisions

- **Currency conversion at display time**: Prices are stored in their native currency. Conversion to CHF (sort column) uses the live EUR→CHF rate from frankfurter.app.
- **FuelType aliases**: `FuelType.parse()` handles mapping between country-specific names (e.g. "gazole", "diesel", "gasoil" all → `FuelType.DIESEL`).
- **Station IDs are strings**: FR uses numeric IDs (stored as str), CH uses UUIDs. All compared as strings.
- **Provider handles its own API quirks**: Geocoding for CH, field mapping for FR — all encapsulated in the provider, invisible to CLI.

## Config format

```json
{
  "exchange_api": {"base_url": "https://api.frankfurter.app"},
  "fuels": ["diesel", "e10", "sp95"],
  "stations": [
    {"id": "1710001", "label": "Hyper U Thoiry", "country": "FR"},
    {"id": "6a0b...", "label": "Avia Petit-Lancy", "country": "CH"}
  ]
}
```

## CLI commands

- `fuuuuel me [type]` — Show prices for all configured stations (all countries), sorted by CHF
- `fuuuuel search --country fr|ch --cp X --city Y` — Search stations, interactive add to config
