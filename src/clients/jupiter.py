"""Jupiter API client — swap quotes for liquidity depth / price impact checks."""

from __future__ import annotations

import logging

import aiohttp

from .rate_limit import fetch_json

logger = logging.getLogger(__name__)

QUOTE_URL = "https://quote-api.jup.ag/v6/quote"

# USDC on Solana
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
# 1 USDC = 10^6 lamports
USDC_DECIMALS = 6


class JupiterClient:
    def __init__(self, session: aiohttp.ClientSession):
        self._session = session

    async def get_swap_quote(
        self,
        input_mint: str,
        output_mint: str,
        amount_usd: float = 500.0,
    ) -> dict | None:
        """Get a swap quote. Returns dict with priceImpactPct, etc."""
        amount_lamports = int(amount_usd * (10 ** USDC_DECIMALS))
        params = {
            "inputMint": USDC_MINT,
            "outputMint": output_mint,
            "amount": str(amount_lamports),
            "slippageBps": "300",  # 3% max slippage
        }
        data = await fetch_json(self._session, QUOTE_URL, params=params)
        return data

    async def get_price_impact(self, token_mint: str, amount_usd: float = 500.0) -> float | None:
        """Return price impact percentage for swapping $amount_usd USDC -> token."""
        quote = await self.get_swap_quote(USDC_MINT, token_mint, amount_usd)
        if not quote:
            return None
        try:
            return float(quote.get("priceImpactPct", 0)) * 100
        except (ValueError, TypeError):
            return None
