"""Core orchestration: intent, VPN rotation, flight search, aggregation."""
from typing import Any

from src.config_loader import get_vpn_regions
from src.flight_search import FlightOffer, search as flight_search
from src.ollama_client import chat as ollama_chat, extract_flight_params
from src.vpn_switcher import get_vpn_switcher

# Keywords that suggest flight-search intent
FLIGHT_INTENT_KEYWORDS = ("flight", "flights", "fly", "flying", "cheap", "search", "find", "book", "trip", "destination")


def _is_flight_intent(text: str) -> bool:
    t = text.lower().strip()
    return any(k in t for k in FLIGHT_INTENT_KEYWORDS)


def _normalize_params(params: dict[str, Any] | None) -> dict[str, Any] | None:
    if not params:
        return None
    origin = params.get("origin")
    destination = params.get("destination")
    date_from = params.get("date_from")
    date_to = params.get("date_to")
    if not origin or not destination or not date_from:
        return None
    return {
        "origin": str(origin).strip(),
        "destination": str(destination).strip(),
        "date_from": str(date_from).strip(),
        "date_to": str(date_to).strip() if date_to else None,
    }


def process_message(user_message: str) -> tuple[str, list[FlightOffer] | None]:
    """
    Process one user message. Returns (reply_text, flight_results).
    flight_results is None for non-flight replies; empty or populated list when we ran a search.
    """
    if not _is_flight_intent(user_message):
        reply = ollama_chat(user_message)
        return (reply, None)

    params = _normalize_params(extract_flight_params(user_message))
    if not params:
        reply = ollama_chat(
            "The user asked about flights but I couldn't extract origin, destination, or dates. Ask them to clarify."
        )
        return (reply, None)

    regions = get_vpn_regions()
    vpn = get_vpn_switcher()
    all_offers: list[FlightOffer] = []

    for region in regions:
        if not vpn.switch_to(region):
            continue
        offers = flight_search(
            origin=params["origin"],
            destination=params["destination"],
            date_from=params["date_from"],
            date_to=params.get("date_to"),
            region=region,
        )
        all_offers.extend(offers)

    vpn.disconnect()

    if not all_offers:
        reply = (
            "I couldn't find any flight offers for that route and dates. "
            "Check that AMADEUS_API_KEY and AMADEUS_API_SECRET are set, and that origin/destination are IATA codes (e.g. LON, NRT)."
        )
        return (reply, [])

    # Sort by price (numeric)
    def price_key(o: FlightOffer) -> float:
        try:
            return float(o.price)
        except (ValueError, TypeError):
            return float("inf")

    all_offers.sort(key=price_key)
    reply = f"Found {len(all_offers)} offer(s) across {len(regions)} region(s). Here are the results, cheapest first."
    return (reply, all_offers)


def format_flight_results(offers: list[FlightOffer], max_rows: int = 25):
    """Format flight offers as a Rich table or plain string. Return value is safe for console.print()."""
    if not offers:
        return ""
    try:
        from rich.table import Table
        table = Table(title="Flight offers (cheapest first)")
        table.add_column("Price", style="green")
        table.add_column("Currency")
        table.add_column("Route")
        table.add_column("Departure")
        table.add_column("Carrier")
        table.add_column("Region")
        for o in offers[:max_rows]:
            table.add_row(o.price, o.currency, o.segments_summary, o.departure[:10], o.carrier, o.region)
        return table
    except Exception:
        lines = ["Price  | Route | Departure | Carrier | Region"]
        for o in offers[:max_rows]:
            lines.append(f"{o.price} {o.currency} | {o.segments_summary} | {o.departure[:10]} | {o.carrier} | {o.region}")
        return "\n".join(lines)
