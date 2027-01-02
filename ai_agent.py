
import pandas as pd
import numpy as np
from datetime import time
from angel_data import get_history

# =====================================
# SMART MOMENTUM PRO V2.0
# ORB AI STRATEGY
# =====================================

APP_NAME = "SMART MOMENTUM PRO"
VERSION = "2.0"

DAILY_MAX_LOSS = 500
TRADE_RISK = 200
MAX_TRADES_PER_DAY = 2

LIVE_TRADING = False
PAPER_TRADING = True

ORB10_TIME = time(9, 25)
ORB15_TIME = time(9, 30)
ENTRY_END = time(11, 0)

EMA_FAST = 9
EMA_SLOW = 21
VOLUME_FACTOR = 1.2

# Temporary paper-trading memory.
# Railway restart will reset this.
PAPER_BOOK = {
    "date": None,
    "trades": [],
    "position": None,
    "daily_points": 0.0
}


# =====================================
# INDICATORS
# =====================================

def prepare_data(df):

    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()

    df.columns = [str(c).capitalize() for c in df.columns]

    required = ["Open", "High", "Low", "Close", "Volume"]

    if not all(c in df.columns for c in required):
        return pd.DataFrame()

    df = df[required].copy()

    df.index = pd.to_datetime(df.index)

    if df.index.tz is not None:
        df.index = df.index.tz_convert("Asia/Kolkata")

    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]

    for col in required:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna()

    df["EMA9"] = df["Close"].ewm(
        span=EMA_FAST, adjust=False
    ).mean()

    df["EMA21"] = df["Close"].ewm(
        span=EMA_SLOW, adjust=False
    ).mean()

    typical = (
        df["High"] + df["Low"] + df["Close"]
    ) / 3

    date_groups = df.index.date

    cumulative_pv = (
        typical * df["Volume"]
    ).groupby(date_groups).cumsum()

    cumulative_volume = (
        df["Volume"]
    ).groupby(date_groups).cumsum()

    df["VWAP"] = (
        cumulative_pv /
        cumulative_volume.replace(0, np.nan)
    )

    df["AVG_VOLUME"] = (
        df["Volume"].rolling(20).mean()
    )

    return df


# =====================================
# MARKET CONFIRMATION
# =====================================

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

    avg = row.get("AVG_VOLUME", 0)

    if pd.isna(avg) or avg <= 0:
        return False

    return row["Volume"] >= avg * VOLUME_FACTOR


# =====================================
# ORB RANGE
# =====================================

def get_opening_range(day_data, minutes):

    cutoff = (
        ORB10_TIME if minutes == 10
        else ORB15_TIME
    )

    opening = day_data[
        day_data.index.time < cutoff
    ]

    if opening.empty:
        return None

    return {
        "high": float(opening["High"].max()),
        "low": float(opening["Low"].min())
    }


# =====================================
# STRATEGY A: 10 MIN ORB
# =====================================

def strategy_orb10(day_data):

    levels = get_opening_range(day_data, 10)

    if levels is None:
        return None

    return check_breakout(
        day_data,
        levels,
        "ORB10",
        ORB10_TIME
    )


# =====================================
# STRATEGY B: 15 MIN ORB
# =====================================

def strategy_orb15(day_data):

    levels = get_opening_range(day_data, 15)

    if levels is None:
        return None

    return check_breakout(
        day_data,
        levels,
        "ORB15",
        ORB15_TIME
    )


# =====================================
# BREAKOUT CHECK
# =====================================

def check_breakout(day_data, levels, strategy, start_time):

    eligible = day_data[
        (day_data.index.time >= start_time)
        & (day_data.index.time <= ENTRY_END)
    ]

    for timestamp, row in eligible.iterrows():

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

        return {
            "strategy": strategy,
            "signal": direction,
            "entry_time": str(timestamp),
            "entry": float(row["Close"]),
            "orb_high": levels["high"],
            "orb_low": levels["low"],
            "stop_loss": (
                levels["low"]
                if direction == "BUY CE"
                else levels["high"]
            ),
            "status": "PAPER_SIGNAL"
        }

    return None


# =====================================
# STRATEGY C: BREAKOUT + RETEST
# =====================================

def strategy_retest(day_data):

    levels = get_opening_range(day_data, 15)

    if levels is None:
        return None

    eligible = day_data[
        (day_data.index.time >= ORB15_TIME)
        & (day_data.index.time <= ENTRY_END)
    ]

    breakout = None

    for timestamp, row in eligible.iterrows():

        if breakout is None:

            if row["Close"] > levels["high"]:
                if market_confirmation(row, "BUY CE"):
                    breakout = "BUY CE"

            elif row["Close"] < levels["low"]:
                if market_confirmation(row, "BUY PE"):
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
                    "strategy": "RETEST",
                    "signal": "BUY CE",
                    "entry_time": str(timestamp),
                    "entry": float(row["Close"]),
                    "orb_high": levels["high"],
                    "orb_low": levels["low"],
                    "stop_loss": levels["low"],
                    "status": "PAPER_SIGNAL"
                }

        elif breakout == "BUY PE":

            if (
                row["High"] >= levels["low"]
                and row["Close"] < levels["low"]
                and market_confirmation(row, "BUY PE")
                and volume_confirmation(row)
            ):

                return {
                    "strategy": "RETEST",
                    "signal": "BUY PE",
                    "entry_time": str(timestamp),
                    "entry": float(row["Close"]),
                    "orb_high": levels["high"],
                    "orb_low": levels["low"],
                    "stop_loss": levels["high"],
                    "status": "PAPER_SIGNAL"
                }

    return None


# =====================================
# STRATEGY D: AI FILTER
# =====================================

def strategy_d(day_data):

    candidates = []

    for function in (
        strategy_orb10,
        strategy_orb15,
        strategy_retest
    ):

        result = function(day_data)

        if result:
            candidates.append(result)

    if not candidates:
        return None

    # Earliest valid entry is selected.
    # No multiple simultaneous positions.
    candidates.sort(
        key=lambda x: x["entry_time"]
    )

    selected = candidates[0]

    selected["all_strategies_checked"] = [
        "ORB10",
        "ORB15",
        "RETEST"
    ]

    return selected


# =====================================
# LIVE MARKET SIGNAL
# =====================================

def get_nifty_data():

    raw = get_history("^NSEI", "NIFTY")

    return prepare_data(raw)


def scan_orb():

    df = get_nifty_data()

    if df.empty:
        return {
            "status": "no_trade",
            "reason": "NIFTY data unavailable"
        }

    today = df.index[-1].date()

    day_data = df[
        df.index.date == today
    ]

    signal = strategy_d(day_data)

    if signal is None:
        return {
            "status": "no_trade",
            "strategy": "ORB AI D",
            "reason": "No confirmed ORB breakout",
            "paper_trading": True
        }

    return {
        "status": "paper_signal",
        "strategy": "ORB AI D",
        "market": "NIFTY",
        "signal": signal,
        "trade_risk_rupees": TRADE_RISK,
        "daily_loss_limit_rupees": DAILY_MAX_LOSS,
        "live_trading": False
    }


# =====================================
# BACKTESTING
# =====================================

def backtest_orb(days=30):

    df = get_nifty_data()

    if df.empty:
        return {"status": "error", "reason": "No candle data"}

    results = []

    dates = sorted(set(df.index.date))[-days:]

    for day in dates:

        day_data = df[
            df.index.date == day
        ]

        signal = strategy_d(day_data)

        if signal is None:
            continue

        entry = signal["entry"]
        stop = signal["stop_loss"]

        if signal["signal"] == "BUY CE":
            risk_points = entry - stop
        else:
            risk_points = stop - entry

        if risk_points <= 0:
            continue

        future = day_data[
            day_data.index >
            pd.Timestamp(signal["entry_time"])
        ]

        target = (
            entry + risk_points * 1.5
            if signal["signal"] == "BUY CE"
            else entry - risk_points * 1.5
        )

        exit_price = float(future.iloc[-1]["Close"]) if not future.empty else entry
        exit_reason = "DAY_END"

        for _, candle in future.iterrows():

            if signal["signal"] == "BUY CE":

                if candle["Low"] <= stop:
                    exit_price = stop
                    exit_reason = "STOP_LOSS"
                    break

                if candle["High"] >= target:
                    exit_price = target
                    exit_reason = "TARGET"
                    break

            else:

                if candle["High"] >= stop:
                    exit_price = stop
                    exit_reason = "STOP_LOSS"
                    break

                if candle["Low"] <= target:
                    exit_price = target
                    exit_reason = "TARGET"
                    break

        points = (
            exit_price - entry
            if signal["signal"] == "BUY CE"
            else entry - exit_price
        )

        results.append({
            "date": str(day),
            "strategy": signal["strategy"],
            "signal": signal["signal"],
            "entry": round(entry, 2),
            "exit": round(exit_price, 2),
            "points": round(points, 2),
            "exit_reason": exit_reason
        })

    wins = sum(1 for x in results if x["points"] > 0)
    losses = sum(1 for x in results if x["points"] <= 0)

    total_points = sum(x["points"] for x in results)

    return {
        "status": "success",
        "mode": "UNDERLYING_INDEX_BACKTEST",
        "days_tested": len(dates),
        "trades": len(results),
        "wins": wins,
        "losses": losses,
        "win_rate": round(
            wins / len(results) * 100, 2
        ) if results else 0,
        "total_nifty_points": round(total_points, 2),
        "results": results
    }


# =====================================
# PAPER TRADING
# =====================================

def paper_trade_scan():

    global PAPER_BOOK

    df = get_nifty_data()

    if df.empty:
        return {"status": "error", "reason": "No NIFTY data"}

    today = str(df.index[-1].date())

    if PAPER_BOOK["date"] != today:

        PAPER_BOOK = {
            "date": today,
            "trades": [],
            "position": None,
            "daily_points": 0.0
        }

    if len(PAPER_BOOK["trades"]) >= MAX_TRADES_PER_DAY:
        return {
            "status": "daily_trade_limit",
            "trades": PAPER_BOOK["trades"]
        }

    if PAPER_BOOK["position"] is not None:
        return {
            "status": "position_open",
            "position": PAPER_BOOK["position"]
        }

    if PAPER_BOOK["daily_points"] <= -20:
        return {
            "status": "risk_stop",
            "reason": "Paper loss safety threshold reached"
        }

    day_data = df[
        df.index.date == df.index[-1].date()
    ]

    signal = strategy_d(day_data)

    if signal is None:
        return {"status": "waiting_for_signal"}

    if any(
        t["entry_time"] == signal["entry_time"]
        for t in PAPER_BOOK["trades"]
    ):
        return {"status": "signal_already_processed"}

    PAPER_BOOK["position"] = {
        **signal,
        "mode": "PAPER_ONLY"
    }

    return {
        "status": "paper_entry",
        "position": PAPER_BOOK["position"],
        "message": "Virtual trade only. No broker order placed."
    }


# =====================================
# EXISTING MAIN.PY COMPATIBILITY
# =====================================

def scan_top5():

    result = scan_orb()

    return {
        "status": result.get("status", "no_trade"),
        "strategy": "ORB AI D",
        "market": {
            "direction": "ORB",
            "instrument": "NIFTY"
        },
        "stocks_scanned": 1,
        "valid_signals": 1 if result.get("status") == "paper_signal" else 0,
        "diagnostics": result,
        "top5": (
            [result["signal"]]
            if result.get("status") == "paper_signal"
            else []
        )
    }
