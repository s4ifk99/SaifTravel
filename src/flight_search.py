"""Amadeus Flight Offers Search client."""
import os
import time
from dataclasses import dataclass
from typing import Any

import requests

from src.config_loader import get_amadeus_use_test

# Token cache: (token, expires_at)
_token_cache: tuple[str, float] | None = None
TOKEN_BUFFER_SECONDS = 60


def _base_url() -> str:
    return "https://test.api.amadeus.com" if get_amadeus_use_test() else "https://api.amadeus.com"


def _get_token() -> str | None:
    global _token_cache
    key = os.environ.get("AMADEUS_API_KEY")
    secret = os.environ.get("AMADEUS_API_SECRET")
    if not key or not secret:
        return None
    if _token_cache and _token_cache[1] > time.time() + TOKEN_BUFFER_SECONDS:
        return _token_cache[0]
    url = f"{_base_url()}/v1/security/oauth2/token"
    resp = requests.post(
        url,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials", "client_id": key, "client_secret": secret},
        timeout=10,
    )
    if resp.status_code != 200:
        return None
    data = resp.json()
    token = data.get("access_token")
    expires_in = data.get("expires_in", 1799)
    if token:
        _token_cache = (token, time.time() + expires_in)
    return token


def _origin_destinations(origin: str, destination: str, date_from: str, date_to: str | None) -> list[dict]:
    """Build originDestinations for one-way or round-trip. Expects IATA airport/city codes (e.g. LON, NRT)."""
    o = (origin or "").strip().upper() or "LON"
    d = (destination or "").strip().upper() or "NYC"
    if len(o) > 3:
        o = o[:3]
    if len(d) > 3:
        d = d[:3]
    out = [
        {
            "id": "1",
            "originLocationCode": o,
            "destinationLocationCode": d,
            "departureDateTimeRange": {"date": date_from, "time": "00:00:00"},
        }
    ]
    if date_to and date_to != date_from:
        out.append(
            {
                "id": "2",
                "originLocationCode": d,
                "destinationLocationCode": o,
                "departureDateTimeRange": {"date": date_to, "time": "00:00:00"},
            }
        )
    return out


@dataclass
class FlightOffer:
    """One flight offer for display."""
    price: str
    currency: str
    origin: str
    destination: str
    departure: str
    arrival: str
    carrier: str
    segments_summary: str
    region: str
    raw_id: str


def _parse_offer(offer: dict, region: str) -> FlightOffer | None:
    try:
        price = offer.get("price", {}) or {}
        total = price.get("total", "0")
        currency = price.get("currency", "USD")
        itin = offer.get("itineraries", [{}])[0]
        segments = itin.get("segments", [])
        if not segments:
            return None
        dep = segments[0].get("departure", {}).get("at", "")[:16]
        arr = segments[-1].get("arrival", {}).get("at", "")[:16]
        carriers = [s.get("carrierCode", "") for s in segments]
        carrier = carriers[0] if carriers else ""
        seg_summary = " -> ".join(
            f"{s.get('departure', {}).get('iataCode', '')}-{s.get('arrival', {}).get('iataCode', '')}"
            for s in segments
        )
        return FlightOffer(
            price=total,
            currency=currency,
            origin=segments[0].get("departure", {}).get("iataCode", ""),
            destination=segments[-1].get("arrival", {}).get("iataCode", ""),
            departure=dep,
            arrival=arr,
            carrier=carrier,
            segments_summary=seg_summary,
            region=region,
            raw_id=offer.get("id", ""),
        )
    except (KeyError, IndexError, TypeError):
        return None


def search(
    origin: str,
    destination: str,
    date_from: str,
    date_to: str | None = None,
    region: str = "N/A",
    max_offers: int = 20,
) -> list[FlightOffer]:
    """Search flight offers. Returns list of FlightOffer; empty if auth or API error."""
    token = _get_token()
    if not token:
        return []
    url = f"{_base_url()}/v2/shopping/flight-offers"
    body = {
        "currencyCode": "USD",
        "originDestinations": _origin_destinations(origin, destination, date_from, date_to),
        "travelers": [{"id": "1", "travelerType": "ADULT"}],
        "sources": ["GDS"],
        "searchCriteria": {"maxFlightOffers": max_offers},
    }
    resp = requests.post(
        url,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=body,
        timeout=30,
    )
    if resp.status_code != 200:
        return []
    data = resp.json()
    offers = data.get("data") or []
    out: list[FlightOffer] = []
    for o in offers:
        fo = _parse_offer(o, region)
        if fo:
            out.append(fo)
    return out
