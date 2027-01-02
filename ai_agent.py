
import pandas as pd
import numpy as np

from datetime import time
from angel_data import get_history


# ==========================================
# SMART MOMENTUM PRO V2.0
# ORB AI SCANNER
# ==========================================

APP_NAME = "SMART MOMENTUM PRO"
VERSION = "2.0"

DAILY_MAX_LOSS = 500
TRADE_RISK = 200
MAX_TRADES_PER_DAY = 2

LIVE_TRADING = False
PAPER_TRADING = True

ENTRY_END = time(11, 0)

PAPER_BOOK = {
    "date": None,
    "trades": [],
    "position": None,
    "daily_pnl": 0.0
}


# ==========================================
# 1. GET NIFTY DATA
# ==========================================

def get_nifty_data():

    try:
        raw = get_history("^NSEI", "NIFTY")

        if raw is None or raw.empty:
            return pd.DataFrame()

        return prepare_data(raw)

    except Exception as e:

        print("NIFTY DATA ERROR:", str(e))
        return pd.DataFrame()


# ==========================================
# 2. INDICATORS
# ==========================================

def prepare_data(df):

    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()

    df.columns = [
        str(c).strip().capitalize()
        for c in df.columns
    ]

    required = [
        "Open", "High", "Low",
        "Close", "Volume"
    ]

    if not all(c in df.columns for c in required):
        return pd.DataFrame()

    df = df[required].copy()

    df.index = pd.to_datetime(df.index)

    if df.index.tz is not None:
        df.index = df.index.tz_convert(
            "Asia/Kolkata"
        )

    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]

    for col in required:
        df[col] = pd.to_numeric(
            df[col], errors="coerce"
        )

    df = df.dropna()

    df["EMA9"] = df["Close"].ewm(
        span=9, adjust=False
    ).mean()

    df["EMA21"] = df["Close"].ewm(
        span=21, adjust=False
    ).mean()

    typical = (
        df["High"] +
        df["Low"] +
        df["Close"]
    ) / 3

    groups = df.index.date

    pv = (
        typical * df["Volume"]
    ).groupby(groups).cumsum()

    volume = (
        df["Volume"]
    ).groupby(groups).cumsum()

    df["VWAP"] = (
        pv / volume.replace(0, np.nan)
    )

    df["AVG_VOLUME"] = (
        df["Volume"].rolling(20).mean()
    )

    return df


# ==========================================
# 3. CONFIRMATION
# ==========================================

def market_confirmation(row, direction):

    if direction == "BUY CE":

        return (
            row["Close"] > row["VWAP"]
            and row["EMA9"] > row["EMA21"]
        )

    if direction == "BUY PE":

        return (
            row["Close"] < row["VWAP"]
            and row["EMA9"] < row["EMA21"]
        )

    return False


def volume_confirmation(row):

    avg = row["AVG_VOLUME"]

    if pd.isna(avg) or avg <= 0:
        return False

    return row["Volume"] >= avg * 1.2


# ==========================================
# 4. OPENING RANGE
# ==========================================

def opening_range(df, minutes):

    cutoff = (
        time(9, 25)
        if minutes == 10
        else time(9, 30)
    )

    opening = df[
        df.index.time < cutoff
    ]

    if opening.empty:
        return None

    return {
        "high": float(opening["High"].max()),
        "low": float(opening["Low"].min())
    }


# ==========================================
# 5. ORB 10 / ORB 15
# ==========================================

def orb_breakout(df, minutes):

    levels = opening_range(df, minutes)

    if levels is None:
        return None

    start = (
        time(9, 25)
        if minutes == 10
        else time(9, 30)
    )

    candles = df[
        (df.index.time >= start)
        & (df.index.time <= ENTRY_END)
    ]

    for timestamp, row in candles.iterrows():

        if not volume_confirmation(row):
            continue

        direction = None

        if row["Close"] > levels["high"]:
            direction = "BUY CE"

        elif row["Close"] < levels["low"]:
            direction = "BUY PE"

        if direction is None:
            continue

        if not market_confirmation(row, direction):
            continue

        stop = (
            levels["low"]
            if direction == "BUY CE"
            else levels["high"]
        )

        return {
            "strategy": f"ORB_{minutes}",
            "signal": direction,
            "entry_time": str(timestamp),
            "entry": float(row["Close"]),
            "stop_loss": stop,
            "orb_high": levels["high"],
            "orb_low": levels["low"]
        }

    return None


# ==========================================
# 6. BREAKOUT + RETEST
# ==========================================

def breakout_retest(df):

    levels = opening_range(df, 15)

    if levels is None:
        return None

    candles = df[
        (df.index.time >= time(9, 30))
        & (df.index.time <= ENTRY_END)
    ]

    breakout = None

    for timestamp, row in candles.iterrows():

        if breakout is None:

            if (
                row["Close"] > levels["high"]
                and market_confirmation(row, "BUY CE")
            ):
                breakout = "BUY CE"

            elif (
                row["Close"] < levels["low"]
                and market_confirmation(row, "BUY PE")
            ):
                breakout = "BUY PE"

            continue

        if breakout == "BUY CE":

            if (
                row["Low"] <= levels["high"]
                and row["Close"] > levels["high"]
                and market_confirmation(row, "BUY CE")
                and volume_confirmation(row)
            ):

                return {
                    "strategy": "BREAKOUT_RETEST",
                    "signal": "BUY CE",
                    "entry_time": str(timestamp),
                    "entry": float(row["Close"]),
                    "stop_loss": levels["low"],
                    "orb_high": levels["high"],
                    "orb_low": levels["low"]
                }

        if breakout == "BUY PE":

            if (
                row["High"] >= levels["low"]
                and row["Close"] < levels["low"]
                and market_confirmation(row, "BUY PE")
                and volume_confirmation(row)
            ):

                return {
                    "strategy": "BREAKOUT_RETEST",
                    "signal": "BUY PE",
                    "entry_time": str(timestamp),
                    "entry": float(row["Close"]),
                    "stop_loss": levels["high"],
                    "orb_high": levels["high"],
                    "orb_low": levels["low"]
                }

    return None


# ==========================================
# 7. STRATEGY D - AI FILTER
# ==========================================

def strategy_d(df):

    candidates = []

    for result in [
        orb_breakout(df, 10),
        orb_breakout(df, 15),
        breakout_retest(df)
    ]:

        if result is not None:
            candidates.append(result)

    if not candidates:
        return None

    candidates.sort(
        key=lambda x: x["entry_time"]
    )

    return candidates[0]


# ==========================================
# 8. LIVE MARKET SCANNER
# ==========================================

def scan_orb():

    df = get_nifty_data()

    if df.empty:
        return {
            "status": "no_trade",
            "reason": "NIFTY DATA UNAVAILABLE"
        }

    today = df.index[-1].date()

    day = df[
        df.index.date == today
    ]

    signal = strategy_d(day)

    if signal is None:

        return {
            "status": "no_trade",
            "strategy": "ORB AI D",
            "reason": "No confirmed breakout"
        }

    return {
        "status": "paper_signal",
        "strategy": "ORB AI D",
        "market": "NIFTY",
        "signal": signal,
        "risk_limit": TRADE_RISK,
        "daily_limit": DAILY_MAX_LOSS,
        "live_trading": False
    }


# ==========================================
# 9. BACKTESTING
# ==========================================

def backtest_orb(days=30):

    df = get_nifty_data()

    if df.empty:
        return {
            "status": "error",
            "reason": "No market data"
        }

    dates = sorted(set(df.index.date))[-days:]

    results = []

    for date in dates:

        day = df[
            df.index.date == date
        ]

        signal = strategy_d(day)

        if signal is None:
            continue

        entry = signal["entry"]
        stop = signal["stop_loss"]

        if signal["signal"] == "BUY CE":
            risk = entry - stop
        else:
            risk = stop - entry

        if risk <= 0:
            continue

        target = (
            entry + risk * 1.5
            if signal["signal"] == "BUY CE"
            else entry - risk * 1.5
        )

        future = day[
            day.index >
            pd.Timestamp(signal["entry_time"])
        ]

        exit_price = entry
        reason = "DAY_END"

        for _, candle in future.iterrows():

            if signal["signal"] == "BUY CE":

                if candle["Low"] <= stop:
                    exit_price = stop
                    reason = "STOP_LOSS"
                    break

                if candle["High"] >= target:
                    exit_price = target
                    reason = "TARGET"
                    break

            else:

                if candle["High"] >= stop:
                    exit_price = stop
                    reason = "STOP_LOSS"
                    break

                if candle["Low"] <= target:
                    exit_price = target
                    reason = "TARGET"
                    break

            exit_price = candle["Close"]

        points = (
            exit_price - entry
            if signal["signal"] == "BUY CE"
            else entry - exit_price
        )

        results.append({
            "date": str(date),
            "strategy": signal["strategy"],
            "signal": signal["signal"],
            "entry": round(entry, 2),
            "exit": round(exit_price, 2),
            "points": round(points, 2),
            "reason": reason
        })

    wins = sum(
        1 for x in results if x["points"] > 0
    )

    losses = sum(
        1 for x in results if x["points"] <= 0
    )

    return {
        "status": "success",
        "mode": "INDEX_POINT_BACKTEST",
        "days": len(dates),
        "trades": len(results),
        "wins": wins,
        "losses": losses,
        "win_rate": round(
            wins / len(results) * 100, 2
        ) if results else 0,
        "total_points": round(
            sum(x["points"] for x in results), 2
        ),
        "results": results
    }


# ==========================================
# 10. PAPER TRADING
# ==========================================

def paper_trade_scan():

    global PAPER_BOOK

    df = get_nifty_data()

    if df.empty:
        return {
            "status": "error",
            "reason": "No NIFTY data"
        }

    today = str(df.index[-1].date())

    if PAPER_BOOK["date"] != today:

        PAPER_BOOK = {
            "date": today,
            "trades": [],
            "position": None,
            "daily_pnl": 0.0
        }

    day = df[
        df.index.date == df.index[-1].date()
    ]

    last = day.iloc[-1]

    # Manage open virtual trade

    position = PAPER_BOOK["position"]

    if position:

        stop = position["stop_loss"]
        target = position["target"]

        direction = position["signal"]

        exit_price = None
        reason = None

        if direction == "BUY CE":

            if last["Low"] <= stop:
                exit_price = stop
                reason = "STOP_LOSS"

            elif last["High"] >= target:
                exit_price = target
                reason = "TARGET"

        else:

            if last["High"] >= stop:
                exit_price = stop
                reason = "STOP_LOSS"

            elif last["Low"] <= target:
                exit_price = target
                reason = "TARGET"

        if exit_price is not None:

            points = (
                exit_price - position["entry"]
                if direction == "BUY CE"
                else position["entry"] - exit_price
            )

            PAPER_BOOK["daily_pnl"] += points

            PAPER_BOOK["trades"].append({
                **position,
                "exit": round(exit_price, 2),
                "points": round(points, 2),
                "reason": reason
            })

            PAPER_BOOK["position"] = None

            return {
                "status": "paper_closed",
                "reason": reason,
                "points": round(points, 2)
            }

        return {
            "status": "position_open",
            "position": position
        }

    if len(PAPER_BOOK["trades"]) >= MAX_TRADES_PER_DAY:
        return {
            "status": "trade_limit_reached"
        }

    signal = strategy_d(day)

    if signal is None:
        return {
            "status": "waiting_for_signal"
        }

    entry = signal["entry"]
    stop = signal["stop_loss"]

    risk = abs(entry - stop)

    if risk <= 0:
        return {
            "status": "invalid_stop"
        }

    target = (
        entry + risk * 1.5
        if signal["signal"] == "BUY CE"
        else entry - risk * 1.5
    )

    position = {
        **signal,
        "target": round(target, 2),
        "mode": "PAPER_ONLY"
    }

    PAPER_BOOK["position"] = position

    return {
        "status": "paper_entry",
        "position": position,
        "live_trading": False,
        "message": "NO REAL ORDER PLACED"
    }


# ==========================================
# 11. OLD MAIN.PY COMPATIBILITY
# ==========================================

def scan_top5():

    result = scan_orb()

    return {
        "status": result.get(
            "status", "no_trade"
        ),
        "strategy": "ORB AI D",
        "stocks_scanned": 1,
        "top5": (
            [result["signal"]]
            if result.get("status") == "paper_signal"
            else []
        ),
        "diagnostics": result
    }


# ==========================================
# END OF SMART MOMENTUM PRO V2.0
# ==========================================
