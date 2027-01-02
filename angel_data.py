
import os
import json
import time
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pyotp
import requests
from SmartApi import SmartConnect


# ==========================================
# SMART MOMENTUM PRO V3.0
# ANGEL ONE DATA ENGINE
# ==========================================

APP_VERSION = "3.0"

_api = None
_session_date = None

_lock = threading.RLock()
_data_lock = threading.Lock()

IST = "Asia/Kolkata"

MASTER_URL = (
    "https://margincalculator.angelbroking.com/"
    "OpenAPI_File/files/OpenAPIScripMaster.json"
)

MASTER_FILE = Path(__file__).resolve().parent / "instrument_master.json"

NIFTY_TOKEN = "99926000"

# 50 NSE liquid stocks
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
    "KOTAKBANK",
    "BHARTIARTL",
    "TATAMOTORS",
    "MARUTI",
    "TATASTEEL",
    "JSWSTEEL",
    "HINDALCO",
    "NTPC",
    "POWERGRID",
    "ONGC",
    "COALINDIA",
    "SUNPHARMA",
    "DRREDDY",
    "CIPLA",
    "DIVISLAB",
    "APOLLOHOSP",
    "BAJFINANCE",
    "BAJAJFINSV",
    "SHRIRAMFIN",
    "CHOLAFIN",
    "M&M",
    "TITAN",
    "TRENT",
    "ULTRACEMCO",
    "GRASIM",
    "ADANIENT",
    "ADANIPORTS",
    "BEL",
    "HAL",
    "ETERNAL",
    "WIPRO",
    "TECHM",
    "HCLTECH",
    "INDUSINDBK",
    "BANKBARODA",
    "PNB",
    "CANBK",
    "IOC",
    "BPCL",
    "PIDILITIND",
    "ASIANPAINT"
]

_token_map = {}
_master_loaded_at = None


# ==========================================
# 1. CREDENTIALS
# ==========================================

def credentials_ready():

    required = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]

    return all(
        os.getenv(key)
        for key in required
    )


# ==========================================
# 2. ANGEL LOGIN
# ==========================================

def angel_login(force=False):

    global _api, _session_date

    if not credentials_ready():
        raise RuntimeError(
            "Angel One credentials missing in Railway"
        )

    today = datetime.now().date()

    with _lock:

        if (
            _api is not None
            and _session_date == today
            and not force
        ):
            return _api

        last_error = None

        for attempt in range(1, 3):

            try:

                api = SmartConnect(
                    api_key=os.environ["ANGEL_API_KEY"]
                )

                otp = pyotp.TOTP(
                    os.environ["ANGEL_TOTP_SECRET"]
                ).now()

                response = api.generateSession(
                    os.environ["ANGEL_CLIENT_CODE"],
                    os.environ["ANGEL_PIN"],
                    otp
                )

                if not response or not response.get("status"):
                    raise RuntimeError(
                        "Angel login rejected: "
                        + str(response)
                    )

                _api = api
                _session_date = today

                return _api

            except Exception as error:

                last_error = error

                print(
                    f"Angel login attempt {attempt} failed: {error}"
                )

                if attempt < 2:
                    time.sleep(2)

        raise RuntimeError(
            f"Angel One login unavailable: {last_error}"
        )


# ==========================================
# 3. DOWNLOAD INSTRUMENT MASTER
# ==========================================

def load_instrument_master(force=False):

    global _token_map, _master_loaded_at

    with _data_lock:

        if (
            _token_map
            and _master_loaded_at
            and not force
            and (
                datetime.now() - _master_loaded_at
            ).total_seconds() < 86400
        ):
            return _token_map

        instruments = None

        # Try existing cached file
        if MASTER_FILE.exists() and not force:

            try:
                with open(
                    MASTER_FILE,
                    "r",
                    encoding="utf-8"
                ) as file:

                    instruments = json.load(file)

            except Exception:
                instruments = None

        # Download latest master
        if instruments is None:

            response = requests.get(
                MASTER_URL,
                timeout=(10, 30)
            )

            response.raise_for_status()

            instruments = response.json()

            if not isinstance(instruments, list):
                raise RuntimeError(
                    "Invalid Angel instrument master"
                )

            with open(
                MASTER_FILE,
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(instruments, file)

        mapping = {}

        for item in instruments:

            symbol = str(
                item.get("symbol", "")
            ).upper()

            exchange = str(
                item.get("exch_seg", "")
            ).lower()

            token = str(
                item.get("token", "")
            )

            if (
                exchange in ("nse", "nse_cm")
                and symbol.endswith("-EQ")
                and token
            ):

                name = symbol[:-3]

                mapping[name] = token

        if not mapping:
            raise RuntimeError(
                "NSE instrument tokens unavailable"
            )

        _token_map = mapping
        _master_loaded_at = datetime.now()

        print(
            "Instrument Master Loaded:",
            len(mapping)
        )

        return _token_map


# ==========================================
# 4. GET SYMBOL TOKEN
# ==========================================

def get_token(symbol, market="CASH"):

    symbol = symbol.strip().upper()

    if market.upper() == "NIFTY":
        return NIFTY_TOKEN

    mapping = load_instrument_master()

    token = mapping.get(symbol)

    if not token:
        raise ValueError(
            f"NSE token not found: {symbol}"
        )

    return token


# ==========================================
# 5. HISTORICAL DATA
# ==========================================

def get_history(
    symbol,
    market="CASH",
    days=30,
    interval="FIVE_MINUTE"
):

    symbol = symbol.strip().upper()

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
        raise ValueError(
            "Unsupported candle interval"
        )

    if days < 1 or days > allowed_intervals[interval]:
        raise ValueError(
            f"Invalid days for {interval}"
        )

    token = get_token(symbol, market)

    api = angel_login()

    now = datetime.now()

    start = now - timedelta(days=days)

    params = {
        "exchange": "NSE",
        "symboltoken": token,
        "interval": interval,
        "fromdate": start.strftime(
            "%Y-%m-%d %H:%M"
        ),
        "todate": now.strftime(
            "%Y-%m-%d %H:%M"
        )
    }

    response = None
    last_error = None

    for attempt in range(1, 3):

        try:

            response = api.getCandleData(params)

            if response and response.get("status"):
                break

            raise RuntimeError(
                f"Historical API rejected: {response}"
            )

        except Exception as error:

            last_error = error

            print(
                f"Historical attempt {attempt}: {error}"
            )

            if attempt < 2:
                time.sleep(2)

    else:

        raise RuntimeError(
            f"Historical data failed: {last_error}"
        )

    candles = response.get("data") or []

    if not candles:
        return pd.DataFrame(
            columns=[
                "Open", "High", "Low",
                "Close", "Volume"
            ]
        )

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
        df["Datetime"],
        errors="coerce"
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

    df.dropna(inplace=True)

    df.set_index(
        "Datetime",
        inplace=True
    )

    if df.index.tz is None:

        df.index = df.index.tz_localize(
            IST
        )

    else:

        df.index = df.index.tz_convert(
            IST
        )

    df.sort_index(inplace=True)

    df = df[
        ~df.index.duplicated(keep="last")
    ]

    return df


# ==========================================
# 6. NIFTY HISTORICAL DATA
# ==========================================

def get_nifty_history(days=30):

    return get_history(
        "NIFTY",
        market="NIFTY",
        days=days,
        interval="FIVE_MINUTE"
    )


# ==========================================
# 7. LIVE LTP
# ==========================================

def get_ltp(symbol, market="CASH"):

    symbol = symbol.strip().upper()

    token = get_token(symbol, market)

    api = angel_login()

    if market.upper() == "NIFTY":

        trading_symbol = "Nifty 50"

    else:

        trading_symbol = symbol + "-EQ"

    response = api.ltpData(
        "NSE",
        trading_symbol,
        token
    )

    if not response or not response.get("status"):

        raise RuntimeError(
            f"LTP unavailable: {response}"
        )

    data = response.get("data") or {}

    ltp = data.get("ltp")

    if ltp is None or float(ltp) <= 0:

        raise RuntimeError(
            "Invalid LTP received"
        )

    return float(ltp)


# ==========================================
# 8. GET 50 STOCKS
# ==========================================

def get_watchlist():

    return WATCHLIST.copy()


# ==========================================
# 9. SCAN STOCK HISTORICAL DATA
# ==========================================

def get_market_data(days=5):

    results = {}

    for symbol in WATCHLIST:

        try:

            df = get_history(
                symbol,
                market="CASH",
                days=days
            )

            results[symbol] = {
                "status": (
                    "success" if not df.empty
                    else "no_data"
                ),
                "candles": len(df),
                "data": df
            }

        except Exception as error:

            results[symbol] = {
                "status": "error",
                "message": str(error),
                "candles": 0
            }

            print(
                f"{symbol} scan error: {error}"
            )

    return results


# ==========================================
# 10. ANGEL ONE CONNECTION TEST
# ==========================================

def angel_connection_test():

    result = {
        "credentials_configured": credentials_ready(),
        "login": "not_tested",
        "instrument_master": "not_tested",
        "nifty_data": "not_tested"
    }

    try:

        angel_login()

        result["login"] = "success"

    except Exception as error:

        result["login"] = "failed"
        result["login_error"] = str(error)

        return result

    try:

        load_instrument_master()

        result["instrument_master"] = "success"

    except Exception as error:

        result["instrument_master"] = "failed"
        result["instrument_error"] = str(error)

        return result

    try:

        df = get_nifty_history(days=5)

        result["nifty_data"] = (
            "success" if not df.empty else "no_data"
        )

        result["nifty_candles"] = len(df)

    except Exception as error:

        result["nifty_data"] = "failed"
        result["nifty_error"] = str(error)

    return result


# ==========================================
# 11. ANGEL STATUS
# ==========================================

def angel_status():

    return {
        "provider": "Angel One SmartAPI",
        "version": APP_VERSION,
        "credentials_configured": credentials_ready(),
        "session_active": (
            _api is not None
            and _session_date == datetime.now().date()
        ),
        "watchlist_count": len(WATCHLIST),
        "historical_interval": "FIVE_MINUTE",
        "backtest_days_supported": 100
    }


# ==========================================
# END OF ANGEL DATA V3.0
# ==========================================
