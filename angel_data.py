"""SMART MOMENTUM PRO - Angel One SmartAPI data module.

Required Railway variables:
  ANGEL_API_KEY
  ANGEL_CLIENT_CODE
  ANGEL_PIN
  ANGEL_TOTP_SECRET

Optional:
  ANGEL_API_BASE_URL (defaults to IPv4/IPv6 endpoint because this app is
                      registered with Angel One using IPv6)
  ANGEL_LOCAL_IP, ANGEL_PUBLIC_IP, ANGEL_MAC_ADDRESS

This module only logs in and reads market data. It does not place orders.
"""

import logging
import os
from datetime import datetime, timedelta
from threading import Lock
from zoneinfo import ZoneInfo

import pandas as pd
import pyotp
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

APP_NAME = "SMART MOMENTUM PRO"
DEFAULT_API_BASE_URL = "https://apiconnect-v2.angelone.in"
API_BASE_URL = os.getenv("ANGEL_API_BASE_URL", DEFAULT_API_BASE_URL).strip().rstrip("/")
IST = ZoneInfo("Asia/Kolkata")
CONNECT_TIMEOUT = float(os.getenv("ANGEL_CONNECT_TIMEOUT", "20"))
READ_TIMEOUT = float(os.getenv("ANGEL_READ_TIMEOUT", "30"))
TIMEOUT = (CONNECT_TIMEOUT, READ_TIMEOUT)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("SMART_MOMENTUM_PRO")

# Do not retry login POSTs: a retry can cross a TOTP time window.
session = requests.Session()
session.headers.update({"User-Agent": "SMART-MOMENTUM-PRO/3.1"})
login_lock = Lock()

jwt_token = None
refresh_token = None
feed_token = None
session_active = False
last_error = None
last_login_at = None

WATCHLIST = [
    "RELIANCE", "HDFCBANK", "ICICIBANK", "SBIN", "INFY",
    "TCS", "ITC", "LT", "AXISBANK", "KOTAKBANK",
]

SYMBOL_TOKENS = {
    "NIFTY": "99926000",
    "RELIANCE": "2885",
    "HDFCBANK": "1333",
    "ICICIBANK": "4963",
    "SBIN": "3045",
    "INFY": "1594",
    "TCS": "11536",
    "ITC": "1660",
    "LT": "11483",
    "AXISBANK": "5900",
    "KOTAKBANK": "1922",
}

ALLOWED_INTERVALS = {
    "ONE_MINUTE": 30,
    "THREE_MINUTE": 60,
    "FIVE_MINUTE": 100,
    "TEN_MINUTE": 100,
    "FIFTEEN_MINUTE": 200,
    "THIRTY_MINUTE": 200,
    "ONE_HOUR": 400,
    "ONE_DAY": 2000,
}


def get_env(*names):
    """Return the first non-empty environment variable from names."""
    for name in names:
        value = os.getenv(name, "")
        if value and value.strip():
            return value.strip()
    return ""


def get_credentials():
    """Read credentials from Railway variables; never log their values."""
    return {
        "api_key": get_env("ANGEL_API_KEY", "API_KEY"),
        "client_code": get_env("ANGEL_CLIENT_CODE", "CLIENT_CODE"),
        "password": get_env("ANGEL_PIN", "ANGEL_PASSWORD", "PASSWORD"),
        "totp_secret": get_env("ANGEL_TOTP_SECRET", "TOTP_SECRET"),
    }


def credentials_configured():
    return all(get_credentials().values())


def credentials_ready():
    """Compatibility name used by main.py."""
    return credentials_configured()


def get_headers(authenticated=False):
    creds = get_credentials()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-PrivateKey": creds["api_key"],
        "X-UserType": "USER",
        "X-SourceID": "WEB",
        "X-ClientLocalIP": get_env("ANGEL_LOCAL_IP") or "127.0.0.1",
        "X-ClientPublicIP": get_env("ANGEL_PUBLIC_IP") or "0.0.0.0",
        "X-MACAddress": get_env("ANGEL_MAC_ADDRESS") or "00:00:00:00:00:00",
    }
    if authenticated and jwt_token:
        headers["Authorization"] = f"Bearer {jwt_token}"
    return headers


def _endpoint(path):
    return f"{API_BASE_URL}{path}"


def login(force=False):
    """Create an Angel One session. Returns True only after JWT is received."""
    global jwt_token, refresh_token, feed_token
    global session_active, last_error, last_login_at

    with login_lock:
        if session_active and jwt_token and not force:
            return True

        creds = get_credentials()
        missing = [key for key, value in creds.items() if not value]
        if missing:
            session_active = False
            last_error = "Missing Railway variable(s): " + ", ".join(missing)
            logger.error(last_error)
            return False

        try:
            # Generate a fresh TOTP immediately before the request.
            totp_code = pyotp.TOTP(creds["totp_secret"]).now()
            url = _endpoint("/rest/auth/angelbroking/user/v1/loginByPassword")
            payload = {
                "clientcode": creds["client_code"],
                "password": creds["password"],
                "totp": totp_code,
            }
            response = session.post(
                url,
                json=payload,
                headers=get_headers(authenticated=False),
                timeout=TIMEOUT,
            )
            response.raise_for_status()

            try:
                result = response.json()
            except ValueError:
                session_active = False
                last_error = f"Angel One returned non-JSON response (HTTP {response.status_code})"
                logger.error(last_error)
                return False

            if not result.get("status"):
                session_active = False
                jwt_token = refresh_token = feed_token = None
                # Angel's response message is safe to report; credentials are not logged.
                last_error = str(
                    result.get("message") or result.get("errorcode") or "Angel One login rejected"
                )
                logger.error("Angel One login rejected: %s", last_error)
                return False

            data = result.get("data") or {}
            new_jwt = data.get("jwtToken")
            if not new_jwt:
                session_active = False
                jwt_token = refresh_token = feed_token = None
                last_error = "Login response did not contain jwtToken"
                logger.error(last_error)
                return False

            jwt_token = new_jwt
            refresh_token = data.get("refreshToken")
            feed_token = data.get("feedToken")
            session_active = True
            last_error = None
            last_login_at = datetime.now(IST).isoformat()
            logger.info("Angel One login successful")
            return True

        except requests.exceptions.ConnectTimeout:
            session_active = False
            last_error = (
                f"Connect timeout reaching {API_BASE_URL}. Check Railway outbound network, "
                "IPv6 endpoint selection, and DNS. This is not proof of wrong PIN/TOTP."
            )
            logger.exception("Angel One connect timeout")
            return False
        except requests.exceptions.ReadTimeout:
            session_active = False
            last_error = "Angel One API read timeout"
            logger.exception(last_error)
            return False
        except requests.exceptions.HTTPError as exc:
            session_active = False
            status_code = exc.response.status_code if exc.response is not None else "unknown"
            # Avoid dumping response headers or any credentials.
            body = ""
            if exc.response is not None:
                try:
                    body = str(exc.response.json().get("message", ""))
                except Exception:
                    body = ""
            last_error = f"Angel One HTTP error {status_code}" + (f": {body}" if body else "")
            logger.exception(last_error)
            return False
        except requests.exceptions.RequestException as exc:
            session_active = False
            last_error = f"Angel One network request failed: {type(exc).__name__}"
            logger.exception(last_error)
            return False
        except Exception as exc:
            session_active = False
            last_error = f"Angel One login error: {type(exc).__name__}: {exc}"
            logger.exception("Angel One login error")
            return False


# Compatibility alias: some versions of main.py call angel_login().
def angel_login(force=False):
    return login(force=force)


def connection_status():
    return {
        "provider": "Angel One SmartAPI",
        "api_base_url": API_BASE_URL,
        "credentials_configured": credentials_configured(),
        "session_active": bool(session_active and jwt_token),
        "last_login_at": last_login_at,
        "last_error": last_error,
        "market": "NSE CASH + NIFTY",
        "live_trading": False,
        "paper_trading": True,
    }


def test_connection():
    success = login(force=True)
    return {
        "status": "success" if success else "error",
        "provider": "Angel One SmartAPI",
        "result": bool(success),
        "details": connection_status(),
    }


def get_profile():
    global last_error
    if not login():
        return {"status": "error", "error": last_error}

    try:
        response = session.get(
            _endpoint("/rest/secure/angelbroking/user/v1/getProfile"),
            headers=get_headers(authenticated=True),
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("status"):
            last_error = str(result.get("message") or result.get("errorcode") or "Profile request rejected")
            return {"status": "error", "error": last_error}
        last_error = None
        return {"status": "success", "profile": result.get("data")}
    except requests.exceptions.RequestException as exc:
        last_error = f"Profile network error: {type(exc).__name__}"
        logger.exception(last_error)
        return {"status": "error", "error": last_error}
    except Exception as exc:
        last_error = f"Profile error: {type(exc).__name__}: {exc}"
        logger.exception(last_error)
        return {"status": "error", "error": last_error}


def get_history(symbol, interval="FIVE_MINUTE", days=5):
    global last_error

    if not login():
        logger.error("Historical data skipped: %s", last_error)
        return pd.DataFrame()

    symbol = str(symbol).upper().strip()
    token = SYMBOL_TOKENS.get(symbol)
    if not token:
        last_error = f"Unknown symbol: {symbol}"
        return pd.DataFrame()

    if interval not in ALLOWED_INTERVALS:
        last_error = f"Unsupported interval: {interval}"
        return pd.DataFrame()

    try:
        days = max(1, min(int(days), ALLOWED_INTERVALS[interval]))
    except (TypeError, ValueError):
        days = 5

    now = datetime.now(IST)
    start = now - timedelta(days=days)
    payload = {
        "exchange": "NSE",
        "symboltoken": token,
        "interval": interval,
        "fromdate": start.strftime("%Y-%m-%d %H:%M"),
        "todate": now.strftime("%Y-%m-%d %H:%M"),
    }

    try:
        response = session.post(
            _endpoint("/rest/secure/angelbroking/historical/v1/getCandleData"),
            json=payload,
            headers=get_headers(authenticated=True),
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("status"):
            last_error = str(result.get("message") or result.get("errorcode") or "Historical data rejected")
            logger.error("Historical data rejected for %s: %s", symbol, last_error)
            return pd.DataFrame()

        candles = result.get("data") or []
        if not candles:
            last_error = f"No candles returned for {symbol}"
            return pd.DataFrame()

        df = pd.DataFrame(
            candles,
            columns=["datetime", "open", "high", "low", "close", "volume"],
        )
        df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
        for column in ["open", "high", "low", "close", "volume"]:
            df[column] = pd.to_numeric(df[column], errors="coerce")
        df = df.dropna(subset=["datetime", "open", "high", "low", "close"])
        last_error = None
        logger.info("%s candles received: %s", symbol, len(df))
        return df.reset_index(drop=True)

    except requests.exceptions.RequestException as exc:
        last_error = f"Historical API network error: {type(exc).__name__}"
        logger.exception("Historical data failed for %s", symbol)
        return pd.DataFrame()
    except Exception as exc:
        last_error = f"Historical data error: {type(exc).__name__}: {exc}"
        logger.exception("Historical data failed for %s", symbol)
        return pd.DataFrame()


def get_nifty_data(interval="FIVE_MINUTE", days=5):
    return get_history("NIFTY", interval=interval, days=days)


def get_all_stock_data(interval="FIVE_MINUTE", days=5):
    results = {}
    for symbol in WATCHLIST:
        try:
            data = get_history(symbol, interval=interval, days=days)
            if not data.empty:
                results[symbol] = data
        except Exception:
            logger.exception("Stock scan failed: %s", symbol)
    return results


def data_health():
    return {
        "app": APP_NAME,
        "provider": "Angel One SmartAPI",
        "api_base_url": API_BASE_URL,
        "credentials_configured": credentials_configured(),
        "session_active": bool(session_active and jwt_token),
        "watchlist_count": len(WATCHLIST),
        "watchlist": WATCHLIST,
        "nifty_token": SYMBOL_TOKENS["NIFTY"],
        "live_trading": False,
        "paper_trading": True,
        "last_error": last_error,
    }


# Compatibility aliases used by different revisions of the project.
get_connection_status = connection_status
angel_status = connection_status
