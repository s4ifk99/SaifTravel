"""Ollama client: chat and flight-param extraction."""
import json
import re
import subprocess
import time
from typing import Any

import requests

from src.config_loader import get_ollama_settings

SYSTEM_PROMPT = """You are Clawdbot, a helpful local flight-search assistant. You help users find cheap flights.
- If the user asks to find flights, search for flights, or similar, you will later receive a separate request to extract flight parameters; answer briefly that you'll look that up.
- For general chat, be concise and friendly.
- You cannot book flights; you only help search and compare prices."""

EXTRACT_PROMPT = """Extract flight search parameters from this message. Reply with ONLY a JSON object, no other text.
Use keys: "origin" (IATA city/airport code or city name), "destination" (same), "date_from" (YYYY-MM-DD), "date_to" (YYYY-MM-DD for return, or same as date_from for one-way).
If the user says "March" or "next month", use reasonable dates in that month. If year is missing, use the current or next year.
If you cannot determine origin, destination, or at least date_from, use null for missing fields.
Example output: {"origin": "LON", "destination": "TYO", "date_from": "2025-03-01", "date_to": "2025-03-15"}

User message: """


def _client():
    from ollama import Client
    _, base_url = get_ollama_settings()
    return Client(host=base_url)


def ensure_ollama_ready() -> tuple[bool, str]:
    """
    Start Ollama if not running and pull the configured model if missing.
    Returns (success, message). On success, message may be empty or a short status.
    """
    model, base_url = get_ollama_settings()
    # Strip trailing slash for requests
    api_base = base_url.rstrip("/")

    def _check() -> tuple[bool, list[str]]:
        """Return (server_ok, list of model names)."""
        try:
            r = requests.get(f"{api_base}/api/tags", timeout=5)
            if r.status_code != 200:
                return False, []
            data = r.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            return True, models
        except Exception:
            return False, []

    ok, names = _check()
    if ok:
        # Check if our model is available (name can be "llama3.2" or "llama3.2:latest")
        if any(n == model or n.startswith(model + ":") for n in names):
            return True, ""
        # Model not pulled: pull it (show progress in terminal)
        try:
            subprocess.run(
                ["ollama", "pull", model],
                timeout=600,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False, f"Could not run 'ollama pull {model}'. Is Ollama installed?"
        ok, names = _check()
        if ok and any(n == model or n.startswith(model + ":") for n in names):
            return True, ""
        return False, f"Model '{model}' not available after pull. Try: ollama pull {model}"

    # Server not running: try to start it
    try:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except FileNotFoundError:
        return False, "Ollama is not running and 'ollama' command not found. Install from https://ollama.com"

    for _ in range(12):  # up to ~12 seconds
        time.sleep(1)
        ok, names = _check()
        if ok:
            break
    if not ok:
        return False, "Ollama did not start in time. Start it manually: ollama serve"

    # Ensure model is pulled
    if not any(n == model or n.startswith(model + ":") for n in names):
        try:
            subprocess.run(
                ["ollama", "pull", model],
                timeout=600,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False, f"Ollama is running but model '{model}' not found. Run: ollama pull {model}"

    return True, ""


def get_ollama_status() -> tuple[str, bool, list[str]]:
    """
    Check which Ollama model is configured and whether it is installed.
    Returns (configured_model_name, is_installed, list_of_installed_model_names).
    """
    model, base_url = get_ollama_settings()
    api_base = base_url.rstrip("/")
    try:
        r = requests.get(f"{api_base}/api/tags", timeout=5)
        if r.status_code != 200:
            return model, False, []
        data = r.json()
        names = [m.get("name", "") for m in data.get("models", [])]
        installed = any(n == model or n.startswith(model + ":") for n in names)
        return model, installed, names
    except Exception:
        return model, False, []


def chat(user_message: str, history: list[dict[str, str]] | None = None) -> str:
    """Send user message to Ollama and return assistant reply. Handles connection errors."""
    model, _ = get_ollama_settings()
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    try:
        client = _client()
        response = client.chat(model=model, messages=messages)
        return (response.message and getattr(response.message, "content", None)) or ""
    except Exception as e:
        err = str(e).lower()
        if "connection" in err or "refused" in err or "404" in err:
            return "Ollama isn't running or the model isn't pulled. Start Ollama and run: ollama pull " + model
        return f"Sorry, I had an error: {e}"


def extract_flight_params(user_message: str) -> dict[str, Any] | None:
    """Ask Ollama to extract origin, destination, date_from, date_to. Returns dict or None."""
    model, _ = get_ollama_settings()
    messages = [
        {"role": "system", "content": "You output only valid JSON, no markdown or extra text."},
        {"role": "user", "content": EXTRACT_PROMPT + user_message},
    ]
    try:
        client = _client()
        response = client.chat(model=model, messages=messages)
        text = (response.message and getattr(response.message, "content", None)) or ""
        # Strip markdown code block if present
        text = re.sub(r"^```(?:json)?\s*", "", text.strip())
        text = re.sub(r"\s*```\s*$", "", text)
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        return None
    except (json.JSONDecodeError, Exception):
        return None
