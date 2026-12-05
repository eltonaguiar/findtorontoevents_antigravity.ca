// 2026-12-05: live provider keys were committed here and served publicly.
// They are stripped until rotated; inject them from env at build time.
/**
 * Stock API Keys Configuration
 * 
 * Extracted from existing projects in C:\Users\zerou\Documents\Coding
 * These keys are used as fallbacks when Yahoo Finance (free) is unavailable
 */

export const STOCK_API_KEYS = {
  // Polygon.io - Real-time and historical market data
  POLYGON: '',
  
  // Finnhub - Real-time stock data, news, and fundamentals (multiple keys)
  FINNHUB: '',
  FINNHUB_NEW: '', // New key found
  
  // Alpha Vantage - Stock market data (multiple keys for failover)
  ALPHA_VANTAGE: '',
  ALPHA_VANTAGE_FAILOVER: '',
  ALPHA_VANTAGE_ALT: '', // From MyPredictor
  ALPHA_VANTAGE_NEW: '', // New key found
  
  // Tiingo - Financial data API
  TIINGO: '',
  
  // Marketstack - Market data API
  MARKETSTACK: '',
  
  // RapidAPI - Gateway to multiple APIs (can be used for scraping APIs too)
  RAPIDAPI: '',
  
  // Google Custom Search (can be used for web scraping/search)
  GOOGLE_CUSTOM_SEARCH: '',
  GOOGLE_CSE_ID: '',
  
  // Alpaca Markets - Trading API (paper trading)
  ALPACA_API_KEY: '',
  ALPACA_SECRET_KEY: '',
  ALPACA_PAPER: true,
  
  // Nasdaq Data Link
  NASDAQ_DATALINK: '',
  
  // Twelve Data - Real-time and historical stock data
  TWELVE_DATA: '',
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
