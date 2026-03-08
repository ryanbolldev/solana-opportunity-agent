"""Data models for the Solana market opportunity agent."""

from __future__ import annotations

import dataclasses
from enum import Enum
from typing import Optional


class SignalSource(Enum):
    PUMPFUN = "Pump.fun new launch"
    DEXSCREENER = "Dexscreener trending"
    WALLET = "Wallet watchlist"


@dataclasses.dataclass
class TokenCandidate:
    """A token discovered from one or more signal sources."""

    mint_address: str
    name: str = ""
    symbol: str = ""
    sources: list[SignalSource] = dataclasses.field(default_factory=list)
    # Extra metadata per source (e.g. which wallet bought it)
    source_details: dict[str, str] = dataclasses.field(default_factory=dict)

    # --- filled during enrichment ---
    market_cap_usd: float = 0.0
    liquidity_usd: float = 0.0
    liquidity_locked: bool = False
    mint_authority_disabled: bool = False
    freeze_authority_disabled: bool = False
    volume_24h: float = 0.0
    price_change_5m: float = 0.0
    price_change_1h: float = 0.0
    price_change_6h: float = 0.0
    price_impact_500: Optional[float] = None  # % impact for $500 swap
    holder_count: int = 0
    pair_address: str = ""
    dex_url: str = ""

    # --- scoring ---
    score: float = 0.0
    score_breakdown: dict[str, float] = dataclasses.field(default_factory=dict)
    flags: list[str] = dataclasses.field(default_factory=list)

    # Wallet signal enrichment
    wallet_addresses: list[str] = dataclasses.field(default_factory=list)
    wallet_pnl_scores: dict[str, float] = dataclasses.field(default_factory=dict)

    @property
    def explorer_url(self) -> str:
        return f"https://solscan.io/token/{self.mint_address}"

    def merge(self, other: TokenCandidate) -> None:
        """Merge another candidate for the same token (deduplication)."""
        for src in other.sources:
            if src not in self.sources:
                self.sources.append(src)
        self.source_details.update(other.source_details)
        for w in other.wallet_addresses:
            if w not in self.wallet_addresses:
                self.wallet_addresses.append(w)
        self.wallet_pnl_scores.update(other.wallet_pnl_scores)
