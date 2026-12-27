
import os
import threading
from datetime import datetime, timedelta
import pandas as pd
import pyotp

from SmartApi import SmartConnect

_api = None
_session_date = None
_lock = threading.Lock()

# NSE equity symbol tokens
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
    "KOTAKBANK": "1922",
    "BHARTIARTL": "10604",
    "TATAMOTORS": "3456",
    "MARUTI": "10999",
    "TATASTEEL": "3499",
    "BAJFINANCE": "317",
    "SUNPHARMA": "3351",
    "NTPC": "11630",
    "POWERGRID": "14977",
    "ONGC": "2475",
}

# NSE NIFTY 50 index token
NIFTY_TOKEN = "99926000"


def credentials_ready():
    names = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]
    return all(os.getenv(x) for x in names)


def angel_login(force=False):
    global _api, _session_date

    if not credentials_ready():
        raise RuntimeError("Angel API credentials missing")

    today = datetime.now().date()

    with _lock:
        if _api is not None and _session_date == today and not force:
            return _api

        api = SmartConnect(
            api_key=os.environ["ANGEL_API_KEY"]
        )

        totp = pyotp.TOTP(
            os.environ["ANGEL_TOTP_SECRET"]
        ).now()

        result = api.generateSession(
            os.environ["ANGEL_CLIENT_CODE"],
            os.environ["ANGEL_PIN"],
            totp
        )

        if not result or not result.get("status"):
            raise RuntimeError("Angel One login failed")

        _api = api
        _session_date = today

        return _api


def get_history(symbol, market="CASH"):
    if market == "NIFTY":
        token = NIFTY_TOKEN
        exchange = "NSE"
    else:
        token = WATCHLIST.get(symbol)

        if not token:
            raise ValueError("Unknown Angel symbol token")

        exchange = "NSE"

    end = datetime.now()
    start = end - timedelta(days=5)

    params = {
        "exchange": exchange,
        "symboltoken": token,
        "interval": "FIVE_MINUTE",
        "fromdate": start.strftime("%Y-%m-%d %H:%M"),
        "todate": end.strftime("%Y-%m-%d %H:%M")
    }

    api = angel_login()

    response = api.getCandleData(params)

    if not response or not response.get("status"):
        # One re-login attempt for expired session
        api = angel_login(force=True)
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

    df = df.set_index("Datetime")

    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df.dropna()


def angel_status():
    return {
        "credentials_configured": credentials_ready(),
        "session_active": (
            _api is not None
            and _session_date == datetime.now().date()
        ),
        "provider": "Angel One SmartAPI",
        "mode": "MARKET DATA + PAPER TRADING",
        "orders_enabled": False
    }
