
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd

from angel_data import get_history, WATCHLIST


IST = ZoneInfo("Asia/Kolkata")

# =====================================
# CONFIGURATION
# =====================================

MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

MAX_CANDLE_AGE_MINUTES = 15
MAX_FUTURE_CANDLE_MINUTES = 2

MAX_STOCKS = 5


# =====================================
# MARKET SESSION DETECTION
# =====================================

def get_market_session():

    now = datetime.now(IST)

    current_time = now.time()

    if now.weekday() >= 5:

        status = "WEEKEND"
        is_open = False

    elif current_time < MARKET_OPEN:

        status = "PRE_MARKET"
        is_open = False

    elif current_time <= MARKET_CLOSE:

        status = "MARKET_SESSION"
        is_open = True

    else:

        status = "MARKET_CLOSED"
        is_open = False

    return {
        "status": status,
        "is_open": is_open,
        "date": now.strftime("%Y-%m-%d"),
        "time_ist": now.strftime("%H:%M:%S"),
        "timezone": "Asia/Kolkata"
    }


# =====================================
# CANDLE FRESHNESS VALIDATION
# =====================================

def get_candle_age(df):

    if df is None or df.empty:
        return None

    latest_time = pd.Timestamp(df.index[-1])

    if latest_time.tzinfo is None:

        latest_time = latest_time.tz_localize(IST)

    else:

        latest_time = latest_time.tz_convert(IST)

    now = pd.Timestamp.now(tz=IST)

    age = (
        now - latest_time
    ).total_seconds() / 60

    return round(float(age), 2)


def is_fresh_data(df):

    age = get_candle_age(df)

    if age is None:
        return False

    if age < -MAX_FUTURE_CANDLE_MINUTES:
        return False

    if age > MAX_CANDLE_AGE_MINUTES:
        return False

    return True


# =====================================
# RSI CALCULATION
# =====================================

def calculate_rsi(close, period=14):

    delta = close.diff()

    gain = delta.clip(lower=0)

    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    rs = avg_gain / avg_loss.replace(
        0, float("nan")
    )

    rsi = 100 - (100 / (1 + rs))

    return rsi.fillna(50)


# =====================================
# ATR CALCULATION
# =====================================

def calculate_atr(df, period=14):

    high = df["High"]

    low = df["Low"]

    close = df["Close"]

    previous_close = close.shift(1)

    tr = pd.concat([
        high - low,
        (high - previous_close).abs(),
        (low - previous_close).abs()
    ], axis=1).max(axis=1)

    atr = tr.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    return float(atr.iloc[-1])


# =====================================
# VWAP CALCULATION
# =====================================

def calculate_vwap(df):

    typical_price = (
        df["High"] +
        df["Low"] +
        df["Close"]
    ) / 3

    volume = df["Volume"]

    total_volume = volume.sum()

    if total_volume <= 0:
        return None

    vwap = (
        (typical_price * volume).sum()
        / total_volume
    )

    return float(vwap)


# =====================================
# NIFTY MARKET DIRECTION
# =====================================

def get_market_direction():

    try:

        df = get_history("^NSEI", "NIFTY")

        if df is None or len(df) < 30:

            return {
                "direction": "NO DATA",
                "reason": "Insufficient NIFTY candles"
            }

        df = df.dropna()

        if not is_fresh_data(df):

            return {
                "direction": "NO DATA",
                "reason": "NIFTY candle is stale",
                "candle_age_minutes": get_candle_age(df)
            }

        close = df["Close"]

        ema9 = close.ewm(
            span=9,
            adjust=False
        ).mean().iloc[-1]

        ema21 = close.ewm(
            span=21,
            adjust=False
        ).mean().iloc[-1]

        last = float(close.iloc[-1])

        if last > ema9 > ema21:

            direction = "BULLISH"

        elif last < ema9 < ema21:

            direction = "BEARISH"

        else:

            direction = "SIDEWAYS"

        return {
            "direction": direction,
            "nifty_close": round(last, 2),
            "ema9": round(float(ema9), 2),
            "ema21": round(float(ema21), 2),
            "candle_age_minutes": get_candle_age(df)
        }

    except Exception as e:

        return {
            "direction": "NO DATA",
            "error": str(e)
        }


# =====================================
# AI MOMENTUM SCANNER V4
# =====================================

def scan_top5():

    session = get_market_session()

    # =================================
    # MARKET CLOSED PROTECTION
    # =================================

    if not session["is_open"]:

        return {
            "status": "market_closed",
            "strategy": "SMART MOMENTUM PRO V4",
            "reason": "NSE market session is not active",
            "market_session": session,
            "stocks_scanned": 0,
            "valid_signals": 0,
            "top5": []
        }

    # =================================
    # NIFTY DIRECTION
    # =================================

    market = get_market_direction()

    if market["direction"] == "NO DATA":

        return {
            "status": "no_trade",
            "reason": "NIFTY live data unavailable or stale",
            "strategy": "SMART MOMENTUM PRO V4",
            "market_session": session,
            "market": market,
            "stocks_scanned": 0,
            "valid_signals": 0,
            "top5": []
        }

    results = []

    diagnostics = {

        "total_stocks": len(WATCHLIST),

        "data_unavailable": 0,

        "insufficient_candles": 0,

        "stale_data": 0,

        "invalid_volume": 0,

        "indicator_failed": 0,

        "market_not_bullish": 0,

        "conditions_not_met": 0,

        "valid_buy_signals": 0
    }

    # =================================
    # STOCK SCANNING
    # =================================

    for symbol in WATCHLIST:

        try:

            df = get_history(symbol, "CASH")

            if df is None or len(df) == 0:

                diagnostics["data_unavailable"] += 1
                continue

            required = [
                "Open",
                "High",
                "Low",
                "Close",
                "Volume"
            ]

            if not all(
                column in df.columns
                for column in required
            ):

                diagnostics["data_unavailable"] += 1
                continue

            df = df[required].copy().dropna()

            if len(df) < 30:

                diagnostics["insufficient_candles"] += 1
                continue

            # Live candle validation

            if not is_fresh_data(df):

                diagnostics["stale_data"] += 1
                continue

            close = df["Close"]

            volume = df["Volume"]

            last = df.iloc[-1]

            if last["Close"] <= 0:

                diagnostics["invalid_volume"] += 1
                continue

            if last["Volume"] <= 0:

                diagnostics["invalid_volume"] += 1
                continue

            # EMA 9 / EMA 21

            ema9_series = close.ewm(
                span=9,
                adjust=False
            ).mean()

            ema21_series = close.ewm(
                span=21,
                adjust=False
            ).mean()

            ema9 = float(ema9_series.iloc[-1])

            ema21 = float(ema21_series.iloc[-1])

            # RSI

            rsi = float(
                calculate_rsi(close).iloc[-1]
            )

            # VWAP

            vwap = calculate_vwap(df)

            if vwap is None:

                diagnostics["indicator_failed"] += 1
                continue

            # ATR

            atr = calculate_atr(df)

            if pd.isna(atr) or atr <= 0:

                diagnostics["indicator_failed"] += 1
                continue

            # Momentum

            momentum = (
                (close.iloc[-1] / close.iloc[-4]) - 1
            ) * 100

            # Volume ratio

            avg_volume = volume.iloc[-21:-1].mean()

            if pd.isna(avg_volume) or avg_volume <= 0:

                diagnostics["invalid_volume"] += 1
                continue

            volume_ratio = (
                float(last["Volume"]) /
                float(avg_volume)
            )

            # =================================
            # BUY CONDITIONS
            # =================================

            trend_ok = (
                close.iloc[-1] > ema9 > ema21
            )

            vwap_ok = (
                close.iloc[-1] > vwap
            )

            rsi_ok = (
                50 <= rsi <= 75
            )

            momentum_ok = (
                momentum > 0
            )

            volume_ok = (
                volume_ratio >= 1.2
            )

            market_ok = (
                market["direction"] == "BULLISH"
            )

            if not market_ok:

                diagnostics["market_not_bullish"] += 1
                continue

            if not all([
                trend_ok,
                vwap_ok,
                rsi_ok,
                momentum_ok,
                volume_ok
            ]):

                diagnostics["conditions_not_met"] += 1
                continue

            # =================================
            # ENTRY / SL / TARGET
            # =================================

            entry = float(last["Close"])

            stop_loss = entry - (1.5 * atr)

            target = entry + (3.0 * atr)

            risk = entry - stop_loss

            reward = target - entry

            risk_reward = reward / risk

            # =================================
            # SIGNAL SCORE
            # =================================

            score = (
                momentum * 2
                + volume_ratio * 3
                + (rsi - 50) * 0.2
            )

            results.append({

                "symbol": symbol,

                "signal": "BUY WATCH",

                "entry": round(entry, 2),

                "stop_loss": round(stop_loss, 2),

                "target": round(target, 2),

                "risk_reward": round(
                    risk_reward, 2
                ),

                "atr": round(atr, 2),

                "price": round(entry, 2),

                "momentum_percent": round(
                    float(momentum), 2
                ),

                "volume_ratio": round(
                    float(volume_ratio), 2
                ),

                "ema9": round(ema9, 2),

                "ema21": round(ema21, 2),

                "vwap": round(vwap, 2),

                "rsi": round(rsi, 2),

                "score": round(float(score), 2)

            })

            diagnostics["valid_buy_signals"] += 1

        except Exception:

            diagnostics["indicator_failed"] += 1
            continue

    # =================================
    # TOP 5 RANKING
    # =================================

    results.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    top5 = results[:MAX_STOCKS]

    return {

        "status": "success" if top5 else "no_trade",

        "strategy": "SMART MOMENTUM PRO V4",

        "market_session": session,

        "market": market,

        "stocks_scanned": len(WATCHLIST),

        "valid_signals": len(results),

        "diagnostics": diagnostics,

        "top5": top5

    }
