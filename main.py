
from fastapi import FastAPI
from datetime import datetime, timezone
from pathlib import Path
from fastapi.responses import FileResponse

import angel_data
from ai_agent import scan_top5

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent Backend",
    version="1.5"
)

# Static dashboard location
BASE_DIR = Path(__file__).resolve().parent
DASHBOARD_FILE = BASE_DIR / "static" / "index.html"


# Home
@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "version": "1.5",
        "dashboard": "/dashboard",
        "message": "Trading AI Backend Ready"
    }


# Mobile Dashboard
@app.get("/dashboard")
def dashboard():
    if not DASHBOARD_FILE.is_file():
        return {
            "status": "error",
            "message": "Dashboard file not found",
            "expected_file": "static/index.html"
        }

    return FileResponse(
        path=str(DASHBOARD_FILE),
        media_type="text/html"
    )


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

    except Exception as e:
        return {
            "status": "error",
            "message": "Angel One status check failed",
            "detail": str(e)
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

    except Exception as e:
        return {
            "status": "login_failed",
            "message": "Check Angel One credentials and Railway logs",
            "detail": str(e)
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
                results[symbol] = {
                    "status": "no_data"
                }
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
