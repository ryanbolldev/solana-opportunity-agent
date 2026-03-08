"""Configuration loader — reads config.yaml and .env."""

from __future__ import annotations

import os
import pathlib

import yaml
from dotenv import load_dotenv


def _project_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent


def load_config(config_path: str | None = None) -> dict:
    load_dotenv(_project_root() / ".env")

    path = pathlib.Path(config_path) if config_path else _project_root() / "config.yaml"
    with open(path) as f:
        cfg = yaml.safe_load(f)

    # Inject API keys from environment
    cfg["helius_api_key"] = os.environ.get("HELIUS_API_KEY", "")
    cfg["birdeye_api_key"] = os.environ.get("BIRDEYE_API_KEY", "")

    # Defaults
    cfg.setdefault("min_score_threshold", 60)
    cfg.setdefault("min_liquidity_usd", 25_000)
    cfg.setdefault("max_price_impact_pct", 3.0)
    cfg.setdefault("wallet_watchlist", [])

    return cfg
