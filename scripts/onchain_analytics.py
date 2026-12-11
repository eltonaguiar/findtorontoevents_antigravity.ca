# onchain_analytics.py - On-chain analytics for crypto
# Requirements: pip install requests mysql-connector-python web3
#
# 2026-12-10: this script wrote rows it never measured. `coins` held a placeholder address ('0x...'), so
# fetch_onchain_metrics could only ever raise, and a bare `except:` returned {'whale_count': 0}. Every run therefore
# stored zeros that look like a measurement, while the DB write itself raised MySQL 1045 and was swallowed by the
# calling step. It now refuses to invent a number: an unconfigured contract, a missing ETHERSCAN_KEY, a non-1
# status or a failed fetch is reported as a ::warning and the coin is skipped, and a store failure is a ::error.

import os

import requests

try:
    import mysql.connector
except Exception:  # pragma: no cover - import guard for hosts without the driver
    mysql = None

# DB config
DB_HOST = os.getenv('DB_HOST', 'mysql.50webs.com')
DB_USER = os.getenv('DB_USER', 'ejaguiar1_stocks')
DB_PASS = os.getenv('DB_PASS', 'stocks')
DB_NAME = os.getenv('DB_NAME', 'ejaguiar1_stocks')

# ETH node (use free Infura/Alchemy key from env). Only built when a URL is actually configured.
INFURA_URL = os.getenv('INFURA_URL')
w3 = None
if INFURA_URL:
    try:
        from web3 import Web3
        w3 = Web3(Web3.HTTPProvider(INFURA_URL))
    except Exception as exc:
        print(f"::warning title=onchain::web3 unavailable ({type(exc).__name__}: {exc}) - continuing without a node")


def warn(msg):
    print(f"::warning title=onchain::{msg}")


def error(msg):
    print(f"::error title=onchain::{msg}")


def connect_db():
    if mysql is None:
        raise RuntimeError("mysql-connector-python is not installed")
    return mysql.connector.connect(host=DB_HOST, user=DB_USER, password=DB_PASS, database=DB_NAME)


def is_real_address(addr):
    """An Ethereum address is 0x + 40 hex chars. '0x...' is a placeholder, not one."""
    if not isinstance(addr, str) or not addr.startswith('0x') or len(addr) != 42:
        return False
    try:
        int(addr[2:], 16)
    except ValueError:
        return False
    return True


def fetch_onchain_metrics(contract_address):
    """Return {'whale_count': n}, or None when the fetch could not be performed.

    None is not zero: nothing was measured, and the caller must not store a number.
    """
    key = os.getenv('ETHERSCAN_KEY')
    if not key:
        warn("ETHERSCAN_KEY is not set - cannot count whale transfers")
        return None
    try:
        url = ('https://api.etherscan.io/api?module=account&action=tokentx'
               f'&contractaddress={contract_address}&sort=desc&apikey={key}')
        resp = requests.get(url, timeout=20)
        data = resp.json()
        if str(data.get('status')) != '1':
            warn(f"etherscan returned status={data.get('status')} message={data.get('message')}")
            return None
        transfers = [tx for tx in data.get('result', [])[:50] if int(tx['value']) > 1e18]
        return {'whale_count': len(transfers)}
    except Exception as exc:
        warn(f"whale fetch failed for {contract_address}: {type(exc).__name__}: {exc}")
        return None


def store_onchain(coin, metrics):
    """Write one row. Returns True only when the row was actually committed."""
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO onchain_metrics (coin, whale_count, fetch_date)
        VALUES (%s, %s, NOW())
        """, (coin, metrics['whale_count']))
        conn.commit()
        conn.close()
        return True
    except Exception as exc:
        error(f"could not store {coin}: {type(exc).__name__}: {exc}")
        return False


def run_onchain():
    coins = [('ETH', '0x...')]  # Add contract addresses
    written = skipped = 0
    for coin, addr in coins:
        if not is_real_address(addr):
            warn(f"skipping {coin}: no contract address configured (placeholder {addr!r}) - nothing to measure")
            skipped += 1
            continue
        metrics = fetch_onchain_metrics(addr)
        if metrics is None:
            warn(f"skipping {coin}: no metrics available this run")
            skipped += 1
            continue
        if store_onchain(coin, metrics):
            written += 1
        else:
            skipped += 1
    print(f"::notice title=onchain summary::written={written} skipped={skipped}")
    return 0


if __name__ == '__main__':
    raise SystemExit(run_onchain())
