
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from datetime import datetime, timezone
import traceback

import angel_data

from ai_agent import (
    scan_top5,
    scan_orb,
    backtest_orb,
    paper_trade_scan
)


# ==========================================
# SMART MOMENTUM PRO V2.0
# ==========================================

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Momentum Scanner and ORB Trading System",
    version="2.0"
)


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

LIVE_TRADING = False
PAPER_TRADING = True

DAILY_MAX_LOSS = 500
TRADE_RISK = 200


# ==========================================
# STATIC FILES
# ==========================================

if STATIC_DIR.exists():

    app.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static"
    )


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "version": "2.0",
        "dashboard": "/dashboard",
        "message": "Trading AI Backend Ready"
    }


# ==========================================
# DASHBOARD
# ==========================================

@app.get("/dashboard")
def dashboard():

    file_path = STATIC_DIR / "index.html"

    if not file_path.exists():

        return JSONResponse(
            status_code=404,
            content={
                "status": "error",
                "message": "Dashboard HTML not found"
            }
        )

    return FileResponse(file_path)


# ==========================================
# MANIFEST
# ==========================================

@app.get("/manifest.webmanifest")
def manifest():

    file_path = STATIC_DIR / "manifest.webmanifest"

    if not file_path.exists():
        return {"error": "Manifest not found"}

    return FileResponse(
        file_path,
        media_type="application/manifest+json"
    )


# ==========================================
# SERVICE WORKER
# ==========================================

@app.get("/sw.js")
def service_worker():

    file_path = STATIC_DIR / "sw.js"

    if not file_path.exists():
        return {"error": "Service worker not found"}

    return FileResponse(
        file_path,
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache"
        }
    )


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "app": "SMART MOMENTUM PRO",
        "version": "2.0",
        "time": datetime.now(
            timezone.utc
        ).isoformat(),
        "live_trading": False,
        "paper_trading": True
    }


# ==========================================
# SIGNALS
# ==========================================

@app.get("/signals")
def signals():

    try:

        result = scan_top5()

        return result

    except Exception as e:

        return {
            "status": "error",
            "message": str(e)
        }


# ==========================================
# ANGEL ONE STATUS
# ==========================================

@app.get("/angel/status")
def angel_status_api():

    try:

        return angel_data.angel_status()

    except Exception as e:

        return {
            "status": "error",
            "message": str(e)
        }


# ==========================================
# ANGEL ONE LOGIN TEST
# ==========================================

@app.get("/angel/login-test")
def angel_login_test():

    try:

        result = angel_data.angel_login()

        return {
            "status": "success",
            "result": str(result)
        }

    except Exception as e:

        return {
            "status": "error",
            "message": str(e)
        }


# ==========================================
# ANGEL ONE DATA TEST
# ==========================================

@app.get("/angel/data-test")
def angel_data_test():

    results = {}

    watchlist = [
        ("RELIANCE", "CASH"),
        ("^NSEI", "NIFTY")
    ]

    for symbol, market in watchlist:

        try:

            data = angel_data.get_history(
                symbol,
                market
            )

            if data is None or data.empty:

                results[symbol] = {
                    "status": "no_data"
                }

            else:

                results[symbol] = {
                    "status": "success",
                    "candles_received": len(data),
                    "latest_candle": str(
                        data.iloc[-1].to_dict()
                    )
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


# ==========================================
# TOP 5 SCANNER
# ==========================================

@app.get("/scanner/top5")
def scanner_top5():

    try:

        return scan_top5()

    except Exception as e:

        return {
            "status": "error",
            "message": str(e)
        }


# ==========================================
# ORB STRATEGY SIGNAL
# ==========================================

@app.get("/orb-signal")
def orb_signal():

    try:

        return scan_orb()

    except Exception as e:

        return {
            "status": "error",
            "strategy": "ORB AI D",
            "message": str(e)
        }


# ==========================================
# ORB BACKTESTING
# ==========================================

@app.get("/backtest")
def run_backtest(days: int = 30):

    try:

        if days < 1 or days > 90:

            return JSONResponse(
                status_code=400,
                content={
                    "status": "error",
                    "message": "Days must be between 1 and 90"
                }
            )

        result = backtest_orb(days=days)

        return {
            "app": "SMART MOMENTUM PRO",
            "strategy": "ORB AI D",
            "mode": "BACKTEST",
            "live_trading": False,
            "result": result
        }

    except Exception as e:

        return {
            "status": "error",
            "message": str(e),
            "traceback": traceback.format_exc()
        }


# ==========================================
# PAPER TRADING
# ==========================================

@app.get("/paper")
def run_paper():

    try:

        result = paper_trade_scan()

        return {
            "app": "SMART MOMENTUM PRO",
            "mode": "PAPER TRADING",
            "live_trading": False,
            "trade_risk": TRADE_RISK,
            "daily_loss_limit": DAILY_MAX_LOSS,
            "result": result
        }

    except Exception as e:

        return {
            "status": "error",
            "message": str(e)
        }


# ==========================================
# VERSION
# ==========================================

@app.get("/version")
def version():

    return {
        "app": "SMART MOMENTUM PRO",
        "version": "2.0",
        "strategy": "ORB AI D",
        "trade_risk": 200,
        "daily_max_loss": 500,
        "max_trades": 2,
        "live_trading": False,
        "paper_trading": True
    }


# ==========================================
# API DOCUMENTATION
# ==========================================

@app.get("/api-info")
def api_info():

    return {
        "app": "SMART MOMENTUM PRO",
        "apis": [
            "/",
            "/dashboard",
            "/health",
            "/signals",
            "/angel/status",
            "/angel/login-test",
            "/angel/data-test",
            "/scanner/top5",
            "/orb-signal",
            "/backtest",
            "/paper",
            "/version",
            "/docs"
        ]
    }


# ==========================================
# END
# ==========================================
