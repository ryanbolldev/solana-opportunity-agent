"""Wallet watchlist signal source.

Monitors a list of wallet addresses and flags tokens they have recently bought.
"""

from __future__ import annotations

import logging
import time

from src.clients.birdeye import BirdeyeClient
from src.clients.helius import HeliusClient
from src.models import SignalSource, TokenCandidate

logger = logging.getLogger(__name__)

# Only look at transactions from the last 6 hours
LOOKBACK_SECONDS = 6 * 3600


async def _get_recent_buys_birdeye(
    birdeye: BirdeyeClient, wallet: str
) -> list[dict]:
    """Get recent token swap/buy transactions for a wallet via Birdeye."""
    txs = await birdeye.get_wallet_token_history(wallet, limit=50)
    recent = []
    cutoff = time.time() - LOOKBACK_SECONDS
    for tx in txs:
        ts = tx.get("blockUnixTime", 0) or tx.get("blockTime", 0)
        if ts > cutoff:
            recent.append(tx)
    return recent


async def _get_recent_buys_helius(
    helius: HeliusClient, wallet: str
) -> list[str]:
    """Fallback: get recent signatures and inspect for token buys."""
    sigs = await helius.get_signatures_for_address(wallet, limit=30)
    token_mints: list[str] = []
    cutoff = time.time() - LOOKBACK_SECONDS

    for sig_info in sigs:
        block_time = sig_info.get("blockTime", 0)
        if block_time and block_time < cutoff:
            break
        if sig_info.get("err"):
            continue

        tx = await helius.get_transaction(sig_info["signature"])
        if not tx or not tx.get("meta"):
            continue

        # Look for token balance changes indicating a buy
        post_balances = tx["meta"].get("postTokenBalances", [])
        pre_balances = tx["meta"].get("preTokenBalances", [])

        post_by_mint: dict[str, float] = {}
        pre_by_mint: dict[str, float] = {}

        for b in post_balances:
            if b.get("owner") == wallet:
                mint = b.get("mint", "")
                amt = float(b.get("uiTokenAmount", {}).get("uiAmount", 0) or 0)
                post_by_mint[mint] = amt

        for b in pre_balances:
            if b.get("owner") == wallet:
                mint = b.get("mint", "")
                amt = float(b.get("uiTokenAmount", {}).get("uiAmount", 0) or 0)
                pre_by_mint[mint] = amt

        for mint, post_amt in post_by_mint.items():
            pre_amt = pre_by_mint.get(mint, 0)
            if post_amt > pre_amt and mint not in token_mints:
                token_mints.append(mint)

    return token_mints


def _estimate_wallet_pnl_score(portfolio: dict | None) -> float:
    """Rough PnL score 0-1 based on wallet portfolio data.

    Higher score = wallet has historically been more profitable.
    """
    if not portfolio:
        return 0.5  # neutral when unknown

    items = portfolio.get("items", [])
    if not items:
        return 0.5

    total_value = sum(float(i.get("valueUsd", 0) or 0) for i in items)
    # Simple heuristic: wallets with larger portfolios and many tokens
    # tend to be more sophisticated traders
    if total_value > 100_000:
        return 0.9
    if total_value > 10_000:
        return 0.7
    return 0.5


async def fetch_wallet_candidates(
    birdeye: BirdeyeClient,
    helius: HeliusClient,
    wallet_addresses: list[str],
) -> list[TokenCandidate]:
    """Scan watchlist wallets for recent token purchases."""
    candidates: dict[str, TokenCandidate] = {}

    for wallet in wallet_addresses:
        short_wallet = f"{wallet[:4]}...{wallet[-3:]}"
        logger.info("Scanning wallet %s", short_wallet)

        # Get wallet PnL score
        portfolio = await birdeye.get_wallet_portfolio(wallet)
        pnl_score = _estimate_wallet_pnl_score(portfolio)

        # Try Birdeye first
        recent_txs = await _get_recent_buys_birdeye(birdeye, wallet)

        mints_found: set[str] = set()
        for tx in recent_txs:
            # Extract token mints from swap transactions
            token_in = tx.get("from", {})
            token_out = tx.get("to", {})
            # The "bought" token is the output
            out_mint = token_out.get("tokenAddress") or token_out.get("address", "")
            if out_mint:
                mints_found.add(out_mint)

        # Fallback to Helius if Birdeye returned nothing
        if not mints_found:
            helius_mints = await _get_recent_buys_helius(helius, wallet)
            mints_found.update(helius_mints)

        for mint in mints_found:
            if mint in candidates:
                if wallet not in candidates[mint].wallet_addresses:
                    candidates[mint].wallet_addresses.append(wallet)
                    candidates[mint].wallet_pnl_scores[wallet] = pnl_score
                continue

            tc = TokenCandidate(
                mint_address=mint,
                sources=[SignalSource.WALLET],
                source_details={"wallet": short_wallet},
                wallet_addresses=[wallet],
                wallet_pnl_scores={wallet: pnl_score},
            )
            candidates[mint] = tc

        logger.info(
            "Wallet %s: found %d recent buys (PnL score: %.2f)",
            short_wallet, len(mints_found), pnl_score,
        )

    logger.info("Wallet watchlist signal: found %d unique candidates", len(candidates))
    return list(candidates.values())
