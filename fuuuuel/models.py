"""Pydantic models for fuuuuel."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel


class Country(str, Enum):
    FR = "FR"
    CH = "CH"


class Currency(str, Enum):
    EUR = "EUR"
    CHF = "CHF"


class FuelType(str, Enum):
    """Fuel types. Use FuelType.parse() for flexible matching."""

    DIESEL = "diesel"
    SP95 = "sp95"
    SP98 = "sp98"
    E10 = "e10"
    E85 = "e85"
    GPLC = "gplc"

    @classmethod
    def parse(cls, value: str) -> "FuelType":
        """Parse a fuel type string flexibly (case-insensitive, aliases)."""
        v = value.strip().lower()
        aliases = {
            "diesel": cls.DIESEL,
            "gazole": cls.DIESEL,
            "gasoil": cls.DIESEL,
            "sp95": cls.SP95,
            "sans plomb 95": cls.SP95,
            "sp98": cls.SP98,
            "sans plomb 98": cls.SP98,
            "e10": cls.E10,
            "sp95-e10": cls.E10,
            "e85": cls.E85,
            "gplc": cls.GPLC,
            "gpl": cls.GPLC,
        }
        if v in aliases:
            return aliases[v]
        # Try enum value directly
        try:
            return cls(v)
        except ValueError:
            pass
        raise ValueError(f"Unknown fuel type: {value!r}")


class FuelPrice(BaseModel):
    fuel: FuelType
    price: float
    currency: Currency
    updated_at: datetime | None = None


class Station(BaseModel):
    id: str
    name: str | None = None
    brand: str | None = None
    address: str | None = None
    city: str | None = None
    postcode: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    country: Country
    prices: list[FuelPrice] = []
    distance_km: float | None = None


class ConfigStation(BaseModel):
    id: str
    label: str
    country: Country
