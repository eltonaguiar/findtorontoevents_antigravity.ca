/**
 * Stock API Keys Configuration (ported copy)
 *
 * Ported from eltonaguiar/STOCKSUNIFY2 (scripts/lib/stock-api-keys.ts).
 * Changes vs upstream: the upstream file committed live provider keys; this copy
 * strips them and reads every key from the environment instead, so the only way
 * secrets enter CI is via GitHub Actions secrets (see tools/stocksunify2_port/README.md).
 */

export const STOCK_API_KEYS = {
  // Polygon.io - Real-time and historical market data
  POLYGON: process.env.POLYGON_API_KEY || '',

  // Finnhub - Real-time stock data, news, and fundamentals
  FINNHUB: process.env.FINNHUB_API_KEY || '',
  FINNHUB_NEW: process.env.FINNHUB_NEW_API_KEY || '',

  // Alpha Vantage - Stock market data (multiple keys for failover)
  ALPHA_VANTAGE: process.env.ALPHA_VANTAGE_API_KEY || '',
  ALPHA_VANTAGE_FAILOVER: process.env.ALPHA_VANTAGE_FAILOVER_API_KEY || '',
  ALPHA_VANTAGE_ALT: process.env.ALPHA_VANTAGE_ALT_API_KEY || '',
  ALPHA_VANTAGE_NEW: process.env.ALPHA_VANTAGE_NEW_API_KEY || '',

  // Tiingo - Financial data API
  TIINGO: process.env.TIINGO_API_KEY || '',

  // Marketstack - Market data API
  MARKETSTACK: process.env.MARKETSTACK_API_KEY || '',

  // RapidAPI - Gateway to multiple APIs (can be used for scraping APIs too)
  RAPIDAPI: process.env.RAPIDAPI_API_KEY || '',

  // Google Custom Search (can be used for web scraping/search)
  GOOGLE_CUSTOM_SEARCH: process.env.GOOGLE_CUSTOM_SEARCH_API_KEY || '',
  GOOGLE_CSE_ID: process.env.GOOGLE_CSE_ID || '',

  // Alpaca Markets - Trading API (paper trading)
  ALPACA_API_KEY: process.env.ALPACA_API_KEY || '',
  ALPACA_SECRET_KEY: process.env.ALPACA_SECRET_KEY || '',
  ALPACA_PAPER: true,

  // Nasdaq Data Link
  NASDAQ_DATALINK: process.env.NASDAQ_DATALINK_API_KEY || '',

  // Twelve Data - Real-time and historical stock data
  TWELVE_DATA: process.env.TWELVE_DATA_API_KEY || '',
};

/**
 * API Rate Limits (calls per minute/day)
 * Used to prevent hitting rate limits
 */
export const API_RATE_LIMITS = {
  POLYGON: { callsPerMinute: 5, callsPerDay: 200 },
  FINNHUB: { callsPerMinute: 60, callsPerDay: 500 },
  ALPHA_VANTAGE: { callsPerMinute: 5, callsPerDay: 500 },
  TIINGO: { callsPerMinute: 5, callsPerDay: 500 },
  MARKETSTACK: { callsPerMinute: 5, callsPerDay: 1000 },
  TWELVE_DATA: { callsPerMinute: 8, callsPerDay: 800 }, // Free tier: 800 calls/day
  YAHOO_FINANCE: { callsPerMinute: 2, callsPerDay: 500 }, // Free, no key needed
};

/**
 * API Priority Order
 * Try these in order when fetching stock data
 */
export const API_PRIORITY = [
  'YAHOO_FINANCE',  // Free, no key needed
  'POLYGON',        // Good rate limits
  'TWELVE_DATA',    // Good free tier (800 calls/day)
  'FINNHUB',        // High rate limits
  'TIINGO',         // Backup
  'MARKETSTACK',    // Backup
  'ALPHA_VANTAGE',  // Last resort
];
