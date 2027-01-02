
import os
import threading
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pyotp
from SmartApi import SmartConnect


# ==========================================
# SMART MOMENTUM PRO V3.0
# ANGEL ONE SMARTAPI CONFIGURATION
# ==========================================

IST = ZoneInfo("Asia/Kolkata")

API_ROOT = "https://apiconnect-v2.angelone.in"
API_TIMEOUT = 15

_api = None
_session_date = None
_lock = threading.RLock()

logger = logging.getLogger("SMART_MOMENTUM_PRO")


# ==========================================
# NSE STOCK WATCHLIST
# ==========================================

WATCHLIST = {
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

NIFTY_TOKEN = "99926000"


# ==========================================
# CREDENTIALS CHECK
# ==========================================

def credentials_ready():

    required = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]

    return all(
        os.getenv(key, "").strip()
        for key in required
    )


# ==========================================
# ANGEL ONE LOGIN
# ==========================================

def angel_login(force=False):

    global _api, _session_date

    if not credentials_ready():
        raise RuntimeError(
            "Angel One credentials missing in Railway Variables"
        )

    today = datetime.now(IST).date()

    with _lock:

        if (
            _api is not None
            and _session_date == today
            and not force
        ):
            return _api

        try:

            api = SmartConnect(
                api_key=os.environ["ANGEL_API_KEY"],
                root=API_ROOT,
                timeout=API_TIMEOUT
            )

            otp = pyotp.TOTP(
                os.environ["ANGEL_TOTP_SECRET"]
            ).now()

            result = api.generateSession(
                os.environ["ANGEL_CLIENT_CODE"],
                os.environ["ANGEL_PIN"],
                otp
            )

            if not result or not result.get("status"):

                raise RuntimeError(
                    "Angel One authentication failed"
                )

            _api = api
            _session_date = today

            logger.info(
                "Angel One login successful"
            )

            return _api

        except Exception as exc:

            _api = None
            _session_date = None

            logger.exception(
                "Angel One login error"
            )

            raise RuntimeError(
                f"Angel One connection failed: {type(exc).__name__}: {exc}"
            ) from exc


# ==========================================
# HISTORICAL DATA
# ==========================================

def get_history(symbol, market="CASH"):

    symbol = symbol.strip().upper()
    market = market.strip().upper()

    if market == "NIFTY":

        token = NIFTY_TOKEN

        exchange = "NSE"

    else:

        token = WATCHLIST.get(symbol)

        exchange = "NSE"

    if not token:

        raise ValueError(
            f"Invalid symbol: {symbol}"
        )

    api = angel_login()

    end = datetime.now(IST)

    start = end - timedelta(days=5)

    params = {

        "exchange": exchange,

        "symboltoken": token,

        "interval": "FIVE_MINUTE",

        "fromdate": start.strftime(
            "%Y-%m-%d %H:%M"
        ),

        "todate": end.strftime(
            "%Y-%m-%d %H:%M"
        )
    }

    try:

        response = api.getCandleData(params)

        if not response or not response.get("status"):

            raise RuntimeError(
                f"Angel historical data failed: {response}"
            )

        candles = response.get("data") or []

        if not candles:

            return None

        df = pd.DataFrame(
            candles,
            columns=[
                "Datetime",
                "Open",
                "High",
                "Low",
                "Close",
                "Volume"
            ]
        )

        df["Datetime"] = pd.to_datetime(
            df["Datetime"]
        )

        for column in [
            "Open",
            "High",
            "Low",
            "Close",
            "Volume"
        ]:

            df[column] = pd.to_numeric(
                df[column],
                errors="coerce"
            )

        df = df.dropna()

        df = df.drop_duplicates(
            subset=["Datetime"]
        )

        df = df.sort_values("Datetime")

        df.set_index(
            "Datetime",
            inplace=True
        )

        return df

    except Exception as exc:

        logger.exception(
            f"Historical data error: {symbol}"
        )

        raise RuntimeError(
            f"Historical data unavailable for {symbol}: {exc}"
        ) from exc


# ==========================================
# LIVE MARKET PRICE
# ==========================================

def get_ltp(symbol, market="CASH"):

    symbol = symbol.strip().upper()
    market = market.strip().upper()

    if market == "NIFTY":

        exchange = "NSE"
        trading_symbol = "Nifty 50"
        token = NIFTY_TOKEN

    else:

        token = WATCHLIST.get(symbol)

        if not token:

            raise ValueError(
                f"Invalid stock symbol: {symbol}"
            )

        exchange = "NSE"
        trading_symbol = symbol + "-EQ"

    api = angel_login()

    try:

        response = api.ltpData(
            exchange,
            trading_symbol,
            token
        )

        if not response or not response.get("status"):

            raise RuntimeError(
                f"LTP request failed: {response}"
            )

        data = response.get("data") or {}

        ltp = data.get("ltp")

        if ltp is None or float(ltp) <= 0:

            raise RuntimeError(
                "Invalid LTP received"
            )

        return float(ltp)

    except Exception as exc:

        logger.exception(
            f"LTP error: {symbol}"
        )

        raise RuntimeError(
            f"LTP unavailable for {symbol}: {exc}"
        ) from exc


# ==========================================
# ANGEL ONE CONNECTION TEST
# ==========================================

def angel_connection_test():

    result = {

        "provider": "Angel One SmartAPI",

        "endpoint": API_ROOT,

        "credentials_configured": credentials_ready(),

        "login": "not_tested",

        "nifty_data": "not_tested",

        "error": None

    }

    try:

        api = angel_login(force=True)

        result["login"] = "success"

        candles = get_history(
            "NIFTY",
            market="NIFTY"
        )

        if candles is not None and not candles.empty:

            result["nifty_data"] = "success"

            result["candles_received"] = len(candles)

        else:

            result["nifty_data"] = "no_data"

    except Exception as exc:

        result["login"] = (
            "failed"
            if result["login"] == "not_tested"
            else result["login"]
        )

        result["error"] = str(exc)

    return result


# ==========================================
# ANGEL ONE STATUS
# ==========================================

def angel_status():

    return {

        "credentials_configured": credentials_ready(),

        "session_active": (

            _api is not None

            and _session_date == datetime.now(IST).date()

        ),

        "provider": "Angel One SmartAPI",

        "api_endpoint": API_ROOT,

        "timeout_seconds": API_TIMEOUT,

        "market": "NSE CASH + NIFTY",

        "live_trading": False,

        "paper_trading": True

    }
