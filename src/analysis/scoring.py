"""Scoring engine — 0-100 composite score across four dimensions."""

from __future__ import annotations

import logging

from src.models import SignalSource, TokenCandidate

logger = logging.getLogger(__name__)

# Weights
W_MOMENTUM = 0.35
W_VOLUME = 0.25
W_WALLET = 0.25
W_LIQUIDITY = 0.15


def _score_momentum(token: TokenCandidate) -> float:
    """Score 0-100 based on price change velocity across timeframes.

    Rewards consistent upward movement; penalizes single-spike-then-flat.
    """
    changes = [token.price_change_5m, token.price_change_1h, token.price_change_6h]

    # Count how many timeframes are positive
    positive_count = sum(1 for c in changes if c > 0)

    # Base score from magnitude of changes (capped)
    raw = 0.0
    for c in changes:
        clamped = max(-100, min(c, 200))
        raw += max(0, clamped) / 200 * 33.3

    # Consistency bonus: all three positive = full bonus
    if positive_count == 3:
        consistency_bonus = 20.0
    elif positive_count == 2:
        consistency_bonus = 10.0
    else:
        consistency_bonus = 0.0

    # Spike penalty: if 5m is very high but 1h/6h are flat or negative,
    # this looks like a single pump
    if token.price_change_5m > 30 and token.price_change_1h < 5:
        spike_penalty = 15.0
        token.flags.append("Possible single spike pattern")
    else:
        spike_penalty = 0.0

    score = min(100, max(0, raw + consistency_bonus - spike_penalty))
    return score


def _score_volume_quality(token: TokenCandidate) -> float:
    """Score 0-100 based on volume/market cap ratio.

    Flags suspiciously high ratios (possible wash trading).
    """
    if token.market_cap_usd <= 0:
        return 0

    vol_mcap_ratio = token.volume_24h / token.market_cap_usd

    # Ideal range: 0.1 to 0.5 vol/mcap ratio
    if vol_mcap_ratio < 0.01:
        score = 10.0  # very low volume
    elif vol_mcap_ratio < 0.05:
        score = 30.0
    elif vol_mcap_ratio < 0.1:
        score = 50.0
    elif vol_mcap_ratio < 0.3:
        score = 80.0
    elif vol_mcap_ratio < 0.5:
        score = 90.0
    elif vol_mcap_ratio < 1.0:
        score = 70.0  # starting to get suspicious
    else:
        score = 40.0  # likely wash trading
        token.flags.append("High vol/mcap ratio — possible wash trading")

    # Hard cap if >50% vol/mcap in a short time
    if vol_mcap_ratio > 0.5:
        score = min(score, 50.0)
        if "High vol/mcap ratio" not in " ".join(token.flags):
            token.flags.append("High vol/mcap ratio")

    return score


def _score_wallet_signal(token: TokenCandidate) -> float:
    """Score 0-100 based on wallet watchlist signal.

    Big boost if a tracked wallet bought this token.
    Weight by the wallet's historical PnL score.
    """
    if SignalSource.WALLET not in token.sources:
        return 0

    if not token.wallet_addresses:
        return 0

    # Base boost for being on the watchlist
    base = 60.0

    # Bonus weighted by the best wallet's PnL score
    best_pnl = max(token.wallet_pnl_scores.values()) if token.wallet_pnl_scores else 0.5
    pnl_bonus = best_pnl * 40.0  # max 40 extra points

    # Multiple wallets buying = even stronger signal
    multi_wallet_bonus = min(10.0, (len(token.wallet_addresses) - 1) * 5.0)

    score = min(100, base + pnl_bonus + multi_wallet_bonus)

    # Flag if wallet has limited history
    for w, pnl in token.wallet_pnl_scores.items():
        if pnl <= 0.5:
            short_w = f"{w[:4]}...{w[-3:]}"
            token.flags.append(f"New wallet — limited history ({short_w})")

    return score


def _score_liquidity_depth(token: TokenCandidate) -> float:
    """Score 0-100 based on LP size relative to market cap."""
    if token.market_cap_usd <= 0 or token.liquidity_usd <= 0:
        return 0

    liq_ratio = token.liquidity_usd / token.market_cap_usd

    # Higher liquidity ratio = deeper pool = lower risk
    if liq_ratio >= 0.20:
        score = 100.0
    elif liq_ratio >= 0.10:
        score = 80.0
    elif liq_ratio >= 0.05:
        score = 60.0
    elif liq_ratio >= 0.02:
        score = 40.0
    else:
        score = 20.0

    # Bonus for verified LP lock
    if token.liquidity_locked:
        score = min(100, score + 10)

    # Penalty for price impact
    if token.price_impact_500 is not None and token.price_impact_500 > 1.5:
        score = max(0, score - 15)

    return score


def compute_score(token: TokenCandidate) -> float:
    """Compute the composite 0-100 score and store breakdown on the token."""
    momentum = _score_momentum(token)
    volume = _score_volume_quality(token)
    wallet = _score_wallet_signal(token)
    liquidity = _score_liquidity_depth(token)

    composite = (
        momentum * W_MOMENTUM
        + volume * W_VOLUME
        + wallet * W_WALLET
        + liquidity * W_LIQUIDITY
    )

    token.score = round(composite, 1)
    token.score_breakdown = {
        "momentum": round(momentum, 1),
        "volume_quality": round(volume, 1),
        "wallet_signal": round(wallet, 1),
        "liquidity_depth": round(liquidity, 1),
    }

    logger.info(
        "%s ($%s) — score: %.1f [M:%.0f V:%.0f W:%.0f L:%.0f]",
        token.name, token.symbol, token.score,
        momentum, volume, wallet, liquidity,
    )

    return token.score
