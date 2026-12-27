from fastapi import FastAPI
from datetime import datetime, timezone

import angel_data

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent Backend",
    version="1.3"
)


@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "message": "Trading AI Backend Ready"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "time": datetime.now(timezone.utc).isoformat()
    }


@app.get("/signals")
def signals():
    return {
        "status": "waiting_for_market_data",
        "message": "Paper trading only",
        "signals": []
    }


@app.get("/angel/status")
def angel_api_status():
    return {
        "status": "diagnostic_complete",
        "module_loaded": True,
        "credentials_configured": angel_data.credentials_ready(),
        "angel_session": angel_data.angel_status()
    }


@app.get("/angel/login-test")
def angel_login_test():
    try:
        api = angel_data.angel_login(force=True)

        return {
            "status": "login_success",
            "message": "Angel One login successful",
            "session_active": True
        }

    except Exception:
        return {
            "status": "login_failed",
            "message": "Angel One login failed. Check Railway logs for details."
        }
