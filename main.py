
import logging
import traceback
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse

import angel_data

# =====================================================
# SMART MOMENTUM PRO - MAIN SERVER
# VERSION 3.1
# =====================================================

APP_NAME = "SMART MOMENTUM PRO"
VERSION = "3.1"

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(APP_NAME)


# =====================================================
# OPTIONAL MODULES
# =====================================================

try:
    import ai_agent
    AI_MODULE_READY = True
    AI_IMPORT_ERROR = None
except Exception as exc:
    ai_agent = None
    AI_MODULE_READY = False
    AI_IMPORT_ERROR = str(exc)


# =====================================================
# FASTAPI APP
# =====================================================

app = FastAPI(
    title=APP_NAME,
    description="AI Momentum Scanner and Angel One Trading Platform",
    version=VERSION
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# =====================================================
# STATIC FILES
# =====================================================

if STATIC_DIR.exists():
    app.mount(
        "/static",
        __import__("fastapi").staticfiles.StaticFiles(
            directory=str(STATIC_DIR)
        ),
        name="static"
    )


# =====================================================
# SAFE FUNCTION CALL
# =====================================================

def safe_call(module, function_name, *args, **kwargs):

    try:
        function = getattr(module, function_name, None)

        if not callable(function):
            return {
                "status": "error",
                "message": (
                    f"Function {function_name} not available"
                )
            }

        result = function(*args, **kwargs)

        return result

    except Exception as exc:
        logger.exception(
            "Function failed: %s",
            function_name
        )

        return {
            "status": "error",
            "message": str(exc)
        }


# =====================================================
# HOME
# =====================================================

@app.get("/")
def home():

    return {
        "app": APP_NAME,
        "version": VERSION,
        "status": "running",
        "dashboard": "/dashboard",
        "scanner": "/scanner/top5",
        "angel_status": "/angel/status",
        "angel_login": "/angel/login-test",
        "angel_data": "/angel/data-test",
        "paper_trading": "/paper",
        "live_trading": False,
        "paper_trading_enabled": True
    }


# =====================================================
# HEALTH CHECK
# =====================================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "app": APP_NAME,
        "version": VERSION,
        "time": datetime.now(
            timezone.utc
        ).isoformat(),
        "ai_module": AI_MODULE_READY,
        "angel_module": True
    }


# =====================================================
# DEBUG VERSION
# =====================================================

@app.get("/debug/version")
def debug_version():

    return {
        "app": APP_NAME,
        "version": VERSION,
        "main_file": "main.py",
        "angel_module_ready": True,
        "ai_module_ready": AI_MODULE_READY,
        "ai_import_error": AI_IMPORT_ERROR,
        "angel_credentials_function": callable(
            getattr(angel_data, "credentials_ready", None)
        ),
        "angel_status_function": callable(
            getattr(angel_data, "connection_status", None)
        )
    }


# =====================================================
# ANGEL ONE STATUS
# =====================================================

@app.get("/angel/status")
def angel_status():

    try:

        credentials_function = getattr(
            angel_data,
            "credentials_ready",
            None
        )

        status_function = getattr(
            angel_data,
            "connection_status",
            None
        )

        if callable(credentials_function):
            credentials = bool(credentials_function())
        else:
            credentials = False

        if callable(status_function):
            result = status_function()
        else:
            result = {}

        return {
            "app": APP_NAME,
            "provider": "Angel One SmartAPI",
            "status": "success",
            "credentials_configured": credentials,
            "session_active": result.get(
                "session_active", False
            ),
            "endpoint": result.get("endpoint"),
            "last_error": result.get("last_error"),
            "live_trading": False,
            "paper_trading": True
        }

    except Exception as exc:

        logger.exception("Angel status error")

        return {
            "status": "error",
            "message": str(exc)
        }


# =====================================================
# ANGEL ONE LOGIN TEST
# =====================================================

@app.get("/angel/login-test")
def angel_login_test():

    try:

        function = getattr(
            angel_data,
            "test_connection",
            None
        )

        if callable(function):
            result = function()
        else:
            result = {
                "status": "error",
                "message": "test_connection unavailable"
            }

        return {
            "app": APP_NAME,
            "test": "ANGEL ONE CONNECTION",
            "result": result,
            "live_trading": False,
            "paper_trading": True
        }

    except Exception as exc:

        logger.exception("Angel login test failed")

        return {
            "status": "error",
            "reason": str(exc)
        }


# =====================================================
# ANGEL ONE PROFILE TEST
# =====================================================

@app.get("/angel/profile")
def angel_profile():

    return safe_call(
        angel_data,
        "get_profile"
    )


# =====================================================
# ANGEL ONE MARKET DATA TEST
# =====================================================

@app.get("/angel/data-test")
def angel_data_test():

    try:

        function = getattr(
            angel_data,
            "get_nifty_data",
            None
        )

        if not callable(function):
            return {
                "status": "error",
                "message": "get_nifty_data unavailable"
            }

        df = function(
            interval="FIVE_MINUTE",
            days=5
        )

        if df is None or df.empty:
            return {
                "status": "no_data",
                "message": "NIFTY candles unavailable",
                "last_error": getattr(
                    angel_data,
                    "last_error",
                    None
                )
            }

        latest = df.iloc[-1].to_dict()

        if hasattr(latest.get("datetime"), "isoformat"):
            latest["datetime"] = (
                latest["datetime"].isoformat()
            )

        return {
            "status": "success",
            "symbol": "NIFTY",
            "interval": "FIVE_MINUTE",
            "candles_received": len(df),
            "latest_candle": latest,
            "live_trading": False,
            "paper_trading": True
        }

    except Exception as exc:

        logger.exception("Market data test failed")

        return {
            "status": "error",
            "message": str(exc)
        }


# =====================================================
# NIFTY MARKET DIRECTION
# =====================================================

@app.get("/market/status")
def market_status():

    if not AI_MODULE_READY:
        return {
            "status": "error",
            "message": AI_IMPORT_ERROR
        }

    return safe_call(
        ai_agent,
        "get_market_direction"
    )


# =====================================================
# TOP 5 MOMENTUM SCANNER
# =====================================================

@app.get("/scanner/top5")
def scanner_top5():

    if not AI_MODULE_READY:
        return {
            "status": "error",
            "message": "AI module unavailable",
            "details": AI_IMPORT_ERROR,
            "top5": []
        }

    result = safe_call(
        ai_agent,
        "scan_top5"
    )

    return result


# =====================================================
# ORB SCANNER
# =====================================================

@app.get("/scanner/orb")
def scanner_orb():

    if not AI_MODULE_READY:
        return {
            "status": "error",
            "message": "AI module unavailable"
        }

    return safe_call(
        ai_agent,
        "scan_orb"
    )


# =====================================================
# ORB BACKTEST
# =====================================================

@app.get("/backtest/orb")
def orb_backtest(days: int = 30):

    if not AI_MODULE_READY:
        return {
            "status": "error",
            "message": "AI module unavailable"
        }

    days = max(1, min(days, 365))

    return safe_call(
        ai_agent,
        "backtest_orb",
        days=days
    )


# =====================================================
# PAPER TRADING
# =====================================================

@app.get("/paper")
def paper_trading():

    if not AI_MODULE_READY:
        return {
            "status": "error",
            "message": "AI module unavailable"
        }

    result = safe_call(
        ai_agent,
        "paper_trade_scan"
    )

    return {
        "app": APP_NAME,
        "mode": "PAPER TRADING",
        "live_trading": False,
        "paper_trading": True,
        "result": result
    }


# =====================================================
# PAPER TRADING STATUS
# =====================================================

@app.get("/paper/status")
def paper_status():

    return {
        "app": APP_NAME,
        "mode": "PAPER",
        "enabled": True,
        "live_trading": False,
        "maximum_daily_loss": 500,
        "automatic_live_orders": False
    }


# =====================================================
# SIGNALS
# =====================================================

@app.get("/signals")
def signals():

    if not AI_MODULE_READY:
        return {
            "status": "waiting_for_ai_module",
            "signals": []
        }

    return safe_call(
        ai_agent,
        "scan_top5"
    )


# =====================================================
# DASHBOARD
# =====================================================

@app.get("/dashboard")
def dashboard():

    candidates = [
        STATIC_DIR / "index.html",
        BASE_DIR / "dashboard.html",
        BASE_DIR / "index.html"
    ]

    for file_path in candidates:

        if file_path.exists():
            return FileResponse(
                str(file_path),
                media_type="text/html"
            )

    return HTMLResponse("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>SMART MOMENTUM PRO</title>
        <meta name="viewport"
              content="width=device-width, initial-scale=1">
        <style>
            body {
                background: #080d18;
                color: white;
                font-family: Arial;
                text-align: center;
                padding: 40px 15px;
            }
            .card {
                background: #172235;
                padding: 25px;
                border-radius: 15px;
                margin: 15px auto;
                max-width: 500px;
            }
            a {
                color: #42d6a4;
                display: block;
                padding: 12px;
            }
        </style>
    </head>
    <body>
        <h1>SMART MOMENTUM PRO</h1>
        <div class="card">
            <h2>AI MOMENTUM SCANNER</h2>
            <a href="/angel/status">Angel One Status</a>
            <a href="/angel/login-test">Angel Login Test</a>
            <a href="/angel/data-test">NIFTY Data Test</a>
            <a href="/scanner/top5">Top 5 Scanner</a>
            <a href="/paper">Paper Trading</a>
            <a href="/docs">API Documentation</a>
        </div>
    </body>
    </html>
    """)


# =====================================================
# MANIFEST
# =====================================================

@app.get("/manifest.webmanifest")
def manifest():

    file_path = STATIC_DIR / "manifest.webmanifest"

    if file_path.exists():
        return FileResponse(
            str(file_path),
            media_type="application/manifest+json"
        )

    return {
        "name": APP_NAME,
        "short_name": "SMART MOMENTUM",
        "start_url": "/dashboard",
        "display": "standalone",
        "background_color": "#080d18",
        "theme_color": "#080d18"
    }


# =====================================================
# SERVICE WORKER
# =====================================================

@app.get("/sw.js")
def service_worker():

    file_path = STATIC_DIR / "sw.js"

    if file_path.exists():
        return FileResponse(
            str(file_path),
            media_type="application/javascript"
        )

    return HTMLResponse(
        "/* Service worker not configured */",
        media_type="application/javascript"
    )


# =====================================================
# ROOT INFORMATION
# =====================================================

@app.get("/api/info")
def api_info():

    return {
        "app": APP_NAME,
        "version": VERSION,
        "status": "running",
        "watchlist": getattr(
            angel_data,
            "WATCHLIST",
            []
        ),
        "ai_module": AI_MODULE_READY,
        "paper_trading": True,
        "live_trading": False
    }


# =====================================================
# END OF MAIN.PY
# =====================================================
