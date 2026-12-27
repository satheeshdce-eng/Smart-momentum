
from fastapi import FastAPI
from datetime import datetime, timezone

# Angel One module integration
ANGEL_MODULE_READY = False
ANGEL_IMPORT_ERROR = None

try:
    from angel_data import credentials_ready, angel_status
    ANGEL_MODULE_READY = True

except Exception as e:
    ANGEL_IMPORT_ERROR = str(e)
    credentials_ready = None
    angel_status = None


app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent Backend",
    version="1.1"
)


# Home
@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "message": "Trading AI Backend Ready"
    }


# Health check
@app.get("/health")
def health():
    return {
        "status": "healthy",
        "time": datetime.now(timezone.utc).isoformat()
    }


# Trading signals
@app.get("/signals")
def signals():
    return {
        "status": "waiting_for_market_data",
        "message": "Angel One connection pending",
        "signals": []
    }


# Angel One module status
@app.get("/angel/status")
def angel_api_status():

    if not ANGEL_MODULE_READY:
        return {
            "status": "error",
            "module_loaded": False,
            "error": ANGEL_IMPORT_ERROR
        }

    try:
        configured = credentials_ready()

        return {
            "status": (
                "credentials_configured"
                if configured
                else "missing_credentials"
            ),
            "module_loaded": True,
            "credentials_configured": configured,
            "angel_session": angel_status()
        }

    except Exception as e:
        return {
            "status": "error",
            "module_loaded": True,
            "error": str(e)
        }
