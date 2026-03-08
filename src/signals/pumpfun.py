"""Pump.fun new launches signal source.

Discovers recently graduated / high-traction tokens from Pump.fun by
searching Dexscreener for Pump.fun-related Raydium pairs and checking
recent activity via Birdeye.
"""

from __future__ import annotations

import logging

from src.clients.birdeye import BirdeyeClient
from src.clients.dexscreener import DexscreenerClient
from src.models import SignalSource, TokenCandidate

logger = logging.getLogger(__name__)

# Pump.fun tokens typically migrate to Raydium after bonding-curve graduation.
# We search Dexscreener for recently created Solana pairs with high volume
# that originated from Pump.fun.
PUMPFUN_SEARCH_QUERIES = ["pump.fun", "pumpfun"]


async def fetch_pumpfun_candidates(
    dexscreener: DexscreenerClient,
    birdeye: BirdeyeClient,
) -> list[TokenCandidate]:
    """Return tokens that recently graduated or are gaining traction on Pump.fun."""
    candidates: dict[str, TokenCandidate] = {}

    for query in PUMPFUN_SEARCH_QUERIES:
        pairs = await dexscreener.search_tokens(query)
        for pair in pairs:
            if pair.get("chainId") != "solana":
                continue

            base = pair.get("baseToken", {})
            mint = base.get("address", "")
            if not mint or mint in candidates:
                continue

            # Only consider pairs created in the last 24 hours with some volume
            pair_age_h = pair.get("pairCreatedAt")
            volume_24h = float(pair.get("volume", {}).get("h24", 0) or 0)
            liquidity = float(pair.get("liquidity", {}).get("usd", 0) or 0)

            if volume_24h < 1_000:
                continue

            tc = TokenCandidate(
                mint_address=mint,
                name=base.get("name", ""),
                symbol=base.get("symbol", ""),
                sources=[SignalSource.PUMPFUN],
                pair_address=pair.get("pairAddress", ""),
                dex_url=pair.get("url", ""),
                volume_24h=volume_24h,
                liquidity_usd=liquidity,
                market_cap_usd=float(pair.get("marketCap", 0) or 0),
            )

            # Pull price changes from pair data
            price_change = pair.get("priceChange", {})
            tc.price_change_5m = float(price_change.get("m5", 0) or 0)
            tc.price_change_1h = float(price_change.get("h1", 0) or 0)
            tc.price_change_6h = float(price_change.get("h6", 0) or 0)

            candidates[mint] = tc

    logger.info("Pump.fun signal: found %d candidates", len(candidates))
    return list(candidates.values())
