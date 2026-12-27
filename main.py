
from fastapi import FastAPI
from datetime import datetime, timezone
import traceback

# Angel One module
try:
    import angel_data
    ANGEL_MODULE_READY = True
    ANGEL_IMPORT_ERROR = None

except Exception as e:
    angel_data = None
    ANGEL_MODULE_READY = False
    ANGEL_IMPORT_ERROR = str(e)


app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="AI Trading Agent Backend",
    version="1.2"
)


# Home endpoint
@app.get("/")
def home():
    return {
        "app": "SMART MOMENTUM PRO",
        "status": "running",
        "message": "Trading AI Backend Ready"
    }


# Health endpoint
@app.get("/health")
def health():
    return {
        "status": "healthy",
        "time": datetime.now(timezone.utc).isoformat()
    }


# Trading signals endpoint
@app.get("/signals")
def signals():
    return {
        "status": "waiting_for_market_data",
        "message": "Angel One connection pending",
        "signals": []
    }


# Debug endpoint
@app.get("/debug/version")
def debug_version():
    return {
        "version": "ANGEL_DEBUG_V3",
        "message": "Updated main.py is running",
        "time": datetime.now(timezone.utc).isoformat()
    }


# Angel One diagnostic endpoint
@app.get("/angel/status")
def angel_api_status():

    if not ANGEL_MODULE_READY:
        return {
            "status": "import_error",
            "module_loaded": False,
            "error": ANGEL_IMPORT_ERROR
        }

    try:
        credentials_function = getattr(
            angel_data,
            "credentials_ready",
            None
        )

        status_function = getattr(
            angel_data,
            "angel_status",
            None
        )

        if not callable(credentials_function):
            return {
                "status": "function_error",
                "module_loaded": True,
                "error": "credentials_ready is not callable",
                "actual_type": str(type(credentials_function))
            }

        if not callable(status_function):
            return {
                "status": "function_error",
                "module_loaded": True,
                "error": "angel_status is not callable",
                "actual_type": str(type(status_function))
            }

        configured = credentials_function()
        session = status_function()

        return {
            "status": "diagnostic_complete",
            "module_loaded": True,
            "credentials_configured": configured,
            "angel_session": session
        }

    except Exception as e:
        return {
            "status": "status_check_error",
            "module_loaded": True,
            "error": str(e)
        }
