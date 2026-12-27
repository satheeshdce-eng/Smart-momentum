from fastapi import FastAPI
from datetime import datetime, timezone

app = FastAPI(
    title="SMART MOMENTUM PRO",
    version="1.0"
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
        "message": "Angel One connection pending",
        "signals": []
    }
