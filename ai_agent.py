
import os
import logging
import math
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

import angel_data


# ==================================================
# SMART MOMENTUM PRO V3.0
# ==================================================

APP_NAME = "SMART MOMENTUM PRO"
VERSION = "3.0"

IST = ZoneInfo("Asia/Kolkata")

MAX_STOCKS = 50
TOP_N = 5

RISK_PER_TRADE = 200.0
DAILY_LOSS_LIMIT = 500.0

REWARD_RATIO = 1.5

ORB_START = time(9, 15)
ORB_END = time(9, 25)

MARKET_START = time(9, 15)
MARKET_END = time(15, 30)

PAPER_TRADING = True
LIVE_TRADING = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SMART_MOMENTUM_PRO")


# ==================================================
# NSE 50 SYMBOL UNIVERSE
# ==================================================

NSE50_SYMBOLS = [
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
    "HINDUNILVR",
    "BAJFINANCE",
    "BAJAJFINSV",
    "MARUTI",
    "M&M",
    "TATAMOTORS",
    "TATASTEEL",
    "NTPC",
    "POWERGRID",
    "ONGC",
    "COALINDIA",
    "WIPRO",
    "HCLTECH",
    "TECHM",
    "SUNPHARMA",
    "DRREDDY",
    "CIPLA",
    "APOLLOHOSP",
    "TITAN",
    "ASIANPAINT",
    "ULTRACEMCO",
    "GRASIM",
    "JSWSTEEL",
    "ADANIENT",
    "ADANIPORTS",
    "TRENT",
    "BEL",
    "HAL",
    "INDUSINDBK",
    "SBILIFE",
    "HDFCLIFE",
    "EICHERMOT",
    "HEROMOTOCO",
    "BAJAJ-AUTO",
    "NESTLEIND",
    "BRITANNIA",
    "SHRIRAMFIN",
    "JIOFIN",
    "ETERNAL"
]


# ==================================================
# EXTERNAL SOURCE CONFIGURATION
# ==================================================

def external_source_status():

    return {
        "nse_top_gainers": {
            "configured": bool(
                os.getenv("NSE_TOP_GAINERS_SYMBOLS")
            ),
            "source": "NSE_TOP_GAINERS_SYMBOLS"
        },

        "moneycontrol_trending": {
            "configured": bool(
                os.getenv("MONEYCONTROL_TRENDING_SYMBOLS")
            ),
            "source": "MONEYCONTROL_TRENDING_SYMBOLS"
        }
    }


def read_external_symbols(variable):

    raw = os.getenv(variable, "")

    return [
        item.strip().upper()
        for item in raw.split(",")
        if item.strip()
    ]


def get_stock_universe():

    angel_symbols = list(
        getattr(
            angel_data,
            "WATCHLIST",
            {}
        ).keys()
    )

    gainers = read_external_symbols(
        "NSE_TOP_GAINERS_SYMBOLS"
    )

    trending = read_external_symbols(
        "MONEYCONTROL_TRENDING_SYMBOLS"
    )

    combined = (
        NSE50_SYMBOLS
        + angel_symbols
        + gainers
        + trending
    )

    unique = list(dict.fromkeys(combined))

    # Only stocks with valid Angel One tokens
    # can be scanned in this version.

    supported = set(angel_symbols)

    available = [
        symbol
        for symbol in unique
        if symbol in supported
    ]

    return {
        "universe": unique[:MAX_STOCKS],
        "available": available[:MAX_STOCKS],
        "missing_tokens": [
            symbol
            for symbol in unique[:MAX_STOCKS]
            if symbol not in supported
        ]
    }


# ==================================================
# DATA NORMALIZATION
# ==================================================

def normalize_data(df):

    if df is None or df.empty:
        return None

    df = df.copy()

    required = [
        "Open",
        "High",
        "Low",
        "Close",
        "Volume"
    ]

    if not all(
        col in df.columns
        for col in required
    ):
        return None

    index = pd.to_datetime(df.index)

    if index.tz is None:
        index = index.tz_localize(IST)
    else:
        index = index.tz_convert(IST)

    df.index = index

    for col in required:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.dropna(subset=required)

    df = df.sort_index()

    df = df[
        (df["Close"] > 0)
        & (df["Volume"] >= 0)
    ]

    return df


# ==================================================
# FETCH STOCK DATA
# ==================================================

def fetch_stock_data(symbol):

    try:

        df = angel_data.get_history(
            symbol,
            market="CASH"
        )

        return normalize_data(df)

    except Exception as exc:

        logger.warning(
            "%s data error: %s",
            symbol,
            exc
        )

        return None


# ==================================================
# EMA AND MOMENTUM
# ==================================================

def add_indicators(df):

    df = df.copy()

    df["EMA9"] = (
        df["Close"].ewm(
            span=9,
            adjust=False
        ).mean()
    )

    df["EMA21"] = (
        df["Close"].ewm(
            span=21,
            adjust=False
        ).mean()
    )

    df["AVG_VOLUME"] = (
        df["Volume"].rolling(
            20,
            min_periods=5
        ).mean()
    )

    df["MOMENTUM"] = (
        df["Close"].pct_change(3) * 100
    )

    return df


# ==================================================
# OPENING RANGE BREAKOUT
# ==================================================

def calculate_orb(df, trading_date=None):

    if df is None or df.empty:
        return None

    if trading_date is None:
        trading_date = df.index[-1].date()

    day = df[
        df.index.date == trading_date
    ].copy()

    if day.empty:
        return None

    day["MarketTime"] = [
        x.time()
        for x in day.index
    ]

    opening = day[
        (day["MarketTime"] >= ORB_START)
        & (day["MarketTime"] < ORB_END)
    ]

    after_opening = day[
        (day["MarketTime"] >= ORB_END)
        & (day["MarketTime"] <= MARKET_END)
    ]

    # Two completed 5-minute candles required.
    if len(opening) < 2:
        return None

    if after_opening.empty:
        return None

    orb_high = float(
        opening["High"].max()
    )

    orb_low = float(
        opening["Low"].min()
    )

    orb_range = orb_high - orb_low

    if orb_range <= 0:
        return None

    return {
        "date": str(trading_date),
        "orb_high": orb_high,
        "orb_low": orb_low,
        "orb_range": orb_range,
        "opening_candles": len(opening),
        "after_opening": after_opening
    }


# ==================================================
# STOCK SIGNAL
# ==================================================

def analyse_stock(symbol, df):

    if df is None or len(df) < 25:
        return None

    df = add_indicators(df)

    latest = df.iloc[-1]

    today = df.index[-1].date()

    orb = calculate_orb(
        df,
        today
    )

    if orb is None:
        return None

    price = float(latest["Close"])

    ema9 = float(latest["EMA9"])
    ema21 = float(latest["EMA21"])

    momentum = float(
        latest["MOMENTUM"]
    )

    avg_volume = float(
        latest["AVG_VOLUME"]
    )

    volume = float(
        latest["Volume"]
    )

    if avg_volume <= 0:
        return None

    volume_ratio = volume / avg_volume

    if price > orb["orb_high"]:

        direction = "BUY"

        entry = price

        stop_loss = orb["orb_low"]

    elif price < orb["orb_low"]:

        direction = "SELL"

        entry = price

        stop_loss = orb["orb_high"]

    else:

        return None

    if direction == "BUY":

        if ema9 <= ema21:
            return None

        if momentum <= 0:
            return None

    else:

        if ema9 >= ema21:
            return None

        if momentum >= 0:
            return None

    if volume_ratio < 1.2:
        return None

    risk_points = abs(
        entry - stop_loss
    )

    if risk_points <= 0:
        return None

    quantity = math.floor(
        RISK_PER_TRADE / risk_points
    )

    if quantity < 1:
        return None

    actual_risk = (
        risk_points * quantity
    )

    target = (
        entry + REWARD_RATIO * risk_points
        if direction == "BUY"
        else entry - REWARD_RATIO * risk_points
    )

    # Momentum and volume ranking
    score = (
        abs(momentum) * 2
        + min(volume_ratio, 5) * 5
        + min(abs((entry - stop_loss) / entry) * 100, 5)
    )

    return {
        "symbol": symbol,
        "direction": direction,
        "entry": round(entry, 2),
        "stop_loss": round(stop_loss, 2),
        "target": round(target, 2),
        "quantity": quantity,
        "risk_amount": round(actual_risk, 2),
        "momentum_percent": round(momentum, 2),
        "volume_ratio": round(volume_ratio, 2),
        "ema9": round(ema9, 2),
        "ema21": round(ema21, 2),
        "orb_high": round(orb["orb_high"], 2),
        "orb_low": round(orb["orb_low"], 2),
        "score": round(score, 2),
        "signal": "ORB BREAKOUT"
    }


# ==================================================
# MULTI STOCK SCANNER
# ==================================================

def scan_orb():

    universe = get_stock_universe()

    results = []

    errors = []

    for symbol in universe["available"]:

        df = fetch_stock_data(symbol)

        if df is None:

            errors.append(symbol)

            continue

        try:

            signal = analyse_stock(
                symbol,
                df
            )

            if signal:
                results.append(signal)

        except Exception as exc:

            logger.exception(
                "Analysis failed: %s",
                symbol
            )

            errors.append(symbol)

    results.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    return {
        "strategy": "09:15-09:25 ORB",
        "stocks_requested": len(universe["universe"]),
        "stocks_with_tokens": len(universe["available"]),
        "stocks_scanned": (
            len(universe["available"]) - len(errors)
        ),
        "missing_tokens": universe["missing_tokens"],
        "data_errors": errors,
        "external_sources": external_source_status(),
        "signals_found": len(results),
        "top5": results[:TOP_N],
        "all_signals": results,
        "paper_trading": True
    }


def scan_top5():

    result = scan_orb()

    return {
        "status": (
            "success"
            if result["signals_found"] > 0
            else "no_trade"
        ),
        "market": "NSE CASH",
        "stocks_scanned": result["stocks_scanned"],
        "top5": result["top5"],
        "external_sources": result["external_sources"],
        "missing_tokens": result["missing_tokens"],
        "message": (
            "Top 5 momentum stocks ranked"
            if result["top5"]
            else "No confirmed ORB breakout"
        )
    }


# ==================================================
# BACKTESTING ENGINE
# ==================================================

def simulate_day(symbol, df, trading_date):

    orb = calculate_orb(
        df,
        trading_date
    )

    if orb is None:
        return None

    candles = orb["after_opening"]

    entry_signal = None

    for timestamp, candle in candles.iterrows():

        price = float(candle["Close"])

        if price > orb["orb_high"]:

            entry_signal = {
                "direction": "BUY",
                "entry": price,
                "stop": orb["orb_low"]
            }

            break

        if price < orb["orb_low"]:

            entry_signal = {
                "direction": "SELL",
                "entry": price,
                "stop": orb["orb_high"]
            }

            break

    if entry_signal is None:
        return None

    direction = entry_signal["direction"]

    entry = entry_signal["entry"]

    stop = entry_signal["stop"]

    risk_points = abs(entry - stop)

    if risk_points <= 0:
        return None

    quantity = math.floor(
        RISK_PER_TRADE / risk_points
    )

    if quantity < 1:
        return None

    target = (
        entry + risk_points * REWARD_RATIO
        if direction == "BUY"
        else entry - risk_points * REWARD_RATIO
    )

    pnl = 0.0

    exit_price = float(
        candles.iloc[-1]["Close"]
    )

    exit_reason = "MARKET_CLOSE"

    for _, candle in candles.iterrows():

        high = float(candle["High"])
        low = float(candle["Low"])

        if direction == "BUY":

            # Conservative: if both hit in one candle,
            # assume stop loss occurred first.
            if low <= stop:

                exit_price = stop
                exit_reason = "STOP_LOSS"
                break

            if high >= target:

                exit_price = target
                exit_reason = "TARGET"
                break

        else:

            if high >= stop:

                exit_price = stop
                exit_reason = "STOP_LOSS"
                break

            if low <= target:

                exit_price = target
                exit_reason = "TARGET"
                break

    if direction == "BUY":

        pnl = (
            exit_price - entry
        ) * quantity

    else:

        pnl = (
            entry - exit_price
        ) * quantity

    return {
        "symbol": symbol,
        "date": str(trading_date),
        "direction": direction,
        "entry": round(entry, 2),
        "exit": round(exit_price, 2),
        "quantity": quantity,
        "pnl": round(pnl, 2),
        "exit_reason": exit_reason
    }


def backtest_orb(days=30):

    universe = get_stock_universe()

    trades = []

    errors = []

    cutoff = (
        datetime.now(IST).date()
        - timedelta(days=days)
    )

    for symbol in universe["available"]:

        df = fetch_stock_data(symbol)

        if df is None:
            errors.append(symbol)
            continue

        dates = sorted(set(
            date
            for date in df.index.date
            if date >= cutoff
        ))

        for trading_date in dates:

            try:

                trade = simulate_day(
                    symbol,
                    df,
                    trading_date
                )

                if trade:
                    trades.append(trade)

            except Exception as exc:

                logger.warning(
                    "Backtest error %s: %s",
                    symbol,
                    exc
                )

    trades.sort(
        key=lambda x: (
            x["date"],
            x["symbol"]
        )
    )

    total = len(trades)

    wins = [
        t for t in trades
        if t["pnl"] > 0
    ]

    losses = [
        t for t in trades
        if t["pnl"] < 0
    ]

    net_profit = sum(
        t["pnl"]
        for t in trades
    )

    win_rate = (
        len(wins) / total * 100
        if total else 0
    )

    gross_profit = sum(
        t["pnl"]
        for t in wins
    )

    gross_loss = abs(sum(
        t["pnl"]
        for t in losses
    ))

    profit_factor = (
        gross_profit / gross_loss
        if gross_loss > 0
        else None
    )

    return {
        "strategy": "ORB 09:15-09:25",
        "requested_days": days,
        "actual_data_days": len(set(
            t["date"] for t in trades
        )),
        "total_trades": total,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate_percent": round(win_rate, 2),
        "net_profit": round(net_profit, 2),
        "profit_factor": (
            round(profit_factor, 2)
            if profit_factor is not None
            else None
        ),
        "trades": trades,
        "data_errors": errors,
        "paper_only": True
    }


# ==================================================
# PAPER TRADING
# ==================================================

def paper_trade_scan():

    result = scan_orb()

    signals = result["top5"]

    orders = []

    for signal in signals:

        orders.append({
            "symbol": signal["symbol"],
            "side": signal["direction"],
            "entry": signal["entry"],
            "stop_loss": signal["stop_loss"],
            "target": signal["target"],
            "quantity": signal["quantity"],
            "risk": signal["risk_amount"],
            "mode": "SIMULATED",
            "order_placed": False
        })

    return {
        "mode": "PAPER TRADING",
        "live_trading": False,
        "daily_loss_limit": DAILY_LOSS_LIMIT,
        "risk_per_trade": RISK_PER_TRADE,
        "simulated_orders": orders,
        "orders_count": len(orders),
        "note": (
            "Signals only. No broker orders are placed. "
            "Daily P&L persistence and loss lock "
            "require the next paper ledger integration."
        )
    }


# ==================================================
# MODULE STATUS
# ==================================================

def agent_status():

    universe = get_stock_universe()

    return {
        "app": APP_NAME,
        "version": VERSION,
        "universe_size": len(universe["universe"]),
        "supported_stocks": len(universe["available"]),
        "risk_per_trade": RISK_PER_TRADE,
        "daily_loss_limit": DAILY_LOSS_LIMIT,
        "paper_trading": PAPER_TRADING,
        "live_trading": LIVE_TRADING,
        "external_sources": external_source_status()
    }
