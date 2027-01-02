
import os
import math
from datetime import datetime, time
from threading import Lock

import pandas as pd
import angel_data


# ==========================================
# SMART MOMENTUM PRO V3.0
# ==========================================

APP_NAME = "SMART MOMENTUM PRO"
VERSION = "3.0"

RISK_PER_TRADE = 200.0
DAILY_LOSS_LIMIT = 500.0
MAX_OPEN_TRADES = 2
MAX_DAILY_TRADES = 5
TOP_N = 5

LIVE_TRADING = False
PAPER_TRADING = True

ORB_START = time(9, 15)
ORB_END = time(9, 25)

EMA_FAST = 9
EMA_SLOW = 21

MIN_VOLUME_RATIO = 1.2


# ==========================================
# PAPER TRADING STORAGE
# ==========================================

_paper_lock = Lock()

_paper = {
    "date": str(datetime.now().date()),
    "trades": [],
    "daily_pnl": 0.0
}


def reset_paper_if_new_day():

    today = str(datetime.now().date())

    with _paper_lock:
        if _paper["date"] != today:
            _paper["date"] = today
            _paper["trades"] = []
            _paper["daily_pnl"] = 0.0


# ==========================================
# STOCK UNIVERSE
# ==========================================

def get_stock_universe():

    # Angel One token mapping is the authoritative
    # source for stocks that can currently be scanned.

    available = list(angel_data.WATCHLIST.keys())

    gainers = os.getenv(
        "NSE_TOP_GAINERS_SYMBOLS", ""
    )

    trending = os.getenv(
        "MONEYCONTROL_TRENDING_SYMBOLS", ""
    )

    candidates = []

    for source in [gainers, trending]:

        for symbol in source.split(","):

            symbol = symbol.strip().upper()

            if symbol and symbol not in candidates:
                candidates.append(symbol)

    # Only symbols with valid Angel One tokens
    # can be fetched by the current angel_data.py.

    selected = []

    for symbol in candidates + available:

        if symbol in available and symbol not in selected:
            selected.append(symbol)

    return selected


# ==========================================
# INDICATORS
# ==========================================

def add_indicators(df):

    df = df.copy()

    df["EMA9"] = df["Close"].ewm(
        span=EMA_FAST,
        adjust=False
    ).mean()

    df["EMA21"] = df["Close"].ewm(
        span=EMA_SLOW,
        adjust=False
    ).mean()

    df["AVG_VOLUME"] = (
        df["Volume"].rolling(20).mean()
    )

    df["VOLUME_RATIO"] = (
        df["Volume"] /
        df["AVG_VOLUME"].replace(0, float("nan"))
    )

    df["ATR"] = (
        df["High"] - df["Low"]
    ).rolling(14).mean()

    df["VWAP"] = (
        (
            (df["High"] + df["Low"] + df["Close"]) / 3
        ) * df["Volume"]
    ).cumsum() / df["Volume"].cumsum().replace(
        0, float("nan")
    )

    return df


# ==========================================
# OPENING RANGE BREAKOUT
# ==========================================

def calculate_orb(df):

    df = df.copy()

    if df.empty:
        return None

    current_date = df.index[-1].date()

    day = df[df.index.date == current_date]

    morning = day[
        (day.index.time >= ORB_START) &
        (day.index.time < ORB_END)
    ]

    if len(morning) < 2:
        return None

    return {
        "high": float(morning["High"].max()),
        "low": float(morning["Low"].min()),
        "date": str(current_date)
    }


# ==========================================
# SIGNAL GENERATION
# ==========================================

def analyse_stock(symbol):

    try:

        df = angel_data.get_history(
            symbol,
            market="CASH"
        )

        if df is None or len(df) < 30:
            return None

        df = add_indicators(df)

        orb = calculate_orb(df)

        if orb is None:
            return None

        current = df.iloc[-1]

        price = float(current["Close"])
        ema9 = float(current["EMA9"])
        ema21 = float(current["EMA21"])
        vwap = float(current["VWAP"])

        volume_ratio = current["VOLUME_RATIO"]

        if pd.isna(volume_ratio):
            return None

        volume_ratio = float(volume_ratio)

        atr = float(current["ATR"])

        if not math.isfinite(atr) or atr <= 0:
            return None

        candle_time = df.index[-1].time()

        if candle_time < ORB_END:
            return None

        if candle_time > time(15, 25):
            return None

        if price <= orb["high"]:
            return None

        if ema9 <= ema21:
            return None

        if price <= vwap:
            return None

        if volume_ratio < MIN_VOLUME_RATIO:
            return None

        # Risk-based stop distance.
        stop_distance = max(
            atr,
            price * 0.002
        )

        stop_loss = price - stop_distance

        target = price + (stop_distance * 2)

        quantity = int(
            RISK_PER_TRADE / stop_distance
        )

        if quantity < 1:
            return None

        actual_risk = quantity * stop_distance

        if actual_risk > RISK_PER_TRADE:
            return None

        momentum = (
            ((price - ema21) / ema21) * 100
        )

        score = (
            momentum * 10
            + min(volume_ratio, 5) * 5
            + min((price - orb["high"]) / orb["high"] * 100, 5) * 10
        )

        return {

            "symbol": symbol,

            "signal": "BUY",

            "price": round(price, 2),

            "orb_high": round(orb["high"], 2),

            "orb_low": round(orb["low"], 2),

            "ema9": round(ema9, 2),

            "ema21": round(ema21, 2),

            "vwap": round(vwap, 2),

            "volume_ratio": round(volume_ratio, 2),

            "atr": round(atr, 2),

            "stop_loss": round(stop_loss, 2),

            "target": round(target, 2),

            "quantity": quantity,

            "risk": round(actual_risk, 2),

            "score": round(score, 2),

            "mode": "PAPER"

        }

    except Exception as exc:

        return {
            "symbol": symbol,
            "signal": "ERROR",
            "reason": str(exc)[:200]
        }


# ==========================================
# TOP 5 SCANNER
# ==========================================

def scan_top5():

    reset_paper_if_new_day()

    universe = get_stock_universe()

    results = []

    errors = []

    for symbol in universe:

        result = analyse_stock(symbol)

        if result is None:
            continue

        if result.get("signal") == "BUY":
            results.append(result)

        elif result.get("signal") == "ERROR":
            errors.append(result)

    results.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    return {

        "status": "success",

        "app": APP_NAME,

        "version": VERSION,

        "strategy": "ORB 9:15-9:25",

        "market": "NSE CASH",

        "universe_available": len(universe),

        "stocks_scanned": len(universe),

        "signals_found": len(results),

        "top5": results[:TOP_N],

        "errors": errors[:5],

        "live_trading": False,

        "paper_trading": True,

        "risk_per_trade": RISK_PER_TRADE,

        "daily_loss_limit": DAILY_LOSS_LIMIT

    }


# ==========================================
# PAPER TRADE
# ==========================================

def paper_trade_scan():

    reset_paper_if_new_day()

    scan = scan_top5()

    with _paper_lock:

        if _paper["daily_pnl"] <= -DAILY_LOSS_LIMIT:

            return {
                "status": "blocked",
                "reason": "Daily loss limit reached",
                "daily_pnl": _paper["daily_pnl"]
            }

        open_trades = [
            t for t in _paper["trades"]
            if t["status"] == "OPEN"
        ]

        if len(open_trades) >= MAX_OPEN_TRADES:

            return {
                "status": "blocked",
                "reason": "Maximum open trades reached"
            }

        if len(_paper["trades"]) >= MAX_DAILY_TRADES:

            return {
                "status": "blocked",
                "reason": "Maximum daily trades reached"
            }

        added = []

        for signal in scan["top5"]:

            if len(open_trades) >= MAX_OPEN_TRADES:
                break

            if len(_paper["trades"]) >= MAX_DAILY_TRADES:
                break

            if any(
                t["symbol"] == signal["symbol"]
                and t["status"] == "OPEN"
                for t in _paper["trades"]
            ):
                continue

            trade = {

                "symbol": signal["symbol"],

                "entry": signal["price"],

                "stop_loss": signal["stop_loss"],

                "target": signal["target"],

                "quantity": signal["quantity"],

                "risk": signal["risk"],

                "status": "OPEN",

                "entry_time": datetime.now().isoformat(),

                "pnl": 0.0

            }

            _paper["trades"].append(trade)

            open_trades.append(trade)

            added.append(trade.copy())

        return {

            "status": "success",

            "paper_trades_added": added,

            "open_trades": len(open_trades),

            "daily_pnl": _paper["daily_pnl"],

            "live_trading": False

        }


# ==========================================
# PAPER TRADE EXIT
# ==========================================

def close_paper_trade(symbol, exit_price):

    reset_paper_if_new_day()

    with _paper_lock:

        for trade in _paper["trades"]:

            if (
                trade["symbol"] == symbol.upper()
                and trade["status"] == "OPEN"
            ):

                pnl = (
                    float(exit_price) - trade["entry"]
                ) * trade["quantity"]

                if _paper["daily_pnl"] + pnl < -DAILY_LOSS_LIMIT:
                    return {
                        "status": "blocked",
                        "reason": "Daily loss limit protection"
                    }

                trade["exit"] = float(exit_price)

                trade["pnl"] = round(pnl, 2)

                trade["status"] = "CLOSED"

                trade["exit_time"] = datetime.now().isoformat()

                _paper["daily_pnl"] += pnl

                return {
                    "status": "success",
                    "trade": trade.copy(),
                    "daily_pnl": round(_paper["daily_pnl"], 2)
                }

        return {
            "status": "not_found",
            "symbol": symbol
        }


# ==========================================
# PAPER STATUS
# ==========================================

def paper_status():

    reset_paper_if_new_day()

    with _paper_lock:

        return {
            "date": _paper["date"],
            "trades": list(_paper["trades"]),
            "daily_pnl": round(_paper["daily_pnl"], 2),
            "daily_loss_limit": DAILY_LOSS_LIMIT,
            "risk_per_trade": RISK_PER_TRADE,
            "live_trading": False
        }


# ==========================================
# ORB BACKTEST
# ==========================================

def backtest_orb(symbol):

    try:

        df = angel_data.get_history(
            symbol,
            market="CASH"
        )

        if df is None or len(df) < 30:
            return {
                "status": "error",
                "reason": "Insufficient candle data"
            }

        df = add_indicators(df)

        trades = []

        for date in sorted(set(df.index.date)):

            day = df[
                df.index.date == date
            ]

            morning = day[
                (day.index.time >= ORB_START) &
                (day.index.time < ORB_END)
            ]

            if len(morning) < 2:
                continue

            orb_high = float(morning["High"].max())

            orb_low = float(morning["Low"].min())

            after = day[
                day.index.time >= ORB_END
            ]

            for _, candle in after.iterrows():

                price = float(candle["Close"])

                if (
                    price > orb_high
                    and candle["EMA9"] > candle["EMA21"]
                    and candle["Close"] > candle["VWAP"]
                    and candle["VOLUME_RATIO"] >= MIN_VOLUME_RATIO
                ):

                    atr = float(candle["ATR"])

                    if not math.isfinite(atr) or atr <= 0:
                        break

                    distance = max(
                        atr,
                        price * 0.002
                    )

                    quantity = int(
                        RISK_PER_TRADE / distance
                    )

                    if quantity < 1:
                        break

                    entry = price

                    sl = entry - distance

                    target = entry + distance * 2

                    # Next candles only; avoid using
                    # the entry candle for exit.
                    future = after[
                        after.index > candle.name
                    ]

                    exit_price = None
                    outcome = "OPEN"

                    for _, future_candle in future.iterrows():

                        if future_candle["Low"] <= sl:

                            exit_price = sl
                            outcome = "STOP_LOSS"
                            break

                        if future_candle["High"] >= target:

                            exit_price = target
                            outcome = "TARGET"
                            break

                    if exit_price is None:

                        if len(future):

                            exit_price = float(
                                future.iloc[-1]["Close"]
                            )

                            outcome = "DAY_END"

                        else:

                            exit_price = entry
                            outcome = "NO_FOLLOWUP"

                    pnl = (
                        exit_price - entry
                    ) * quantity

                    trades.append({

                        "date": str(date),

                        "entry": round(entry, 2),

                        "exit": round(exit_price, 2),

                        "quantity": quantity,

                        "pnl": round(pnl, 2),

                        "outcome": outcome

                    })

                    # One trade per stock per day.
                    break

        total = len(trades)

        wins = sum(
            1 for t in trades if t["pnl"] > 0
        )

        total_pnl = sum(
            t["pnl"] for t in trades
        )

        return {

            "status": "success",

            "symbol": symbol,

            "total_trades": total,

            "winning_trades": wins,

            "losing_trades": total - wins,

            "win_rate": round(
                wins / total * 100, 2
            ) if total else 0,

            "net_pnl": round(total_pnl, 2),

            "trades": trades

        }

    except Exception as exc:

        return {
            "status": "error",
            "symbol": symbol,
            "reason": str(exc)[:200]
        }


# ==========================================
# BACKTEST ALL AVAILABLE STOCKS
# ==========================================

def backtest_all():

    universe = get_stock_universe()

    results = []

    for symbol in universe:

        result = backtest_orb(symbol)

        if result.get("status") == "success":
            results.append(result)

    results.sort(
        key=lambda x: x["net_pnl"],
        reverse=True
    )

    return {

        "status": "success",

        "stocks_tested": len(results),

        "results": results,

        "live_trading": False

    }
