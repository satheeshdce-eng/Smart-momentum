
import os
import logging
import inspect
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# --------------------------------------------------
# LOGGING
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SMART_MOMENTUM_PRO")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DASHBOARD_FILE = STATIC_DIR / "index.html"

# --------------------------------------------------
# OPTIONAL MODULE IMPORTS
# --------------------------------------------------

try:
    import angel_data
    ANGEL_MODULE_READY = True
except Exception as exc:
    angel_data = None
    ANGEL_MODULE_READY = False
    logger.exception("Angel data import failed: %s", exc)

try:
    import ai_agent
    AI_MODULE_READY = True
except Exception as exc:
    ai_agent = None
    AI_MODULE_READY = False
    logger.exception("AI agent import failed: %s", exc)

try:
    import paper_trading
    PAPER_MODULE_READY = True
except Exception as exc:
    paper_trading = None
    PAPER_MODULE_READY = False
    logger.exception("Paper trading import failed: %s", exc)

# --------------------------------------------------
# APP CONFIGURATION
# --------------------------------------------------

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Momentum Scanner - Angel One SmartAPI",
    version="3.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------
# STATIC FILES
# --------------------------------------------------

if STATIC_DIR.exists():
    app.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static"
    )
else:
    logger.warning("Static directory not found: %s", STATIC_DIR)

# --------------------------------------------------
# SAFE MODULE FUNCTION CALL
# --------------------------------------------------

def module_function(module, names):
    if module is None:
        return None

    for name in names:
        func = getattr(module, name, None)
        if callable(func):
            return func

    return None


def safe_credentials_ready():
    if angel_data is None:
        return False

    value = getattr(angel_data, "credentials_ready", False)

    try:
        return bool(value() if callable(value) else value)
    except Exception:
        return False


def safe_angel_status():
    if angel_data is None:
        return {"status": "module_error"}

    func = module_function(
        angel_data,
        ["angel_status", "get_status"]
    )

    if func:
        try:
            return func()
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    return {
        "credentials_configured": safe_credentials_ready(),
        "session_active": False,
        "provider": "Angel One SmartAPI"
    }


def safe_scan():
    if ai_agent is None:
        raise HTTPException(
            status_code=503,
            detail="AI agent module unavailable"
        )

    func = module_function(
        ai_agent,
        ["scan_top5"]
    )

    if func is None:
        raise HTTPException(
            status_code=500,
            detail="scan_top5 function not found in ai_agent.py"
        )

    try:
        return func()
    except Exception as exc:
        logger.exception("Scanner error")
        raise HTTPException(status_code=500, detail=str(exc))


# --------------------------------------------------
# HOME
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "version": "3.0",
        "status": "running",
        "dashboard": "/dashboard",
        "scanner": "/scanner/top5",
        "paper_trading": "/paper",
        "live_trading": False
    }


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.get("/dashboard")
def dashboard():
    if not DASHBOARD_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="static/index.html not found"
        )

    return FileResponse(
        str(DASHBOARD_FILE),
        media_type="text/html"
    )


@app.get("/manifest.webmanifest")
def manifest():
    file = STATIC_DIR / "manifest.webmanifest"

    if not file.exists():
        raise HTTPException(status_code=404, detail="Manifest not found")

    return FileResponse(
        str(file),
        media_type="application/manifest+json"
    )


@app.get("/sw.js")
def service_worker():
    file = STATIC_DIR / "sw.js"

    if not file.exists():
        raise HTTPException(status_code=404, detail="Service worker not found")

    return FileResponse(
        str(file),
        media_type="application/javascript"
    )


# --------------------------------------------------
# HEALTH
# --------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "app": "SMART MOMENTUM PRO",
        "version": "3.0",
        "time": datetime.now(timezone.utc).isoformat(),
        "angel_module": ANGEL_MODULE_READY,
        "ai_module": AI_MODULE_READY,
        "paper_module": PAPER_MODULE_READY
    }


@app.get("/version")
def version():
    return {
        "app": "SMART MOMENTUM PRO",
        "version": "3.0"
    }


# --------------------------------------------------
# ANGEL ONE STATUS
# --------------------------------------------------

@app.get("/angel/status")
def angel_status():
    result = safe_angel_status()

    return {
        "provider": "Angel One SmartAPI",
        "credentials_configured": safe_credentials_ready(),
        "module_ready": ANGEL_MODULE_READY,
        "details": result
    }


# --------------------------------------------------
# ANGEL ONE LOGIN TEST
# --------------------------------------------------

@app.get("/angel/login-test")
def angel_login_test():
    if not ANGEL_MODULE_READY:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "reason": "angel_data module unavailable"}
        )

    if not safe_credentials_ready():
        return {
            "status": "error",
            "reason": "Angel One credentials are not configured"
        }

    login = module_function(
        angel_data,
        ["angel_login"]
    )

    if login is None:
        return {
            "status": "error",
            "reason": "angel_login function not found"
        }

    try:
        result = login(force=True)

        return {
            "status": "success",
            "provider": "Angel One SmartAPI",
            "result": result
        }

    except Exception as exc:
        logger.exception("Angel login failed")
        return {
            "status": "error",
            "reason": str(exc)
        }


@app.get("/angel/connection-test")
def angel_connection_test():
    return {
        "status": "diagnostic",
        "credentials_configured": safe_credentials_ready(),
        "angel_module_ready": ANGEL_MODULE_READY,
        "provider": "Angel One SmartAPI",
        "note": "Use /angel/login-test to test API login"
    }


# --------------------------------------------------
# ANGEL ONE MARKET DATA
# --------------------------------------------------

@app.get("/angel/data-test")
def angel_data_test():

    if not ANGEL_MODULE_READY:
        raise HTTPException(
            status_code=503,
            detail="Angel data module unavailable"
        )

    if not safe_credentials_ready():
        return {
            "status": "error",
            "reason": "Credentials not configured"
        }

    history = module_function(
        angel_data,
        ["get_history"]
    )

    if history is None:
        return {
            "status": "error",
            "reason": "get_history function not found"
        }

    results = {}

    for symbol in ["RELIANCE", "^NSEI"]:
        try:
            data = history(symbol)

            results[symbol] = {
                "status": "success",
                "data": data
            }

        except Exception as exc:
            results[symbol] = {
                "status": "error",
                "reason": str(exc)
            }

    return {
        "provider": "Angel One SmartAPI",
        "results": results
    }


# --------------------------------------------------
# WATCHLIST
# --------------------------------------------------

@app.get("/scanner/watchlist")
def watchlist():

    default_stocks = [
        "RELIANCE",
        "HDFCBANK",
        "ICICIBANK",
        "SBIN",
        "INFY",
        "TCS",
        "ITC",
        "LT",
        "AXISBANK",
        "KOTAKBANK"
    ]

    return {
        "status": "success",
        "total_stocks": len(default_stocks),
        "stocks": default_stocks
    }


# --------------------------------------------------
# STOCK DATA
# --------------------------------------------------

@app.get("/scanner/stock-data/{symbol}")
def stock_data(symbol: str):

    if not ANGEL_MODULE_READY:
        raise HTTPException(status_code=503, detail="Angel module unavailable")

    history = module_function(angel_data, ["get_history"])

    if history is None:
        raise HTTPException(status_code=500, detail="get_history unavailable")

    try:
        data = history(symbol.upper())

        return {
            "status": "success",
            "symbol": symbol.upper(),
            "data": data
        }

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# --------------------------------------------------
# TOP 5 MOMENTUM SCANNER
# --------------------------------------------------

@app.get("/scanner/top5")
def scanner_top5():

    result = safe_scan()

    return {
        "app": "SMART MOMENTUM PRO",
        "status": "success",
        "version": "3.0",
        "scan_time": datetime.now(timezone.utc).isoformat(),
        "result": result,
        "live_trading": False
    }


# --------------------------------------------------
# SIGNALS
# --------------------------------------------------

@app.get("/signals")
def signals():
    return safe_scan()


# --------------------------------------------------
# ORB SIGNAL
# --------------------------------------------------

@app.get("/orb-signal")
def orb_signal():

    func = module_function(
        ai_agent,
        ["scan_orb"]
    )

    if func is None:
        return {
            "status": "unavailable",
            "reason": "scan_orb not found in ai_agent.py"
        }

    try:
        return func()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# --------------------------------------------------
# BACKTEST
# --------------------------------------------------

@app.get("/backtest")
def backtest(days: int = Query(default=30, ge=1, le=365)):

    func = module_function(
        ai_agent,
        ["backtest_orb"]
    )

    if func is None:
        return {
            "status": "unavailable",
            "reason": "backtest_orb not found"
        }

    try:
        return func(days=days)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# --------------------------------------------------
# PAPER TRADING STATUS
# --------------------------------------------------

@app.get("/paper")
def paper_status():

    if not PAPER_MODULE_READY:
        return {
            "status": "unavailable",
            "paper_trading": True
        }

    func = module_function(
        paper_trading,
        ["get_status", "paper_status", "get_account"]
    )

    if func:
        try:
            return func()
        except Exception as exc:
            return {"status": "error", "reason": str(exc)}

    return {
        "status": "ready",
        "paper_trading": True,
        "live_trading": False
    }


@app.get("/paper/status")
def paper_status_alias():
    return paper_status()


# --------------------------------------------------
# PAPER TRADING BUY / SELL
# --------------------------------------------------

def paper_action(action, symbol, quantity, price):

    if not PAPER_MODULE_READY:
        raise HTTPException(
            status_code=503,
            detail="Paper trading module unavailable"
        )

    names = (
        ["buy", "paper_buy", "execute_buy"]
        if action == "BUY"
        else ["sell", "paper_sell", "execute_sell"]
    )

    func = module_function(paper_trading, names)

    if func is None:
        raise HTTPException(
            status_code=501,
            detail="Matching paper trading function not found. Check paper_trading.py"
        )

    try:
        return func(
            symbol=symbol,
            quantity=quantity,
            price=price
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/paper/buy")
def paper_buy(payload: dict):

    return paper_action(
        "BUY",
        str(payload.get("symbol", "")).upper(),
        int(payload.get("quantity", 1)),
        float(payload.get("price", 0))
    )


@app.post("/paper/sell")
def paper_sell(payload: dict):

    return paper_action(
        "SELL",
        str(payload.get("symbol", "")).upper(),
        int(payload.get("quantity", 1)),
        float(payload.get("price", 0))
    )


# --------------------------------------------------
# PAPER TRADES
# --------------------------------------------------

@app.get("/paper/trades")
def paper_trades():

    func = module_function(
        paper_trading,
        ["get_trades", "list_trades", "paper_trades"]
    )

    if func is None:
        return {"status": "unavailable", "trades": []}

    try:
        return func()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/paper/pnl")
def paper_pnl():

    func = module_function(
        paper_trading,
        ["get_pnl", "calculate_pnl", "paper_pnl"]
    )

    if func is None:
        return {"status": "unavailable", "pnl": 0}

    try:
        return func()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# --------------------------------------------------
# API INFORMATION
# --------------------------------------------------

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
            "/scanner/top5",
            "/signals",
            "/orb-signal",
            "/backtest",
            "/paper",
            "/paper/status",
            "/paper/buy",
            "/paper/sell",
            "/paper/trades",
            "/paper/pnl"
        ],
        "live_trading": False,
        "paper_trading": True
    }


# --------------------------------------------------
# STARTUP
# --------------------------------------------------

@app.on_event("startup")
async def startup_event():

    logger.info("SMART MOMENTUM PRO V3.0 starting...")

    if PAPER_MODULE_READY:
        init_func = getattr(paper_trading, "init_db", None)

        if callable(init_func):
            try:
                init_func()
                logger.info("Paper trading database initialized")
            except Exception:
                logger.exception("Paper trading database initialization failed")

    logger.info("Angel module ready: %s", ANGEL_MODULE_READY)
    logger.info("AI module ready: %s", AI_MODULE_READY)
    logger.info("SMART MOMENTUM PRO started successfully")
