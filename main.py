from fastapi import FastAPI
from datetime import datetime, timezone

import angel_data
from ai_agent import scan_top5

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent Backend",
    version="1.4"
)


# Home
@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "message": "Trading AI Backend Ready"
    }


# Health Check
@app.get("/health")
def health():
    return {
        "status": "healthy",
        "time": datetime.now(timezone.utc).isoformat()
    }


# Trading Signals
@app.get("/signals")
def signals():
    return {
        "status": "paper_trading_ready",
        "message": "No real orders will be placed",
        "signals": []
    }


# Angel One Status
@app.get("/angel/status")
def angel_api_status():
    try:
        return {
            "status": "diagnostic_complete",
            "module_loaded": True,
            "credentials_configured": angel_data.credentials_ready(),
            "angel_session": angel_data.angel_status()
        }

    except Exception:
        return {
            "status": "error",
            "message": "Angel One status check failed"
        }


# Angel One Login Test
@app.get("/angel/login-test")
def angel_login_test():
    try:
        angel_data.angel_login(force=True)

        return {
            "status": "login_success",
            "message": "Angel One login successful",
            "session_active": True
        }

    except Exception:
        return {
            "status": "login_failed",
            "message": "Check Angel One credentials and Railway logs"
        }


# Angel One Market Data Test
@app.get("/angel/data-test")
def angel_data_test():
    results = {}

    tests = [
        ("RELIANCE", "CASH"),
        ("^NSEI", "NIFTY")
    ]

    for symbol, market in tests:
        try:
            df = angel_data.get_history(symbol, market)

            if df is None or df.empty:
                results[symbol] = {"status": "no_data"}
                continue

            latest = df.iloc[-1]

            results[symbol] = {
                "status": "success",
                "candles_received": len(df),
                "latest_candle": {
                    "datetime": str(df.index[-1]),
                    "open": float(latest["Open"]),
                    "high": float(latest["High"]),
                    "low": float(latest["Low"]),
                    "close": float(latest["Close"]),
                    "volume": int(latest["Volume"])
                }
            }

        except Exception:
            results[symbol] = {
                "status": "error",
                "message": "Market data unavailable"
            }

    return {
        "test": "Angel One Market Data",
        "results": results
    }


# TOP 5 MOMENTUM SCANNER
@app.get("/scanner/top5")
def scanner_top5():
    try:
        return scan_top5()

    except Exception:
        return {
            "status": "error",
            "message": "Scanner temporarily unavailable"
        }
