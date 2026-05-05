"""Base provider interface."""

from abc import ABC, abstractmethod

from fuuuuel.models import ConfigStation, Station


class Provider(ABC):
    """Abstract base for fuel price providers."""

    @abstractmethod
    def fetch_stations(self, stations: list[ConfigStation]) -> list[Station]:
        """Fetch price data for configured stations."""
        ...

    @abstractmethod
    def search(self, cp: str | None = None, ville: str | None = None) -> list[Station]:
        """Search for stations by postcode and/or city."""
        ...
