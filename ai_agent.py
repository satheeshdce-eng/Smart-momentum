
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

    if market["direction"] == "NO DATA":
        return {
            "status": "no_trade",
            "reason": "NIFTY data unavailable",
            "market": market,
            "top5": []
        }

    results = []

    for symbol in WATCHLIST:
        try:
            df = get_history(symbol, "CASH")

            if df is None or len(df) < 25:
                continue

            df = df.dropna()
            close = df["Close"]
            volume = df["Volume"]

            if len(df) < 25:
                continue

            latest_time = df.index[-1]
            now = datetime.now().astimezone()

            if latest_time.tzinfo is not None:
                now = now.astimezone(latest_time.tzinfo)

            age = (now - latest_time).total_seconds() / 60

            if age < -1 or age > 15:
                continue

            last = df.iloc[-1]

            if last["Volume"] <= 0 or last["Close"] <= 0:
                continue

            ema9 = close.ewm(span=9).mean().iloc[-1]
            ema21 = close.ewm(span=21).mean().iloc[-1]

            momentum = (
                (close.iloc[-1] / close.iloc[-4]) - 1
            ) * 100

            avg_volume = volume.iloc[-21:-1].mean()

            if avg_volume <= 0:
                continue

            volume_ratio = last["Volume"] / avg_volume

            if momentum > 0 and last["Close"] > ema9 > ema21:
                signal = "BUY WATCH"

            elif momentum < 0 and last["Close"] < ema9 < ema21:
                signal = "SELL WATCH"

            else:
                continue

            score = abs(momentum) * min(volume_ratio, 3)

            results.append({
                "symbol": symbol,
                "price": round(float(last["Close"]), 2),
                "momentum_percent": round(float(momentum), 2),
                "volume_ratio": round(float(volume_ratio), 2),
                "score": round(float(score), 2),
                "signal": signal
            })

        except Exception:
            continue

    results.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    return {
        "status": "success" if results else "no_trade",
        "market": market,
        "stocks_scanned": len(WATCHLIST),
        "top5": results[:5]
    }
