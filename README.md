# Solana Market Opportunity Agent

Monitors Solana for trading opportunities across three signal sources, scores/ranks them, and delivers alerts via Telegram. Analysis and alerting only — no trade execution.

## Signal Sources

1. **Pump.fun new launches** — Tokens recently graduated or gaining traction on Pump.fun
2. **Dexscreener trending** — Currently trending Solana tokens
3. **Wallet watchlist** — Tokens recently bought by user-defined wallet addresses

## Setup

### 1. Install dependencies

```bash
cd solana-opportunity-agent
pip install -r requirements.txt
```

### 2. Get API keys

**Helius RPC** (required)
- Sign up at https://helius.dev
- Free tier includes 100K credits/day
- Copy your API key from the dashboard

**Birdeye** (required)
- Sign up at https://birdeye.so
- Get your API key from the developer portal at https://docs.birdeye.so
- Free tier available for basic usage

**Dexscreener** — No key needed (free public API)

**Jupiter** — No key needed (free public API)

### 3. Create a Telegram bot

1. Open Telegram and message [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and follow the prompts
3. Copy the bot token
4. To get your chat ID: message your bot, then visit `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` and find your `chat.id`

### 4. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and add your API keys:

```
HELIUS_API_KEY=your_actual_helius_key
BIRDEYE_API_KEY=your_actual_birdeye_key
```

### 5. Configure the agent

Edit `config.yaml`:

```yaml
wallet_watchlist:
  - "ACTUAL_SOLANA_WALLET_ADDRESS_1"
  - "ACTUAL_SOLANA_WALLET_ADDRESS_2"

min_score_threshold: 60
min_liquidity_usd: 25000
max_price_impact_pct: 3.0

telegram:
  bot_token: "123456:ABC-DEF..."
  chat_id: "987654321"
```

**Finding good wallets to track:** Use tools like [GMGN.ai](https://gmgn.ai) to find wallets with strong historical win rates.

## Usage

```bash
python main.py
```

The agent runs on-demand (single execution). It will:

1. Query all three signal sources concurrently
2. Deduplicate tokens appearing in multiple sources
3. Enrich each token with metadata from Birdeye, Dexscreener, and on-chain data
4. Apply hard risk filters (contract safety + liquidity checks)
5. Score remaining tokens (0-100) across momentum, volume quality, wallet signal, and liquidity depth
6. Send Telegram alerts for tokens scoring above the threshold

## Scoring Weights

| Dimension | Weight | What it measures |
|-----------|--------|-----------------|
| Momentum | 35% | Price change velocity across 5m, 1h, 6h — rewards consistency |
| Volume quality | 25% | Volume/market cap ratio — flags wash trading |
| Wallet signal | 25% | Whether tracked wallets bought it, weighted by wallet profitability |
| Liquidity depth | 15% | LP size relative to market cap |

## Risk Filters (hard — fail = discard)

1. **Contract safety**: Mint authority disabled, freeze authority disabled
2. **Liquidity threshold**: Min $25K USD liquidity, <3% price impact on $500 swap via Jupiter

## Project Structure

```
solana-opportunity-agent/
├── main.py                          # Entry point
├── config.yaml                      # User configuration
├── .env                             # API keys (not committed)
├── .env.example                     # Template
├── requirements.txt
└── src/
    ├── config.py                    # Config loader
    ├── models.py                    # Data models
    ├── telegram_alert.py            # Telegram message formatting & sending
    ├── clients/
    │   ├── rate_limit.py            # Shared HTTP helper with retry/backoff
    │   ├── helius.py                # Helius RPC client
    │   ├── birdeye.py               # Birdeye API client
    │   ├── dexscreener.py           # Dexscreener API client
    │   └── jupiter.py               # Jupiter quote API client
    ├── signals/
    │   ├── pumpfun.py               # Pump.fun signal source
    │   ├── dexscreener_trending.py  # Dexscreener trending signal
    │   └── wallet_watchlist.py      # Wallet watchlist signal
    └── analysis/
        ├── risk_filter.py           # Hard risk filters + data enrichment
        └── scoring.py               # 0-100 composite scoring engine
```
