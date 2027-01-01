
import os
import threading
from datetime import datetime, timedelta

import pandas as pd
import pyotp
from SmartApi import SmartConnect

# =====================================
# ANGEL ONE CONFIGURATION
# =====================================

_api = None
_session_date = None
_lock = threading.Lock()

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


# =====================================
# CREDENTIALS CHECK
# =====================================

def credentials_ready():

    keys = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]

    return all(os.getenv(key) for key in keys)


# =====================================
# ANGEL ONE LOGIN
# =====================================

def angel_login(force=False):

    global _api, _session_date

    if not credentials_ready():
        raise RuntimeError("Angel credentials missing")

    today = datetime.now().date()

    with _lock:

        if (
            _api is not None
            and _session_date == today
            and not force
        ):
            return _api

        api = SmartConnect(
            api_key=os.environ["ANGEL_API_KEY"]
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
            raise RuntimeError("Angel login failed")

        _api = api
        _session_date = today

        return _api


# =====================================
# HISTORICAL CANDLE DATA
# =====================================

def get_history(symbol, market="CASH"):

    symbol = symbol.strip().upper()

    if market == "NIFTY":

        token = NIFTY_TOKEN

    else:

        token = WATCHLIST.get(symbol)

    if not token:
        raise ValueError("Invalid symbol")

    api = angel_login()

    end = datetime.now()
    start = end - timedelta(days=5)

    params = {

        "exchange": "NSE",

        "symboltoken": token,

        "interval": "FIVE_MINUTE",

        "fromdate": start.strftime(
            "%Y-%m-%d %H:%M"
        ),

        "todate": end.strftime(
            "%Y-%m-%d %H:%M"
        )
    }

    response = api.getCandleData(params)

    if not response or not response.get("status"):
        raise RuntimeError(
            "Angel candle data unavailable"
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

    df.set_index(
        "Datetime",
        inplace=True
    )

    return df.dropna()


# =====================================
# LIVE MARKET PRICE (LTP)
# =====================================

def get_ltp(symbol, market="CASH"):

    symbol = symbol.strip().upper()

    if market == "NIFTY":

        exchange = "NSE"
        trading_symbol = "Nifty 50"
        token = NIFTY_TOKEN

    else:

        token = WATCHLIST.get(symbol)

        if not token:
            raise ValueError(
                "Invalid symbol"
            )

        exchange = "NSE"
        trading_symbol = symbol + "-EQ"

    api = angel_login()

    response = api.ltpData(
        exchange,
        trading_symbol,
        token
    )

    if not response or not response.get("status"):

        raise RuntimeError(
            "Angel One LTP unavailable"
        )

    data = response.get("data") or {}

    ltp = data.get("ltp")

    if ltp is None or float(ltp) <= 0:

        raise RuntimeError(
            "Invalid LTP received"
        )

    return float(ltp)


# =====================================
# ANGEL ONE STATUS
# =====================================

def angel_status():

    return {

        "credentials_configured": credentials_ready(),

        "session_active": (
            _api is not None
            and _session_date == datetime.now().date()
        ),

        "provider": "Angel One SmartAPI"

    }
