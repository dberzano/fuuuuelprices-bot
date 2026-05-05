"""Fuel price providers."""

from fuuuuel.providers.base import Provider
from fuuuuel.providers.france import FranceProvider
from fuuuuel.providers.switzerland import SwitzerlandProvider

__all__ = ["Provider", "FranceProvider", "SwitzerlandProvider"]
