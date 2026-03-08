"""Helius RPC client for on-chain Solana reads."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .rate_limit import fetch_json

logger = logging.getLogger(__name__)

SOL_MINT = "So11111111111111111111111111111111111111112"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"


class HeliusClient:
    def __init__(self, api_key: str, session: aiohttp.ClientSession):
        self._api_key = api_key
        self._session = session
        self._rpc_url = f"https://mainnet.helius-rpc.com/?api-key={api_key}"

    async def _rpc(self, method: str, params: list[Any] | None = None) -> Any:
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or [],
        }
        data = await fetch_json(
            self._session, self._rpc_url, method="POST", json_body=body,
        )
        if data and "result" in data:
            return data["result"]
        if data and "error" in data:
            logger.error("Helius RPC error: %s", data["error"])
        return None

    async def get_account_info(self, pubkey: str) -> dict | None:
        result = await self._rpc("getAccountInfo", [pubkey, {"encoding": "jsonParsed"}])
        if result and result.get("value"):
            return result["value"]
        return None

    async def get_token_supply(self, mint: str) -> dict | None:
        result = await self._rpc("getTokenSupply", [mint])
        return result.get("value") if result else None

    async def get_signatures_for_address(
        self, address: str, *, limit: int = 20
    ) -> list[dict]:
        result = await self._rpc(
            "getSignaturesForAddress", [address, {"limit": limit}]
        )
        return result or []

    async def get_transaction(self, signature: str) -> dict | None:
        return await self._rpc(
            "getTransaction",
            [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
        )

    async def check_mint_authority(self, mint: str) -> bool:
        """Return True if mint authority is disabled (set to None)."""
        info = await self.get_account_info(mint)
        if not info:
            return False
        try:
            parsed = info["data"]["parsed"]["info"]
            return parsed.get("mintAuthority") is None
        except (KeyError, TypeError):
            return False

    async def check_freeze_authority(self, mint: str) -> bool:
        """Return True if freeze authority is disabled (set to None)."""
        info = await self.get_account_info(mint)
        if not info:
            return False
        try:
            parsed = info["data"]["parsed"]["info"]
            return parsed.get("freezeAuthority") is None
        except (KeyError, TypeError):
            return False

    async def check_token_authorities(self, mint: str) -> dict[str, bool]:
        """Check both mint and freeze authority in one call."""
        info = await self.get_account_info(mint)
        result = {"mint_authority_disabled": False, "freeze_authority_disabled": False}
        if not info:
            return result
        try:
            parsed = info["data"]["parsed"]["info"]
            result["mint_authority_disabled"] = parsed.get("mintAuthority") is None
            result["freeze_authority_disabled"] = parsed.get("freezeAuthority") is None
        except (KeyError, TypeError):
            pass
        return result
