# GHA auth/403/429 fixes (2026-12-08)

## Broken
- CoinGecko 429s in alpha-engine-fast/-live: `COINGECKO_API_KEY` secret existed but was never passed to those workflows.
- Bybit returns Cloudflare 403 to hosted runners: `fc_crypto_pro._fetch_current_prices` relied on it first (frozen prices); `fetch_and_populate_db.get_exchange` tried bybit first.
- PullPush 403 in `reddit_scraper._fetch_pushshift`: no User-Agent, and every subreddit retried both URLs after 403, flooding logs.

## Changed
- `alpha-engine-live.yml` (job env) and `alpha-engine-fast.yml` (run step env): added `COINGECKO_API_KEY: ${{ secrets.COINGECKO_API_KEY }}`. (Reading the key in Python code is not done here.)
- `cross_aggregation/fc_crypto_pro.py`: prices come from `data-api.binance.vision` first; Bybit only for still-missing symbols; CoinGecko fallback unchanged.
- `ml_crypto_predictor/fetch_and_populate_db.py`: exchange order is now kucoin, kraken, bybit.
- `predictions/scrapers/reddit_scraper.py`: browser-like descriptive User-Agent; first 403 disables Pushshift for the rest of the process.

## Verified
- `python -m py_compile` on the 3 edited .py files; `yaml.safe_load` on the 2 edited workflows.
