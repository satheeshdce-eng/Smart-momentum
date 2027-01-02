
from fastapi import FastAPI, Query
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
# SMART MOMENTUM PRO V3.0
# MAIN API SERVER
# ==========================================

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="NSE Multi-Stock AI Momentum Scanner",
    version="3.0"
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

LIVE_TRADING = False
PAPER_TRADING = True

TRADE_RISK = 200
DAILY_MAX_LOSS = 500

WATCHLIST = angel_data.WATCHLIST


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
        "version": "3.0",
        "market": "NSE CASH + OPTIONS",
        "watchlist": len(WATCHLIST),
        "dashboard": "/dashboard",
        "live_trading": False,
        "paper_trading": True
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
                "message": "Dashboard index.html not found"
            }
        )

    return FileResponse(file_path)


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "app": "SMART MOMENTUM PRO",
        "version": "3.0",
        "time": datetime.now(
            timezone.utc
        ).isoformat(),
        "live_trading": False,
        "paper_trading": True
    }


# ==========================================
# VERSION
# ==========================================

@app.get("/version")
def version():

    return {
        "app": "SMART MOMENTUM PRO",
        "version": "3.0",
        "market": "BOTH",
        "stocks": len(WATCHLIST),
        "opening_range": "09:15-09:25",
        "trade_risk": TRADE_RISK,
        "daily_max_loss": DAILY_MAX_LOSS,
        "live_trading": False
    }


# ==========================================
# ANGEL ONE STATUS
# ==========================================

@app.get("/angel/status")
def angel_status_api():

    try:

        return angel_data.angel_status()

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# ANGEL ONE LOGIN TEST
# ==========================================

@app.get("/angel/login-test")
def angel_login_test():

    try:

        angel_data.angel_login()

        return {
            "status": "success",
            "message": "Angel One login successful"
        }

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# ANGEL ONE CONNECTION TEST
# ==========================================

@app.get("/angel/connection-test")
def angel_connection_test_api():

    try:

        result = angel_data.angel_connection_test()

        return {
            "app": "SMART MOMENTUM PRO",
            "test": "ANGEL ONE CONNECTION",
            "result": result
        }

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# ANGEL ONE NIFTY DATA TEST
# ==========================================

@app.get("/angel/data-test")
def angel_data_test():

    try:

        df = angel_data.get_nifty_history(days=5)

        return {
            "test": "NIFTY HISTORICAL DATA",
            "status": (
                "success" if not df.empty
                else "no_data"
            ),
            "candles_received": len(df),
            "latest_candle": (
                df.tail(1).reset_index().to_dict(
                    orient="records"
                )[0]
                if not df.empty else None
            )
        }

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# 50 STOCK WATCHLIST
# ==========================================

@app.get("/scanner/watchlist")
def scanner_watchlist():

    return {
        "status": "success",
        "total_stocks": len(WATCHLIST),
        "stocks": WATCHLIST
    }


# ==========================================
# SINGLE STOCK HISTORICAL DATA TEST
# ==========================================

@app.get("/scanner/stock-data/{symbol}")
def stock_data_test(symbol: str):

    try:

        df = angel_data.get_history(
            symbol,
            market="CASH",
            days=5
        )

        return {
            "symbol": symbol.upper(),
            "status": (
                "success" if not df.empty
                else "no_data"
            ),
            "candles_received": len(df),
            "latest_candle": (
                df.tail(1).reset_index().to_dict(
                    orient="records"
                )[0]
                if not df.empty else None
            )
        }

    except Exception as error:

        return {
            "status": "error",
            "symbol": symbol.upper(),
            "message": str(error)
        }


# ==========================================
# TOP 5 SCANNER
# ==========================================

@app.get("/scanner/top5")
def scanner_top5():

    try:

        return scan_top5()

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# GENERAL SIGNALS
# ==========================================

@app.get("/signals")
def signals():

    try:

        return scan_top5()

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# ORB SIGNAL
# ==========================================

@app.get("/orb-signal")
def orb_signal():

    try:

        return scan_orb()

    except Exception as error:

        return {
            "status": "error",
            "strategy": "ORB AI",
            "message": str(error)
        }


# ==========================================
# BACKTESTING
# ==========================================

@app.get("/backtest")
def run_backtest(
    days: int = Query(default=30, ge=1, le=90)
):

    try:

        result = backtest_orb(days=days)

        return {
            "app": "SMART MOMENTUM PRO",
            "version": "3.0",
            "mode": "BACKTEST",
            "days": days,
            "live_trading": False,
            "result": result
        }

    except Exception as error:

        return {
            "status": "error",
            "message": str(error),
            "traceback": traceback.format_exc()
        }


# ==========================================
# PAPER TRADING
# ==========================================

@app.get("/paper")
def paper_trading():

    try:

        result = paper_trade_scan()

        return {
            "app": "SMART MOMENTUM PRO",
            "mode": "PAPER TRADING",
            "live_trading": False,
            "trade_risk": TRADE_RISK,
            "daily_max_loss": DAILY_MAX_LOSS,
            "result": result
        }

    except Exception as error:

        return {
            "status": "error",
            "message": str(error)
        }


# ==========================================
# API INFORMATION
# ==========================================

@app.get("/api-info")
def api_info():

    return {
        "app": "SMART MOMENTUM PRO",
        "version": "3.0",
        "endpoints": [
            "/",
            "/dashboard",
            "/health",
            "/version",
            "/angel/status",
            "/angel/login-test",
            "/angel/connection-test",
            "/angel/data-test",
            "/scanner/watchlist",
            "/scanner/stock-data/RELIANCE",
            "/scanner/top5",
            "/signals",
            "/orb-signal",
            "/backtest?days=30",
            "/paper",
            "/docs"
        ]
    }


# ==========================================
# END OF MAIN.PY V3.0
# ==========================================
