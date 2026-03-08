#!/usr/bin/env python3
"""Solana Market Opportunity Agent — main entry point.

Run: python main.py
"""

from __future__ import annotations

import asyncio
import logging
import sys

import aiohttp

from src.analysis.risk_filter import apply_risk_filters, enrich_token_data
from src.analysis.scoring import compute_score
from src.clients.birdeye import BirdeyeClient
from src.clients.dexscreener import DexscreenerClient
from src.clients.helius import HeliusClient
from src.clients.jupiter import JupiterClient
from src.config import load_config
from src.models import TokenCandidate
from src.signals.dexscreener_trending import fetch_trending_candidates
from src.signals.pumpfun import fetch_pumpfun_candidates
from src.signals.wallet_watchlist import fetch_wallet_candidates
from src.telegram_alert import format_alert, send_telegram_alert

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("agent")


def deduplicate(candidates: list[TokenCandidate]) -> list[TokenCandidate]:
    """Merge candidates that share the same mint address."""
    by_mint: dict[str, TokenCandidate] = {}
    for c in candidates:
        if c.mint_address in by_mint:
            by_mint[c.mint_address].merge(c)
        else:
            by_mint[c.mint_address] = c
    return list(by_mint.values())


async def run() -> None:
    cfg = load_config()

    # Validate required keys
    if not cfg["helius_api_key"]:
        logger.error("HELIUS_API_KEY not set. Add it to your .env file.")
        sys.exit(1)
    if not cfg["birdeye_api_key"]:
        logger.error("BIRDEYE_API_KEY not set. Add it to your .env file.")
        sys.exit(1)

    tg_cfg = cfg.get("telegram", {})
    tg_token = tg_cfg.get("bot_token", "")
    tg_chat = tg_cfg.get("chat_id", "")

    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        # Initialize clients
        helius = HeliusClient(cfg["helius_api_key"], session)
        birdeye = BirdeyeClient(cfg["birdeye_api_key"], session)
        dexscreener = DexscreenerClient(session)
        jupiter = JupiterClient(session)

        # ── Step 1: Fetch signals concurrently ───────────────────────
        logger.info("Fetching signals from all three sources...")

        signal_tasks = [
            fetch_pumpfun_candidates(dexscreener, birdeye),
            fetch_trending_candidates(dexscreener),
        ]

        wallets = cfg.get("wallet_watchlist", [])
        # Filter out example placeholders
        wallets = [w for w in wallets if w and not w.startswith("EXAMPLE")]

        if wallets:
            signal_tasks.append(fetch_wallet_candidates(birdeye, helius, wallets))
        else:
            logger.warning("No wallet watchlist configured — skipping wallet signal.")

        results = await asyncio.gather(*signal_tasks, return_exceptions=True)

        all_candidates: list[TokenCandidate] = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error("Signal source %d failed: %s", i, result)
            else:
                all_candidates.extend(result)

        logger.info("Total raw candidates: %d", len(all_candidates))

        # ── Step 2: Deduplicate ──────────────────────────────────────
        unique = deduplicate(all_candidates)
        logger.info("After deduplication: %d unique tokens", len(unique))

        if not unique:
            logger.info("No candidates found. Exiting.")
            return

        # ── Step 3: Enrich token data ────────────────────────────────
        logger.info("Enriching token data...")
        enrich_tasks = [
            enrich_token_data(token, birdeye, dexscreener, helius) for token in unique
        ]
        await asyncio.gather(*enrich_tasks, return_exceptions=True)

        # ── Step 4: Apply risk filters ───────────────────────────────
        logger.info("Applying risk filters...")
        filter_results = await asyncio.gather(
            *[
                apply_risk_filters(
                    token, jupiter,
                    cfg["min_liquidity_usd"],
                    cfg["max_price_impact_pct"],
                )
                for token in unique
            ],
            return_exceptions=True,
        )

        passed: list[TokenCandidate] = []
        for token, result in zip(unique, filter_results):
            if isinstance(result, Exception):
                logger.error("Risk filter error for %s: %s", token.mint_address, result)
            elif result:
                passed.append(token)

        logger.info("Passed risk filters: %d / %d", len(passed), len(unique))

        if not passed:
            logger.info("No tokens passed risk filters. Exiting.")
            return

        # ── Step 5: Score and rank ───────────────────────────────────
        logger.info("Scoring tokens...")
        for token in passed:
            compute_score(token)

        # Sort by score descending
        passed.sort(key=lambda t: t.score, reverse=True)

        min_score = cfg["min_score_threshold"]
        alertable = [t for t in passed if t.score >= min_score]

        logger.info(
            "Alertable tokens (score >= %d): %d / %d",
            min_score, len(alertable), len(passed),
        )

        # ── Step 6: Send alerts ──────────────────────────────────────
        if not alertable:
            logger.info("No tokens above score threshold. Exiting.")
            return

        # Always print to console
        for token in alertable:
            print("\n" + "=" * 60)
            print(format_alert(token))
            print(f"Score breakdown: {token.score_breakdown}")

        # Send Telegram alerts if configured
        if tg_token and tg_chat and not tg_token.startswith("YOUR_"):
            logger.info("Sending %d Telegram alerts...", len(alertable))
            for token in alertable:
                await send_telegram_alert(session, tg_token, tg_chat, token)
        else:
            logger.warning(
                "Telegram not configured — alerts printed to console only. "
                "Set telegram.bot_token and telegram.chat_id in config.yaml."
            )

    logger.info("Done.")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
