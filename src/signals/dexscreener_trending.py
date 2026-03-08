"""Dexscreener trending signal source."""

from __future__ import annotations

import logging

from src.clients.dexscreener import DexscreenerClient
from src.models import SignalSource, TokenCandidate

logger = logging.getLogger(__name__)


async def fetch_trending_candidates(
    dexscreener: DexscreenerClient,
) -> list[TokenCandidate]:
    """Return currently trending Solana tokens from Dexscreener."""
    candidates: dict[str, TokenCandidate] = {}

    # Method 1: token boosts / trending endpoint
    trending = await dexscreener.get_trending_solana()
    for item in trending:
        mint = item.get("tokenAddress", "")
        if not mint or mint in candidates:
            continue

        tc = TokenCandidate(
            mint_address=mint,
            name=item.get("name", ""),
            symbol=item.get("symbol", ""),
            sources=[SignalSource.DEXSCREENER],
            dex_url=item.get("url", ""),
        )
        candidates[mint] = tc

    # Method 2: search for high-volume Solana pairs
    for query in ["SOL", "USDC"]:
        pairs = await dexscreener.search_tokens(query)
        for pair in pairs:
            if pair.get("chainId") != "solana":
                continue

            base = pair.get("baseToken", {})
            mint = base.get("address", "")
            if not mint or mint in candidates:
                continue

            volume_24h = float(pair.get("volume", {}).get("h24", 0) or 0)
            if volume_24h < 5_000:
                continue

            tc = TokenCandidate(
                mint_address=mint,
                name=base.get("name", ""),
                symbol=base.get("symbol", ""),
                sources=[SignalSource.DEXSCREENER],
                pair_address=pair.get("pairAddress", ""),
                dex_url=pair.get("url", ""),
                volume_24h=volume_24h,
                liquidity_usd=float(pair.get("liquidity", {}).get("usd", 0) or 0),
                market_cap_usd=float(pair.get("marketCap", 0) or 0),
            )

            price_change = pair.get("priceChange", {})
            tc.price_change_5m = float(price_change.get("m5", 0) or 0)
            tc.price_change_1h = float(price_change.get("h1", 0) or 0)
            tc.price_change_6h = float(price_change.get("h6", 0) or 0)

            candidates[mint] = tc

    logger.info("Dexscreener trending signal: found %d candidates", len(candidates))
    return list(candidates.values())
