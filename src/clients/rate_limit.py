"""Shared HTTP helper with exponential backoff and rate-limit handling."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

MAX_RETRIES = 4
BACKOFF_BASE = 2  # seconds


async def fetch_json(
    session: aiohttp.ClientSession,
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict | None = None,
) -> Any:
    """Fetch JSON with exponential backoff on 429 / 5xx errors."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            kwargs: dict[str, Any] = {}
            if headers:
                kwargs["headers"] = headers
            if params:
                kwargs["params"] = params
            if json_body:
                kwargs["json"] = json_body

            async with session.request(method, url, **kwargs) as resp:
                if resp.status == 429 or resp.status >= 500:
                    if attempt < MAX_RETRIES:
                        wait = BACKOFF_BASE ** (attempt + 1)
                        logger.warning(
                            "HTTP %s from %s — retrying in %ss (attempt %d/%d)",
                            resp.status, url, wait, attempt + 1, MAX_RETRIES,
                        )
                        await asyncio.sleep(wait)
                        continue
                    resp.raise_for_status()

                if resp.status == 200:
                    return await resp.json()

                # Non-retryable error
                text = await resp.text()
                logger.error("HTTP %s from %s: %s", resp.status, url, text[:300])
                return None

        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            if attempt < MAX_RETRIES:
                wait = BACKOFF_BASE ** (attempt + 1)
                logger.warning(
                    "%s fetching %s — retrying in %ss (attempt %d/%d)",
                    type(exc).__name__, url, wait, attempt + 1, MAX_RETRIES,
                )
                await asyncio.sleep(wait)
            else:
                logger.error("Failed to fetch %s after %d retries: %s", url, MAX_RETRIES, exc)
                return None

    return None
