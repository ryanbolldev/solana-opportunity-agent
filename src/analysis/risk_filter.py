"""Risk filtering — two hard filters that must pass before scoring."""

from __future__ import annotations

import asyncio
import logging

from src.clients.birdeye import BirdeyeClient
from src.clients.dexscreener import DexscreenerClient
from src.clients.helius import HeliusClient
from src.clients.jupiter import JupiterClient
from src.models import TokenCandidate

logger = logging.getLogger(__name__)


async def enrich_token_data(
    token: TokenCandidate,
    birdeye: BirdeyeClient,
    dexscreener: DexscreenerClient,
    helius: HeliusClient,
) -> None:
    """Fill in missing metadata from APIs (in-place mutation)."""
    # Fetch from multiple sources concurrently
    overview_task = birdeye.get_token_overview(token.mint_address)
    security_task = birdeye.get_token_security(token.mint_address)
    authority_task = helius.check_token_authorities(token.mint_address)

    overview, security, authorities = await asyncio.gather(
        overview_task, security_task, authority_task,
    )

    # Birdeye overview
    if overview:
        token.name = token.name or overview.get("name", "")
        token.symbol = token.symbol or overview.get("symbol", "")
        token.market_cap_usd = token.market_cap_usd or float(overview.get("mc", 0) or 0)
        token.liquidity_usd = token.liquidity_usd or float(overview.get("liquidity", 0) or 0)
        token.volume_24h = token.volume_24h or float(overview.get("v24hUSD", 0) or 0)
        token.holder_count = token.holder_count or int(overview.get("holder", 0) or 0)

        # Price changes
        if not token.price_change_5m:
            token.price_change_5m = float(overview.get("priceChange5mPercent", 0) or 0)
        if not token.price_change_1h:
            token.price_change_1h = float(overview.get("priceChange1hPercent", 0) or 0)
        if not token.price_change_6h:
            token.price_change_6h = float(overview.get("priceChange6hPercent", 0) or 0)

    # Birdeye security
    if security:
        top10_pct = float(security.get("top10HolderPercent", 0) or 0)
        if top10_pct > 0.8:
            token.flags.append("Top 10 holders own >80%")

        lp_locked = security.get("isToken2022", False) is False  # heuristic
        if security.get("lpBurned"):
            token.liquidity_locked = True

    # On-chain authority checks (most reliable)
    token.mint_authority_disabled = authorities.get("mint_authority_disabled", False)
    token.freeze_authority_disabled = authorities.get("freeze_authority_disabled", False)

    # If we still don't have pair data, fetch from Dexscreener
    if not token.pair_address:
        pairs = await dexscreener.get_token_pairs(token.mint_address)
        if pairs:
            best = max(pairs, key=lambda p: float(p.get("liquidity", {}).get("usd", 0) or 0))
            token.pair_address = best.get("pairAddress", "")
            token.dex_url = best.get("url", "")
            if not token.liquidity_usd:
                token.liquidity_usd = float(best.get("liquidity", {}).get("usd", 0) or 0)
            if not token.market_cap_usd:
                token.market_cap_usd = float(best.get("marketCap", 0) or 0)

            price_change = best.get("priceChange", {})
            if not token.price_change_5m:
                token.price_change_5m = float(price_change.get("m5", 0) or 0)
            if not token.price_change_1h:
                token.price_change_1h = float(price_change.get("h1", 0) or 0)
            if not token.price_change_6h:
                token.price_change_6h = float(price_change.get("h6", 0) or 0)

            # Check LP lock info from pair
            info = best.get("info", {})
            if info and info.get("lpLocked"):
                token.liquidity_locked = True


async def apply_risk_filters(
    token: TokenCandidate,
    jupiter: JupiterClient,
    min_liquidity_usd: float,
    max_price_impact_pct: float,
) -> bool:
    """Apply hard risk filters. Returns True if the token passes both filters."""

    # --- Filter 1: Contract safety ---
    if not token.mint_authority_disabled:
        logger.debug("REJECT %s: mint authority still enabled", token.symbol or token.mint_address)
        return False

    if not token.freeze_authority_disabled:
        logger.debug("REJECT %s: freeze authority still enabled", token.symbol or token.mint_address)
        return False

    # Liquidity lock check — soft requirement if we can't verify on-chain
    # We still proceed but add a flag
    if not token.liquidity_locked:
        token.flags.append("LP lock not verified")

    # --- Filter 2: Liquidity threshold ---
    if token.liquidity_usd < min_liquidity_usd:
        logger.debug(
            "REJECT %s: liquidity $%.0f < $%.0f minimum",
            token.symbol or token.mint_address, token.liquidity_usd, min_liquidity_usd,
        )
        return False

    # Jupiter price impact check
    price_impact = await jupiter.get_price_impact(token.mint_address, amount_usd=500.0)
    token.price_impact_500 = price_impact

    if price_impact is not None and price_impact > max_price_impact_pct:
        logger.debug(
            "REJECT %s: price impact %.2f%% > %.2f%% max",
            token.symbol or token.mint_address, price_impact, max_price_impact_pct,
        )
        return False

    if price_impact is None:
        token.flags.append("Could not verify price impact via Jupiter")

    return True
