
import os
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

import angel_data
import ai_agent


# ==========================================
# SMART MOMENTUM PRO V3.0
# ==========================================

APP_NAME = "SMART MOMENTUM PRO"
APP_VERSION = "3.0"

MAX_STOCKS = 50
RISK_PER_TRADE = 200
DAILY_LOSS_LIMIT = 500

PAPER_TRADING = True
LIVE_TRADING = False

BASE_DIR = Path(__file__).resolve().parent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SMART_MOMENTUM_PRO")


app = FastAPI(
    title=APP_NAME,
    description="NSE Multi Stock AI Momentum Scanner",
    version=APP_VERSION
)


# ==========================================
# COMMON RESPONSE
# ==========================================

def success(data):

    return {
        "status": "success",
        "app": APP_NAME,
        "version": APP_VERSION,
        "time": datetime.now(
            timezone.utc
        ).isoformat(),
        "data": data
    }


def safe_call(function_name, *args, **kwargs):

    function = getattr(
        ai_agent,
        function_name,
        None
    )

    if not callable(function):
        return {
            "status": "unavailable",
            "reason": function_name + " not implemented"
        }

    try:
        return function(*args, **kwargs)

    except Exception as exc:
        logger.exception(function_name)

        return {
            "status": "error",
            "reason": str(exc)
        }


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "status": "running",
        "dashboard": "/dashboard",
        "scanner": "/scanner/top5",
        "paper_trading": "/paper",
        "live_trading": False
    }


# ==========================================
# DASHBOARD
# ==========================================

@app.get("/dashboard")
def dashboard():

    candidates = [
        BASE_DIR / "dashboard.html",
        BASE_DIR / "static" / "index.html",
        BASE_DIR / "index.html"
    ]

    for file in candidates:

        if file.is_file():
            return FileResponse(file)

    return HTMLResponse("""
    <html>
    <head>
    <meta name="viewport"
    content="width=device-width, initial-scale=1">
    <title>SMART MOMENTUM PRO</title>
    </head>
    <body style="
    background:#080d18;
    color:#00e5a0;
    font-family:Arial;
    padding:25px;">

    <h1>SMART MOMENTUM PRO V3.0</h1>
    <h3>AI MULTI STOCK SCANNER</h3>
    <p>Backend is running.</p>
    <p>Paper Trading: ENABLED</p>
    <p>Live Trading: DISABLED</p>

    <a style="color:white"
    href="/scanner/top5">
    View Top 5 Scanner
    </a>

    </body>
    </html>
    """)


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "app": APP_NAME,
        "version": APP_VERSION,
        "paper_trading": PAPER_TRADING,
        "live_trading": LIVE_TRADING
    }


@app.get("/version")
def version():

    return {
        "app": APP_NAME,
        "version": APP_VERSION
    }


# ==========================================
# CONFIGURATION
# ==========================================

@app.get("/config")
def configuration():

    return {
        "market": "NSE CASH + OPTIONS",
        "stock_universe": MAX_STOCKS,
        "strategy": "9:15-9:25 ORB",
        "risk_per_trade": RISK_PER_TRADE,
        "daily_loss_limit": DAILY_LOSS_LIMIT,
        "paper_trading": PAPER_TRADING,
        "live_trading": LIVE_TRADING
    }


# ==========================================
# ANGEL ONE STATUS
# ==========================================

@app.get("/angel/status")
def angel_status():

    try:

        return angel_data.angel_status()

    except Exception as exc:

        return {
            "status": "error",
            "reason": str(exc)
        }


# ==========================================
# ANGEL ONE LOGIN TEST
# ==========================================

@app.get("/angel/login-test")
def angel_login_test():

    try:

        if not angel_data.credentials_ready():

            return {
                "status": "error",
                "reason": "Angel credentials missing"
            }

        angel_data.angel_login(force=True)

        return {
            "status": "success",
            "message": "Angel One login successful"
        }

    except Exception as exc:

        logger.exception("Angel login test")

        return {
            "status": "error",
            "reason": str(exc)
        }


# ==========================================
# ANGEL ONE CONNECTION TEST
# ==========================================

@app.get("/angel/connection-test")
def angel_connection_test():

    try:

        if not angel_data.credentials_ready():

            return {
                "status": "error",
                "credentials_configured": False
            }

        result = angel_data.angel_login(force=True)

        return {
            "status": "success",
            "provider": "Angel One SmartAPI",
            "login": "success"
        }

    except Exception as exc:

        return {
            "status": "error",
            "provider": "Angel One SmartAPI",
            "reason": str(exc)
        }


# ==========================================
# ANGEL ONE MARKET DATA TEST
# ==========================================

@app.get("/angel/data-test")
def angel_data_test():

    results = {}

    symbols = ["RELIANCE", "SBIN", "INFY"]

    for symbol in symbols:

        try:

            df = angel_data.get_history(
                symbol,
                market="CASH"
            )

            if df is None or df.empty:

                results[symbol] = {
                    "status": "no_data"
                }

            else:

                results[symbol] = {
                    "status": "success",
                    "candles": len(df),
                    "latest_close": float(
                        df["Close"].iloc[-1]
                    )
                }

        except Exception as exc:

            results[symbol] = {
                "status": "error",
                "reason": str(exc)
            }

    return {
        "test": "ANGEL ONE MARKET DATA",
        "results": results
    }


# ==========================================
# WATCHLIST
# ==========================================

@app.get("/scanner/watchlist")
def scanner_watchlist():

    watchlist = getattr(
        angel_data,
        "WATCHLIST",
        {}
    )

    return {
        "status": "success",
        "total_stocks": len(watchlist),
        "stocks": list(watchlist.keys())
    }


# ==========================================
# INDIVIDUAL STOCK DATA
# ==========================================

@app.get("/scanner/stock-data/{symbol}")
def stock_data(symbol: str):

    symbol = symbol.upper()

    try:

        df = angel_data.get_history(
            symbol,
            market="CASH"
        )

        if df is None or df.empty:

            return {
                "status": "no_data",
                "symbol": symbol
            }

        latest = df.iloc[-1]

        return {
            "status": "success",
            "symbol": symbol,
            "close": float(latest["Close"]),
            "high": float(latest["High"]),
            "low": float(latest["Low"]),
            "volume": float(latest["Volume"]),
            "candles": len(df)
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=str(exc)
        )


# ==========================================
# TOP 5 MOMENTUM SCANNER
# ==========================================

@app.get("/scanner/top5")
def scanner_top5():

    result = safe_call("scan_top5")

    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "strategy": "MULTI STOCK MOMENTUM",
        "market": "NSE CASH",
        "stocks_scanned": MAX_STOCKS,
        "risk_per_trade": RISK_PER_TRADE,
        "daily_loss_limit": DAILY_LOSS_LIMIT,
        "paper_trading": True,
        "result": result
    }


# ==========================================
# SIGNALS
# ==========================================

@app.get("/signals")
def signals():

    return safe_call("scan_top5")


# ==========================================
# ORB SIGNAL
# ==========================================

@app.get("/orb-signal")
def orb_signal():

    return {
        "strategy": "OPENING RANGE BREAKOUT",
        "opening_range": "09:15-09:25",
        "result": safe_call("scan_orb")
    }


# ==========================================
# BACKTEST
# ==========================================

@app.get("/backtest")
def backtest(
    days: int = Query(default=30, ge=1, le=365)
):

    result = safe_call(
        "backtest_orb",
        days=days
    )

    return {
        "app": APP_NAME,
        "strategy": "ORB",
        "backtest_days": days,
        "risk_per_trade": RISK_PER_TRADE,
        "daily_loss_limit": DAILY_LOSS_LIMIT,
        "result": result
    }


# ==========================================
# PAPER TRADING
# ==========================================

@app.get("/paper")
def paper_trading():

    result = safe_call("paper_trade_scan")

    return {
        "app": APP_NAME,
        "mode": "PAPER TRADING",
        "live_trading": False,
        "risk_per_trade": RISK_PER_TRADE,
        "daily_loss_limit": DAILY_LOSS_LIMIT,
        "result": result
    }


# ==========================================
# API INFORMATION
# ==========================================

@app.get("/api-info")
def api_info():

    return {
        "app": APP_NAME,
        "version": APP_VERSION,

        "endpoints": [
            "/",
            "/dashboard",
            "/health",
            "/version",
            "/config",
            "/angel/status",
            "/angel/login-test",
            "/angel/connection-test",
            "/angel/data-test",
            "/scanner/watchlist",
            "/scanner/top5",
            "/signals",
            "/orb-signal",
            "/backtest",
            "/paper"
        ]
    }
