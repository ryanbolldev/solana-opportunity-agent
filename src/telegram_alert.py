"""Telegram alerting — send structured messages for high-scoring tokens."""

from __future__ import annotations

import logging

import aiohttp

from src.clients.rate_limit import fetch_json
from src.models import SignalSource, TokenCandidate

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"


def _format_number(n: float) -> str:
    """Format a USD number for display."""
    if n >= 1_000_000:
        return f"${n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"${n / 1_000:.0f}K"
    return f"${n:.0f}"


def _format_pct(p: float) -> str:
    sign = "+" if p >= 0 else ""
    return f"{sign}{p:.0f}%"


def _build_source_line(token: TokenCandidate) -> str:
    parts = []
    for src in token.sources:
        if src == SignalSource.WALLET:
            wallet_info = token.source_details.get("wallet", "")
            if wallet_info:
                parts.append(f"Wallet watchlist (wallet: {wallet_info})")
            else:
                parts.append("Wallet watchlist")
        else:
            parts.append(src.value)
    return " + ".join(parts)


def format_alert(token: TokenCandidate) -> str:
    """Build a Telegram alert message for a token."""
    locked_str = "locked \u2705" if token.liquidity_locked else "not verified \u26a0\ufe0f"
    flags_str = ", ".join(token.flags) if token.flags else "None"
    source_line = _build_source_line(token)

    msg = (
        f"\U0001f7e2 {token.name} (${token.symbol})\n"
        f"Score: {token.score:.0f}/100\n"
        f"Market Cap: {_format_number(token.market_cap_usd)}\n"
        f"Liquidity: {_format_number(token.liquidity_usd)} ({locked_str})\n"
        f"5m / 1h / 6h: {_format_pct(token.price_change_5m)} / "
        f"{_format_pct(token.price_change_1h)} / {_format_pct(token.price_change_6h)}\n"
        f"Volume (24h): {_format_number(token.volume_24h)}\n"
        f"Signal source: {source_line}\n"
        f"\u26a0\ufe0f Flags: {flags_str}\n"
        f"Contract: {token.explorer_url}\n"
    )
    if token.dex_url:
        msg += f"Dexscreener: {token.dex_url}\n"

    return msg


async def send_telegram_alert(
    session: aiohttp.ClientSession,
    bot_token: str,
    chat_id: str,
    token: TokenCandidate,
) -> bool:
    """Send a single alert to Telegram. Returns True on success."""
    text = format_alert(token)
    url = f"{TELEGRAM_API}/bot{bot_token}/sendMessage"
    data = await fetch_json(
        session,
        url,
        method="POST",
        json_body={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
    )
    if data and data.get("ok"):
        logger.info("Telegram alert sent for %s ($%s)", token.name, token.symbol)
        return True

    logger.error("Failed to send Telegram alert for %s: %s", token.symbol, data)
    return False
