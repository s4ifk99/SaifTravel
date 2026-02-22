# SaifTravel x Clawdbot

Clawdbot is a **local CLI virtual assistant** that finds low-cost flights. It uses **Ollama** for conversation, the **Amadeus** API for flight search, and can cycle through **Surfshark VPN** regions to compare prices across countries.

## Requirements

- **Python 3.10+**
- **Ollama** installed and running ([ollama.com](https://ollama.com))
- **Amadeus for Developers** account (free tier) for flight search
- **Surfshark VPN** (optional): for multi-region price comparison, use either WireGuard or OpenVPN configs in a directory

## Quick start

**Run with one command:** from the project directory, run:

```bash
./run.sh
```

(or `bash run.sh` if the script is not executable). The first time you run it, you’ll be asked for your **Amadeus API key** and **secret** (get them from [developers.amadeus.com](https://developers.amadeus.com)), whether to use the test API, and which Ollama model to use. Those settings are saved; next time the same command starts Clawdbot directly.

- Make sure **Ollama** is installed and running, and pull a model (e.g. `ollama pull llama3.2`) before asking for flights.
- In the terminal you can type e.g. “Find cheap flights from London to Tokyo in March” or “Hi” for chat. Type `quit` or `exit` to leave.

**Optional – manual setup:** if you prefer to create the venv and `.env` yourself:

1. `cd Clawdbot` then `python3 -m venv .venv` and `.venv/bin/pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and set `AMADEUS_API_KEY` and `AMADEUS_API_SECRET`.
3. Run `.venv/bin/python main.py`.

You can also create a desktop shortcut that runs `run.sh` in a terminal for one-click launch.

## Configuration

Edit **`config.yaml`** in the project root:

- **ollama.model** – Model name (e.g. `llama3.2`).
- **ollama.base_url** – Ollama API URL (default `http://localhost:11434`).
- **vpn.regions** – List of region codes to cycle through (e.g. `["US", "UK", "DE"]`). Used when searching so each region is tried and results are aggregated.
- **vpn.config_dir** – (Optional) Path to a directory containing Surfshark WireGuard or OpenVPN configs, one file per region (e.g. `US.conf`, `UK.conf`). If set and `wg-quick` or `openvpn` is available, Clawdbot will switch VPN before each region’s search. If not set, no VPN switching is done (all searches use your current network).
- **amadeus.use_test_api** – `true` for Amadeus test environment (cached data), `false` for production (real-time; may incur usage after free quota).

## VPN setup (optional)

To compare prices by region:

1. **WireGuard (recommended)**  
   Download Surfshark WireGuard configs for the countries you care about from the Surfshark dashboard. Place them in a directory (e.g. `~/surfshark-wg/`) with names like `US.conf`, `UK.conf`. Set `vpn.config_dir` in `config.yaml` to that path. Clawdbot will run `sudo wg-quick up <region>.conf` before each search and disconnect after.

2. **OpenVPN**  
   Same idea: put Surfshark OpenVPN configs in a directory and set `vpn.config_dir`. Clawdbot will run `sudo openvpn --config <region>.conf`. You need `openvpn` installed.

3. **No VPN switching**  
   Leave `vpn.config_dir` unset or leave the directory empty. Clawdbot will still run flight search using your current connection (single region).

## Limitations

- **Amadeus test API**: Uses cached data; for real, up-to-date prices switch to production in the Amadeus dashboard and set `amadeus.use_test_api: false`.
- **Rate limits**: Amadeus enforces rate limits; avoid huge region lists (e.g. 3–5 regions is enough).
- **IATA codes**: For best results, use city/airport codes (e.g. LON, NRT). The assistant will try to extract them from natural language; ambiguous names may need to be corrected.
- **VPN speed**: Each region change adds delay (connect + search). Smaller region lists mean faster runs.

## Tests

From the project root (with the venv activated or using `.venv/bin/python`):

```bash
.venv/bin/python -m pytest tests/ -v
```

## Project layout

```
Clawdbot/
├── README.md
├── requirements.txt
├── run.sh               # One-click launcher (venv + run)
├── .env.example
├── config.yaml
├── main.py              # CLI loop (+ first-run setup)
└── src/
    ├── config_loader.py # Load config.yaml
    ├── core.py          # Intent, orchestration, aggregation
    ├── ollama_client.py # Chat and flight-param extraction
    ├── flight_search.py # Amadeus Flight Offers Search
    └── vpn_switcher.py  # VPN region switching (WireGuard/OpenVPN/NoOp)
```

## Security and privacy

- **Secrets**: Keep Amadeus keys only in `.env`; do not commit `.env`.
- **Local-first**: Ollama runs locally; only Amadeus (and an optional connectivity check) use the network. When VPN is used, flight searches go through the selected region.
