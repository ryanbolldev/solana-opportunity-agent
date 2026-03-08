"""Birdeye API client for token metadata, holder data, prices, and wallet history."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .rate_limit import fetch_json

logger = logging.getLogger(__name__)

BASE_URL = "https://public-api.birdeye.so"


class BirdeyeClient:
    def __init__(self, api_key: str, session: aiohttp.ClientSession):
        self._api_key = api_key
        self._session = session
        self._headers = {
            "X-API-KEY": api_key,
            "x-chain": "solana",
        }

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{BASE_URL}{path}"
        return await fetch_json(
            self._session, url, headers=self._headers, params=params,
        )

    async def get_token_overview(self, mint: str) -> dict | None:
        data = await self._get("/defi/token_overview", {"address": mint})
        if data and data.get("success"):
            return data.get("data")
        return None

    async def get_token_security(self, mint: str) -> dict | None:
        data = await self._get("/defi/token_security", {"address": mint})
        if data and data.get("success"):
            return data.get("data")
        return None

    async def get_price_change(self, mint: str) -> dict | None:
        """Get price change data for multiple timeframes."""
        data = await self._get("/defi/price_change", {"address": mint})
        if data and data.get("success"):
            return data.get("data")
        return None

    async def get_wallet_token_history(
        self, wallet: str, *, limit: int = 50
    ) -> list[dict]:
        """Get recent token transactions for a wallet."""
        data = await self._get(
            "/v1/wallet/tx_list",
            {"wallet": wallet, "limit": limit},
        )
        if data and data.get("success"):
            return data.get("data", {}).get("items", [])
        # Fallback: try the solana variant
        data = await self._get(
            "/v1/wallet/tx_list",
            {"wallet": wallet, "limit": limit, "tx_type": "swap"},
        )
        if data and data.get("success"):
            return data.get("data", {}).get("items", [])
        return []

    async def get_wallet_portfolio(self, wallet: str) -> dict | None:
        """Get current portfolio (holdings) for a wallet — used for PnL estimation."""
        data = await self._get("/v1/wallet/token_list", {"wallet": wallet})
        if data and data.get("success"):
            return data.get("data")
        return None
