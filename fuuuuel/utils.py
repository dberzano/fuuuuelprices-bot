"""Shared utilities."""

import httpx


def api_get(url: str) -> dict | list:
    """GET request returning parsed JSON."""
    resp = httpx.get(url, headers={"User-Agent": "fuuuuel/0.1"}, timeout=15, follow_redirects=True)
    return resp.json()


def country_flag(country_code: str) -> str:
    """Convert 2-letter country code to flag emoji. e.g. 'FR' → '🇫🇷'."""
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in country_code.upper())
