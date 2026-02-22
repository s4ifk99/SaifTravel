"""Basic tests for config loader and flight offer parsing (no Ollama/Amadeus required)."""
import os
import sys

# Project root on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_config_loader_returns_dict():
    from src.config_loader import load_config
    cfg = load_config()
    assert isinstance(cfg, dict)
    assert "ollama" in cfg or "vpn" in cfg


def test_get_vpn_regions():
    from src.config_loader import get_vpn_regions
    regions = get_vpn_regions()
    assert isinstance(regions, list)
    assert len(regions) >= 1


def test_flight_offer_parse():
    from src.flight_search import _parse_offer, FlightOffer
    # Minimal Amadeus-like offer
    raw = {
        "id": "1",
        "price": {"total": "450.00", "currency": "USD"},
        "itineraries": [{
            "segments": [
                {"departure": {"at": "2025-03-01T10:00:00", "iataCode": "LHR"},
                 "arrival": {"at": "2025-03-01T18:00:00", "iataCode": "NRT"},
                 "carrierCode": "BA"}
            ]
        }]
    }
    offer = _parse_offer(raw, "UK")
    assert offer is not None
    assert isinstance(offer, FlightOffer)
    assert offer.price == "450.00"
    assert offer.currency == "USD"
    assert offer.region == "UK"
    assert "LHR" in offer.segments_summary and "NRT" in offer.segments_summary
