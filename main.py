
from fastapi import FastAPI
from datetime import datetime, timezone
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import angel_data
from ai_agent import scan_top5


app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent Backend",
    version="1.7"
)


# FILE PATHS
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

DASHBOARD_FILE = STATIC_DIR / "index.html"
MANIFEST_FILE = STATIC_DIR / "manifest.webmanifest"
SW_FILE = STATIC_DIR / "sw.js"


# STATIC FILES
# App icons and other static assets
app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static"
)


# HOME
@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "version": "1.7",
        "dashboard": "/dashboard",
        "message": "Trading AI Backend Ready"
    }


# MOBILE DASHBOARD
@app.get("/dashboard")
def dashboard():

    if not DASHBOARD_FILE.is_file():
        return {
            "status": "error",
            "message": "Dashboard file not found"
        }

    return FileResponse(
        path=str(DASHBOARD_FILE),
        media_type="text/html"
    )


# PWA MANIFEST
@app.get("/manifest.webmanifest")
def manifest():

    if not MANIFEST_FILE.is_file():
        return {
            "status": "error",
            "message": "Manifest file not found"
        }

    return FileResponse(
        path=str(MANIFEST_FILE),
        media_type="application/manifest+json"
    )


# PWA SERVICE WORKER
@app.get("/sw.js")
def service_worker():

    if not SW_FILE.is_file():
        return {
            "status": "error",
            "message": "Service worker file not found"
        }

    return FileResponse(
        path=str(SW_FILE),
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache"
        }
    )


# HEALTH CHECK
@app.get("/health")
def health():

    return {
        "status": "healthy",
        "time": datetime.now(timezone.utc).isoformat()
    }


# SIGNALS
@app.get("/signals")
def signals():

    return {
        "status": "paper_trading_ready",
        "message": "No real orders will be placed",
        "signals": []
    }


# ANGEL ONE STATUS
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


# ANGEL ONE LOGIN TEST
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


# ANGEL ONE DATA TEST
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

        except Exception as e:
            results[symbol] = {
                "status": "error",
                "message": str(e)
            }

    return {
        "test": "Angel One Market Data",
        "results": results
    }


# TOP 5 MOMENTUM SCANNER
@app.get("/scanner/top5")

def scanner_top5():

    try:
        result = scan_top5()

        if isinstance(result, dict):

            if isinstance(result.get("top5"), list):
                result["top5"] = result["top5"][:5]

        return result

    except Exception as e:

        return {
            "status": "error",
            "message": "Scanner temporarily unavailable",
            "detail": str(e)
        }
