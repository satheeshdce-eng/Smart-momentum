
import os
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
import pandas as pd
import pyotp

# =====================================================
# SMART MOMENTUM PRO - ANGEL ONE DATA ENGINE
# IPv4 API CONNECTION
# =====================================================

APP_NAME = "SMART MOMENTUM PRO"
API_BASE_URL = "https://apiconnect.angelone.in"

TIMEOUT = (10, 20)
IST = ZoneInfo("Asia/Kolkata")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SMART_MOMENTUM_PRO")


# =====================================================
# CONFIGURATION
# =====================================================

def get_env(*names):
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


API_KEY = get_env("ANGEL_API_KEY", "API_KEY")
CLIENT_CODE = get_env(
    "ANGEL_CLIENT_CODE", "CLIENT_CODE"
)
PASSWORD = get_env(
    "ANGEL_PASSWORD", "ANGEL_PIN", "PASSWORD"
)
TOTP_SECRET = get_env(
    "ANGEL_TOTP_SECRET", "TOTP_SECRET"
)

CLIENT_LOCAL_IP = get_env(
    "ANGEL_LOCAL_IP"
) or "127.0.0.1"

CLIENT_PUBLIC_IP = get_env(
    "ANGEL_PUBLIC_IP"
) or "0.0.0.0"

MAC_ADDRESS = get_env(
    "ANGEL_MAC_ADDRESS"
) or "00:00:00:00:00:00"


# =====================================================
# WATCHLIST - NSE CASH
# =====================================================

WATCHLIST = [
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "INFY",
    "TCS",
    "ITC",
    "LT",
    "AXISBANK",
    "KOTAKBANK"
]


# NSE SYMBOL TOKENS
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
    "KOTAKBANK": "1922"
}


# =====================================================
# GLOBAL SESSION
# =====================================================

session = requests.Session()

jwt_token = None
refresh_token = None
feed_token = None
session_active = False
last_error = None


def credentials_configured():
    return all([
        API_KEY,
        CLIENT_CODE,
        PASSWORD,
        TOTP_SECRET
    ])


def get_headers(authenticated=False):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-PrivateKey": API_KEY,
        "X-UserType": "USER",
        "X-SourceID": "WEB",
        "X-ClientLocalIP": CLIENT_LOCAL_IP,
        "X-ClientPublicIP": CLIENT_PUBLIC_IP,
        "X-MACAddress": MAC_ADDRESS
    }

    if authenticated and jwt_token:
        headers["Authorization"] = (
            "Bearer " + jwt_token
        )

    return headers


# =====================================================
# ANGEL ONE LOGIN
# =====================================================

def login(force=False):

    global jwt_token
    global refresh_token
    global feed_token
    global session_active
    global last_error

    if session_active and jwt_token and not force:
        return True

    if not credentials_configured():
        last_error = "Angel One credentials missing"
        logger.error(last_error)
        return False

    try:

        totp = pyotp.TOTP(TOTP_SECRET).now()

        url = (
            API_BASE_URL
            + "/rest/auth/angelbroking/user/v1/loginByPassword"
        )

        payload = {
            "clientcode": CLIENT_CODE,
            "password": PASSWORD,
            "totp": totp
        }

        response = session.post(
            url,
            json=payload,
            headers=get_headers(),
            timeout=TIMEOUT
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("status"):
            last_error = (
                result.get("message")
                or result.get("errorcode")
                or "Angel One login rejected"
            )
            session_active = False
            logger.error(last_error)
            return False

        data = result.get("data") or {}

        jwt_token = data.get("jwtToken")
        refresh_token = data.get("refreshToken")
        feed_token = data.get("feedToken")

        if not jwt_token:
            last_error = "JWT token missing in login response"
            session_active = False
            return False

        session_active = True
        last_error = None

        logger.info("Angel One login successful")

        return True

    except requests.exceptions.Timeout:
        last_error = "Connection timeout to Angel One IPv4 API"
        session_active = False
        logger.exception(last_error)
        return False

    except requests.exceptions.RequestException as exc:
        last_error = "Network error: " + str(exc)
        session_active = False
        logger.exception(last_error)
        return False

    except Exception as exc:
        last_error = str(exc)
        session_active = False
        logger.exception("Angel One login failed")
        return False


# =====================================================
# LOGIN STATUS
# =====================================================

def connection_status():

    return {
        "provider": "Angel One SmartAPI",
        "endpoint": API_BASE_URL,
        "credentials_configured": credentials_configured(),
        "session_active": session_active,
        "last_error": last_error,
        "market": "NSE CASH + NIFTY",
        "live_trading": False,
        "paper_trading": True
    }


def test_connection():

    success = login(force=True)

    return {
        "status": "success" if success else "error",
        "result": connection_status()
    }


# =====================================================
# PROFILE TEST
# =====================================================

def get_profile():

    global last_error

    if not login():
        return {
            "status": "error",
            "error": last_error
        }

    try:

        url = (
            API_BASE_URL
            + "/rest/secure/angelbroking/user/v1/getProfile"
        )

        response = session.get(
            url,
            headers=get_headers(authenticated=True),
            timeout=TIMEOUT
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("status"):
            last_error = result.get("message", "Profile request failed")
            return {
                "status": "error",
                "error": last_error
            }

        return {
            "status": "success",
            "profile": result.get("data")
        }

    except Exception as exc:
        last_error = str(exc)
        return {
            "status": "error",
            "error": last_error
        }


# =====================================================
# HISTORICAL MARKET DATA
# =====================================================

def get_history(
    symbol,
    interval="FIVE_MINUTE",
    days=5
):

    global last_error

    if not login():
        logger.error("Login required: %s", last_error)
        return pd.DataFrame()

    symbol = symbol.upper().strip()

    token = SYMBOL_TOKENS.get(symbol)

    if not token:
        logger.error("Unknown symbol: %s", symbol)
        return pd.DataFrame()

    allowed_intervals = {
        "ONE_MINUTE": 30,
        "THREE_MINUTE": 60,
        "FIVE_MINUTE": 100,
        "TEN_MINUTE": 100,
        "FIFTEEN_MINUTE": 200,
        "THIRTY_MINUTE": 200,
        "ONE_HOUR": 400,
        "ONE_DAY": 2000
    }

    if interval not in allowed_intervals:
        logger.error("Invalid interval: %s", interval)
        return pd.DataFrame()

    days = max(
        1,
        min(int(days), allowed_intervals[interval])
    )

    now = datetime.now(IST)
    start = now - timedelta(days=days)

    payload = {
        "exchange": "NSE",
        "symboltoken": token,
        "interval": interval,
        "fromdate": start.strftime("%Y-%m-%d %H:%M"),
        "todate": now.strftime("%Y-%m-%d %H:%M")
    }

    url = (
        API_BASE_URL
        + "/rest/secure/angelbroking/historical/v1/getCandleData"
    )

    try:

        response = session.post(
            url,
            json=payload,
            headers=get_headers(authenticated=True),
            timeout=TIMEOUT
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("status"):
            last_error = (
                result.get("message")
                or "Historical data request failed"
            )
            logger.error(
                "%s data error: %s",
                symbol,
                last_error
            )
            return pd.DataFrame()

        candles = result.get("data") or []

        if not candles:
            logger.warning("No candles available: %s", symbol)
            return pd.DataFrame()

        df = pd.DataFrame(
            candles,
            columns=[
                "datetime",
                "open",
                "high",
                "low",
                "close",
                "volume"
            ]
        )

        df["datetime"] = pd.to_datetime(
            df["datetime"],
            errors="coerce"
        )

        for column in [
            "open",
            "high",
            "low",
            "close",
            "volume"
        ]:
            df[column] = pd.to_numeric(
                df[column],
                errors="coerce"
            )

        df = df.dropna(
            subset=["open", "high", "low", "close"]
        )

        last_error = None

        logger.info(
            "%s candles received: %s",
            symbol,
            len(df)
        )

        return df.reset_index(drop=True)

    except requests.exceptions.Timeout:
        last_error = "Historical API connection timeout"
        logger.exception(last_error)
        return pd.DataFrame()

    except Exception as exc:
        last_error = str(exc)
        logger.exception(
            "Historical data failed for %s",
            symbol
        )
        return pd.DataFrame()


# =====================================================
# NIFTY DATA
# =====================================================

def get_nifty_data(
    interval="FIVE_MINUTE",
    days=5
):

    return get_history(
        "NIFTY",
        interval=interval,
        days=days
    )


# =====================================================
# MULTI STOCK DATA
# =====================================================

def get_all_stock_data(
    interval="FIVE_MINUTE",
    days=5
):

    results = {}

    for symbol in WATCHLIST:

        try:
            df = get_history(
                symbol,
                interval=interval,
                days=days
            )

            if not df.empty:
                results[symbol] = df

        except Exception:
            logger.exception(
                "Stock scan failed: %s",
                symbol
            )

    return results


# =====================================================
# DATA HEALTH
# =====================================================

def data_health():

    return {
        "app": APP_NAME,
        "provider": "Angel One SmartAPI",
        "endpoint": API_BASE_URL,
        "credentials_configured": credentials_configured(),
        "session_active": session_active,
        "watchlist_count": len(WATCHLIST),
        "watchlist": WATCHLIST,
        "nifty_token": SYMBOL_TOKENS["NIFTY"],
        "live_trading": False,
        "paper_trading": True,
        "last_error": last_error
    }


# =====================================================
# END OF ANGEL DATA ENGINE
# =====================================================
