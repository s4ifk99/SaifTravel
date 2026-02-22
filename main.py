#!/usr/bin/env python3
"""Clawdbot CLI: local flight-search assistant."""
import os
import sys
from pathlib import Path

# Load .env before importing app code
from dotenv import load_dotenv
load_dotenv()

# Allow running from repo root
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROJECT_ROOT = Path(__file__).resolve().parent
PLACEHOLDERS = ("your_api_key", "your_api_secret", "")


def _amadeus_configured() -> bool:
    key = (os.environ.get("AMADEUS_API_KEY") or "").strip()
    secret = (os.environ.get("AMADEUS_API_SECRET") or "").strip()
    return bool(key and secret and key not in PLACEHOLDERS and secret not in PLACEHOLDERS)


def _run_first_run_setup() -> None:
    """Prompt for Amadeus key/secret and optional settings; write .env and config if needed."""
    from rich.console import Console
    from rich.prompt import Prompt

    console = Console()
    env_path = PROJECT_ROOT / ".env"
    config_path = PROJECT_ROOT / "config.yaml"

    console.print("\n[bold]First run[/bold]: enter your Amadeus API details (get them from [link]https://developers.amadeus.com[/link]).\n")
    try:
        api_key = Prompt.ask("Amadeus API Key")
        api_secret = Prompt.ask("Amadeus API Secret", password=True)
    except (EOFError, KeyboardInterrupt):
        console.print("\nSetup cancelled.")
        sys.exit(0)

    if not api_key.strip() or not api_secret.strip():
        console.print("[red]Key and secret are required.[/red]")
        sys.exit(1)

    use_test = True
    try:
        use_test_ans = Prompt.ask("Use Amadeus test API? (y/n, default y)", default="y")
        use_test = use_test_ans.strip().lower() != "n"
    except (EOFError, KeyboardInterrupt):
        pass

    try:
        ollama_model = Prompt.ask("Ollama model name (default: llama3.2)", default="llama3.2")
        ollama_model = (ollama_model or "llama3.2").strip()
        # Treat y/n or single-letter as mistaken confirmation; use default
        if len(ollama_model) <= 1 or ollama_model.lower() in ("y", "n"):
            ollama_model = "llama3.2"
    except (EOFError, KeyboardInterrupt):
        ollama_model = "llama3.2"

    try:
        env_content = f"AMADEUS_API_KEY={api_key.strip()}\nAMADEUS_API_SECRET={api_secret.strip()}\n"
        env_path.write_text(env_content, encoding="utf-8")
    except OSError as e:
        console.print(f"[red]Could not write .env: {e}[/red]")
        sys.exit(1)

    # Update config.yaml for use_test_api and ollama model (preserve existing keys)
    try:
        import yaml
        cfg = {}
        if config_path.exists():
            cfg = yaml.safe_load(config_path.read_text()) or {}
        cfg["amadeus"] = {**cfg.get("amadeus", {}), "use_test_api": use_test}
        cfg["ollama"] = {**cfg.get("ollama", {}), "model": ollama_model}
        if cfg["ollama"].get("base_url") is None:
            cfg["ollama"]["base_url"] = "http://localhost:11434"
        config_path.write_text(yaml.dump(cfg, default_flow_style=False, sort_keys=False), encoding="utf-8")
    except OSError:
        pass  # Non-fatal; .env is enough for Amadeus

    load_dotenv(env_path, override=True)
    console.print("[green]Settings saved. Starting Clawdbot…[/green]\n")


def main() -> None:
    """Run the read-eval-print CLI loop."""
    if not _amadeus_configured():
        _run_first_run_setup()

    from rich.console import Console
    from rich.prompt import Prompt

    console = Console()

    # Ensure Ollama is running and model is pulled (start Ollama automatically if needed)
    from src.ollama_client import ensure_ollama_ready, get_ollama_status
    ok, msg = ensure_ollama_ready()
    if not ok:
        console.print(f"[red]{msg}[/red]")
        sys.exit(1)
    if msg:
        console.print(f"[dim]{msg}[/dim]")

    # Confirm the correct Ollama model is installed
    configured_model, is_installed, installed_models = get_ollama_status()
    if is_installed:
        console.print(f"[dim]Ollama: model [bold]{configured_model}[/bold] is installed and ready.[/dim]")
    else:
        console.print(f"[red]Ollama: configured model '{configured_model}' not found. Installed: {', '.join(installed_models) or 'none'}[/red]")
        sys.exit(1)

    console.print("[bold]Clawdbot[/bold] — local flight assistant. Type [dim]quit[/dim] or [dim]exit[/dim] to leave.\n")

    while True:
        try:
            user_input = Prompt.ask("[bold blue]You[/bold blue]")
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye.")
            break
        if not user_input.strip():
            continue
        if user_input.strip().lower() in ("quit", "exit", "q"):
            console.print("Goodbye.")
            break

        try:
            from src.core import process_message, format_flight_results
            reply, flight_results = process_message(user_input.strip())
            if reply:
                console.print(f"[bold green]Clawdbot[/bold green] {reply}")
            if flight_results:
                console.print(format_flight_results(flight_results))
        except ImportError:
            console.print("[bold green]Clawdbot[/bold green] (core not ready) ", end="")
            console.print(user_input)


if __name__ == "__main__":
    main()
