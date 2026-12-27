
import os
from angel_data import get_history as angel_get_history
from angel_data import WATCHLIST as ANGEL_WATCHLIST
import threading
from datetime import datetime, timedelta

import pandas as pd
import pyotp
from SmartApi import SmartConnect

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


def credentials_ready():
    keys = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]
    return all(os.getenv(k) for k in keys)


def angel_login(force=False):
    global _api, _session_date

    if not credentials_ready():
        raise RuntimeError("Angel credentials missing")

    today = datetime.now().date()

    with _lock:
        if _api and _session_date == today and not force:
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


def get_history(symbol, market="CASH"):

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
        "fromdate": start.strftime("%Y-%m-%d %H:%M"),
        "todate": end.strftime("%Y-%m-%d %H:%M")
    }

    response = api.getCandleData(params)

    if not response or not response.get("status"):
        raise RuntimeError("Angel candle data unavailable")

    candles = response.get("data") or []

    if not candles:
        return None

    df = pd.DataFrame(
        candles,
        columns=[
            "Datetime", "Open", "High",
            "Low", "Close", "Volume"
        ]
    )

    df["Datetime"] = pd.to_datetime(df["Datetime"])

    df.set_index("Datetime", inplace=True)

    return df


def angel_status():
    return {
        "credentials_configured": credentials_ready(),
        "session_active": (
            _api is not None
            and _session_date == datetime.now().date()
        ),
        "provider": "Angel One SmartAPI"
    }
