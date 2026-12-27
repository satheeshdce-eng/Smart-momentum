
from fastapi import FastAPI
from datetime import datetime, timezone

# Angel One integration
try:
    from angel_data import credentials_ready, angel_status
    ANGEL_MODULE_READY = True
except Exception:
    ANGEL_MODULE_READY = False
    credentials_ready = None
    angel_status = None

app = FastAPI(
    title="SMART MOMENTUM PRO",
    version="1.0"
)
@app.get("/debug/version")
def debug_version():
    return {
        "version": "ANGEL_DEBUG_V2",
        "message": "Updated main.py is running",
        "time": datetime.now(timezone.utc).isoformat()
    }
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
        "message": "Angel One connection pending",
        "signals": []
    }
   @app.get("/angel/status")
def angel_api_status():

    if not ANGEL_MODULE_READY:
        return {
            "status": "import_error",
            "module_loaded": False,
            "error": ANGEL_IMPORT_ERROR
        }

    try:
        return {
            "status": "module_loaded",
            "module_loaded": True,
            "credentials_configured": credentials_ready(),
            "angel_session": angel_status()
        }

    except Exception as e:
        return {
            "status": "status_check_error",
            "module_loaded": True,
            "error": str(e)
        }     }

    try:
        return {
            "status": "ready" if credentials_ready() else "missing_credentials",
            "credentials_configured": credentials_ready(),
            "angel_session": angel_status()
        }

    except Exception:
        return {
            "status": "error",
            "message": "Unable to check Angel One status"
        }
