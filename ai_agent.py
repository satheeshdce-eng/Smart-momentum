
from datetime import datetime
import pandas as pd

from angel_data import get_history, WATCHLIST


def get_market_direction():
    try:
        df = get_history("^NSEI", "NIFTY")

        if df is None or len(df) < 25:
            return {"direction": "NO DATA"}

        close = df["Close"]
        ema9 = close.ewm(span=9).mean().iloc[-1]
        ema21 = close.ewm(span=21).mean().iloc[-1]

        if close.iloc[-1] > ema9 > ema21:
            direction = "BULLISH"
        elif close.iloc[-1] < ema9 < ema21:
            direction = "BEARISH"
        else:
            direction = "SIDEWAYS"

        return {
            "direction": direction,
            "nifty_close": float(close.iloc[-1])
        }

    except Exception:
        return {"direction": "NO DATA"}


def scan_top5():

    market = get_market_direction()
    results = []

    if market["direction"] == "NO DATA":
        return {
            "status": "no_trade",
            "reason": "NIFTY data unavailable",
            "market": market,
            "top5": []
        }

    for symbol in WATCHLIST:

        try:
            df = get_history(symbol, "CASH")

            if df is None or len(df) < 25:
                continue

            df = df.dropna()

            close = df["Close"]
            volume = df["Volume"]

            latest_time = df.index[-1]
            now = datetime.now().astimezone()

            if latest_time.tzinfo is not None:
                now = now.astimezone(latest_time.tzinfo)

            age = (now - latest_time).total_seconds() / 60

            # Reject stale market data
            if age < -1 or age > 15:
                continue

            last = df.iloc[-1]

            # Reject invalid or zero-volume candles
            if last["Volume"] <= 0 or last["Close"] <= 0:
                continue

            ema9 = close.ewm(span=9).mean().iloc[-1]

            if len(df) < 4:
                continue

            momentum = (
                (close.iloc[-1] / close.iloc[-4]) - 1
            ) * 100

            avg_volume = volume.iloc[-21:-1].mean()

            if avg_volume <= 0:
                continue

            volume_ratio = last["Volume"] / avg_volume

            # Bullish momentum filter
            if momentum <= 0 or last["Close"] <= ema9:
                continue

            score = momentum * min(volume_ratio, 3)

            results.append({
                "symbol": symbol,
                "price": round(float(last["Close"]), 2),
                "momentum_percent": round(float(momentum), 2),
                "volume_ratio": round(float(volume_ratio), 2),
                "score": round(float(score), 2),
                "signal": "BUY WATCH"
            })

        except Exception:
            continue

    results.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    top5 = results[:5]

    if market["direction"] != "BULLISH":
        return {
            "status": "no_trade",
            "reason": "NIFTY is not bullish",
            "market": market,
            "top5": []
        }

    return {
        "status": "success" if top5 else "no_trade",
        "market": market,
        "stocks_scanned": len(WATCHLIST),
        "top5": top5
    }
