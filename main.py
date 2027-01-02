
import socket
import ssl
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

# =========================================
# SMART MOMENTUM PRO V3.0
# =========================================

APP_VERSION = "3.0"

app = FastAPI(
    title="SMART MOMENTUM PRO",
    description="Multi Stock ORB AI Scanner",
    version=APP_VERSION
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DASHBOARD_FILE = STATIC_DIR / "index.html"


# =========================================
# MODULE IMPORTS
# =========================================

ANGEL_MODULE_READY = False
ANGEL_IMPORT_ERROR = None

try:
    import angel_data
    ANGEL_MODULE_READY = True
except Exception as exc:
    ANGEL_IMPORT_ERROR = str(exc)


AI_MODULE_READY = False
AI_IMPORT_ERROR = None

try:
    from ai_agent import scan_top5
    AI_MODULE_READY = True
except Exception as exc:
    AI_IMPORT_ERROR = str(exc)


# =========================================
# HOME
# =========================================

@app.get("/")
def home():

    return {
        "status": "healthy",
        "app": "SMART MOMENTUM PRO",
        "version": APP_VERSION,
        "time": datetime.now(timezone.utc).isoformat(),
        "live_trading": False,
        "paper_trading": True
    }


# =========================================
# HEALTH
# =========================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "version": APP_VERSION,
        "angel_module": ANGEL_MODULE_READY,
        "ai_module": AI_MODULE_READY,
        "live_trading": False,
        "paper_trading": True
    }


# =========================================
# DASHBOARD
# =========================================

@app.get("/dashboard")
def dashboard():

    if DASHBOARD_FILE.exists():

        return FileResponse(DASHBOARD_FILE)

    return {
        "status": "error",
        "message": "Dashboard file not found",
        "expected": str(DASHBOARD_FILE)
    }


# =========================================
# VERSION
# =========================================

@app.get("/debug/version")
def debug_version():

    return {
        "app": "SMART MOMENTUM PRO",
        "version": APP_VERSION,
        "time": datetime.now(timezone.utc).isoformat()
    }


# =========================================
# ANGEL ONE STATUS
# =========================================

@app.get("/angel/status")
def angel_status():

    if not ANGEL_MODULE_READY:

        return {
            "status": "error",
            "reason": ANGEL_IMPORT_ERROR
        }

    try:

        return {
            "status": "success",
            "module_loaded": True,
            "credentials_configured":
                angel_data.credentials_ready(),
            "session": angel_data.angel_status()
        }

    except Exception as exc:

        return {
            "status": "error",
            "reason": str(exc)
        }


# =========================================
# ANGEL LOGIN TEST
# =========================================

@app.get("/angel/login-test")
def angel_login_test():

    if not ANGEL_MODULE_READY:

        return {
            "status": "error",
            "reason": ANGEL_IMPORT_ERROR
        }

    try:

        if not angel_data.credentials_ready():

            return {
                "status": "error",
                "reason": "Credentials missing"
            }

        angel_data.angel_login(force=True)

        return {
            "status": "success",
            "message": "Angel One login successful"
        }

    except Exception as exc:

        return {
            "status": "failed",
            "message": str(exc)
        }


# =========================================
# ANGEL MARKET DATA TEST
# =========================================

@app.get("/angel/data-test")
def angel_data_test():

    if not ANGEL_MODULE_READY:

        return {
            "status": "error",
            "reason": ANGEL_IMPORT_ERROR
        }

    results = {}

    for symbol, market in [
        ("RELIANCE", "CASH"),
        ("NIFTY", "NIFTY")
    ]:

        try:

            df = angel_data.get_history(
                symbol,
                market=market
            )

            if df is None or df.empty:

                results[symbol] = {
                    "status": "no_data"
                }

            else:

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
                        "volume": float(latest["Volume"])
                    }
                }

        except Exception as exc:

            results[symbol] = {
                "status": "error",
                "message": str(exc)
            }

    return {
        "test": "Angel One Market Data",
        "results": results
    }


# =========================================
# NETWORK DIAGNOSTIC
# =========================================

@app.get("/network-test")
def network_test():

    hosts = [
        "apiconnect.angelone.in",
        "apiconnect-v2.angelone.in",
        "www.google.com",
        "www.cloudflare.com"
    ]

    results = {}

    for host in hosts:

        result = {
            "dns": "not_tested",
            "addresses": [],
            "tcp_443": [],
            "tls": []
        }

        try:

            addresses = socket.getaddrinfo(
                host,
                443,
                type=socket.SOCK_STREAM
            )

            result["dns"] = "success"

            seen = set()

            for family, socktype, proto, canonname, sockaddr in addresses:

                ip = sockaddr[0]

                if ip in seen:
                    continue

                seen.add(ip)
                result["addresses"].append(ip)

                family_name = (
                    "IPv6"
                    if family == socket.AF_INET6
                    else "IPv4"
                )

                try:

                    with socket.socket(
                        family,
                        socktype,
                        proto
                    ) as raw:

                        raw.settimeout(6)
                        raw.connect(sockaddr)

                    result["tcp_443"].append({
                        "ip": ip,
                        "family": family_name,
                        "status": "success"
                    })

                    try:

                        context = ssl.create_default_context()

                        with socket.create_connection(
                            sockaddr,
                            timeout=6
                        ) as tcp:

                            with context.wrap_socket(
                                tcp,
                                server_hostname=host
                            ) as secure:

                                result["tls"].append({
                                    "ip": ip,
                                    "status": "success",
                                    "version": secure.version()
                                })

                    except Exception as tls_exc:

                        result["tls"].append({
                            "ip": ip,
                            "status": "failed",
                            "error": str(tls_exc)
                        })

                except Exception as tcp_exc:

                    result["tcp_443"].append({
                        "ip": ip,
                        "family": family_name,
                        "status": "failed",
                        "error": str(tcp_exc)
                    })

        except Exception as exc:

            result["dns"] = "failed"
            result["error"] = str(exc)

        results[host] = result

    return {
        "app": "SMART MOMENTUM PRO",
        "version": APP_VERSION,
        "test": "RAILWAY NETWORK DIAGNOSTIC",
        "results": results
    }


# =========================================
# TOP 5 SCANNER
# =========================================

@app.get("/scanner/top5")
def scanner_top5():

    if not AI_MODULE_READY:

        return {
            "status": "error",
            "reason": AI_IMPORT_ERROR
        }

    try:

        result = scan_top5()

        return {
            "app": "SMART MOMENTUM PRO",
            "version": APP_VERSION,
            "mode": "PAPER_TRADING",
            "live_trading": False,
            "result": result
        }

    except Exception as exc:

        return {
            "status": "error",
            "reason": str(exc)
        }


# =========================================
# PAPER TRADING STATUS
# =========================================

@app.get("/signals")
def signals():

    return {
        "status": "ready",
        "mode": "PAPER_TRADING",
        "live_trading": False,
        "trade_risk": 200,
        "daily_loss_limit": 500,
        "signals": []
    }


# =========================================
# PWA MANIFEST
# =========================================

@app.get("/manifest.webmanifest")
def manifest():

    manifest_file = (
        STATIC_DIR / "manifest.webmanifest"
    )

    if manifest_file.exists():

        return FileResponse(
            manifest_file,
            media_type="application/manifest+json"
        )

    return {
        "name": "SMART MOMENTUM PRO",
        "short_name": "SMART MOMENTUM",
        "start_url": "/dashboard",
        "display": "standalone",
        "background_color": "#080d18",
        "theme_color": "#080d18"
    }


# =========================================
# SERVICE WORKER
# =========================================

@app.get("/sw.js")
def service_worker():

    sw_file = STATIC_DIR / "sw.js"

    if sw_file.exists():

        return FileResponse(
            sw_file,
            media_type="application/javascript"
        )

    return {
        "status": "not_found",
        "message": "Service worker not installed"
    }
