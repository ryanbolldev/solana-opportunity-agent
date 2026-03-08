"""Dexscreener API client — free, no key required."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .rate_limit import fetch_json

logger = logging.getLogger(__name__)

BASE_URL = "https://api.dexscreener.com"


class DexscreenerClient:
    def __init__(self, session: aiohttp.ClientSession):
        self._session = session

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{BASE_URL}{path}"
        return await fetch_json(self._session, url, params=params)

    async def search_tokens(self, query: str) -> list[dict]:
        data = await self._get("/latest/dex/search", {"q": query})
        if data and "pairs" in data:
            return data["pairs"]
        return []

    async def get_token_pairs(self, mint: str) -> list[dict]:
        """Get all pairs for a given token on Solana."""
        data = await self._get(f"/latest/dex/tokens/{mint}")
        if data and "pairs" in data:
            return [p for p in data["pairs"] if p.get("chainId") == "solana"]
        return []

    async def get_trending_solana(self) -> list[dict]:
        """Fetch trending tokens via the token-boosts/top endpoint."""
        data = await self._get("/token-boosts/top/v1")
        if not data:
            return []
        # Filter to Solana only
        if isinstance(data, list):
            return [t for t in data if t.get("chainId") == "solana"]
        return []

    async def get_pair_by_address(self, pair_address: str) -> dict | None:
        data = await self._get(f"/latest/dex/pairs/solana/{pair_address}")
        if data and "pairs" in data and data["pairs"]:
            return data["pairs"][0]
        return None
