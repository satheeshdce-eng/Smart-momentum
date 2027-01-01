
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import angel_data
import paper_trading

from ai_agent import scan_top5


# =====================================
# APPLICATION
# =====================================

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent - Paper Trading",
    version="2.1"
)


# =====================================
# FILE PATHS
# =====================================

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

DASHBOARD_FILE = STATIC_DIR / "index.html"
MANIFEST_FILE = STATIC_DIR / "manifest.webmanifest"
SW_FILE = STATIC_DIR / "sw.js"


# =====================================
# DATABASE INITIALIZATION
# =====================================

paper_trading.init_db()


# =====================================
# STATIC FILES
# =====================================

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static"
)


# =====================================
# REQUEST MODELS
# =====================================

class PaperBuyRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)


class PaperSellRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    exit_price: float = Field(gt=0)


# =====================================
# HOME
# =====================================

@app.get("/")
def home():

    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "version": "2.1",
        "dashboard": "/dashboard",
        "message": "Live LTP Test API Ready"
    }


# =====================================
# MOBILE DASHBOARD
# =====================================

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


# =====================================
# PWA MANIFEST
# =====================================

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


# =====================================
# SERVICE WORKER
# =====================================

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


# =====================================
# HEALTH
# =====================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "time": datetime.now(timezone.utc).isoformat()
    }


# =====================================
# SIGNALS
# =====================================

@app.get("/signals")
def signals():

    try:

        result = scan_top5()

        return {
            "status": "paper_trading_ready",
            "message": "No real orders will be placed",
            "scanner": result,
            "signals": result.get("top5", [])
        }

    except Exception as e:

        return {
            "status": "error",
            "message": "Signal generation failed",
            "detail": str(e)
        }


# =====================================
# ANGEL ONE STATUS
# =====================================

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


# =====================================
# ANGEL ONE LOGIN TEST
# =====================================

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


# =====================================
# ANGEL ONE DATA TEST
# =====================================

@app.get("/angel/data-test")
def angel_data_test():

    results = {}

    tests = [
        ("RELIANCE", "CASH"),
        ("^NSEI", "NIFTY")
    ]

    for symbol, market in tests:

        try:

            df = angel_data.get_history(
                symbol,
                market
            )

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


# =====================================
# ANGEL ONE LIVE LTP TEST
# =====================================

@app.get("/angel/ltp-test")
def angel_ltp_test():

    results = {}

    tests = [
        ("RELIANCE", "CASH"),
        ("HDFCBANK", "CASH"),
        ("^NSEI", "NIFTY")
    ]

    for symbol, market in tests:

        try:

            ltp = angel_data.get_ltp(
                symbol,
                market
            )

            results[symbol] = {
                "status": "success",
                "ltp": ltp
            }

        except Exception as e:

            results[symbol] = {
                "status": "error",
                "message": str(e)
            }

    return {
        "test": "Angel One Live LTP",
        "results": results
    }


# =====================================
# TOP 5 MOMENTUM SCANNER
# =====================================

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


# =====================================
# PAPER TRADING STATUS
# =====================================

@app.get("/paper/status")
def paper_status():

    return {
        "app": "SMART MOMENTUM PRO",
        "mode": "PAPER_ONLY",
        "risk_settings": {
            "daily_max_loss": 500,
            "risk_per_trade": 100,
            "max_open_trades": 2,
            "max_daily_trades": 5
        },
        "daily_summary": paper_trading.daily_summary(),
        "open_trades": paper_trading.get_open_trades()
    }


# =====================================
# PAPER BUY
# =====================================

@app.post("/paper/buy")
def paper_buy(request: PaperBuyRequest):

    try:

        result = scan_top5()

        if not isinstance(result, dict):
            raise ValueError("Scanner result unavailable")

        signals = result.get("top5", [])

        selected = next(
            (
                item for item in signals
                if item.get("symbol", "").upper()
                == request.symbol.upper()
                and item.get("signal") == "BUY WATCH"
            ),
            None
        )

        if selected is None:
            raise ValueError(
                "No valid BUY WATCH signal for this symbol"
            )

        trade = paper_trading.open_paper_trade(
            symbol=selected["symbol"],
            entry_price=selected["entry"],
            stop_loss=selected["stop_loss"],
            target=selected["target"]
        )

        return trade

    except ValueError as e:

        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


# =====================================
# PAPER SELL
# =====================================

@app.post("/paper/sell")
def paper_sell(request: PaperSellRequest):

    try:

        result = paper_trading.close_paper_trade(
            symbol=request.symbol,
            exit_price=request.exit_price
        )

        return result

    except ValueError as e:

        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


# =====================================
# PAPER TRADE HISTORY
# =====================================

@app.get("/paper/trades")
def paper_trades():

    return {
        "mode": "PAPER_ONLY",
        "trades": paper_trading.get_trade_history()
    }


# =====================================
# PAPER DAILY P&L
# =====================================

@app.get("/paper/pnl")
def paper_pnl():

    return {
        "mode": "PAPER_ONLY",
        "summary": paper_trading.daily_summary()
    }


# =====================================
# APPLICATION READY
# =====================================

@app.get("/version")
def version():

    return {
        "app": "SMART MOMENTUM PRO",
        "version": "2.1",
        "mode": "PAPER_ONLY",
        "live_ltp_test": "/angel/ltp-test",
        "auto_live_orders": False
    }
