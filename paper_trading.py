
import os
import sqlite3
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# Railway Volume path can be configured using PAPER_DB_PATH
DB_PATH = Path(
    os.getenv(
        "PAPER_DB_PATH",
        str(Path(__file__).resolve().parent / "paper_trading.db")
    )
)

DAILY_MAX_LOSS = 500.0
RISK_PER_TRADE = 100.0
MAX_OPEN_TRADES = 2
MAX_DAILY_TRADES = 5


def now_ist():
    return datetime.now(IST)


def today():
    return now_ist().date().isoformat()


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():

    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS paper_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                stop_loss REAL NOT NULL,
                target REAL NOT NULL,
                exit_price REAL,
                realized_pnl REAL,
                status TEXT NOT NULL,
                entry_time TEXT NOT NULL,
                exit_time TEXT
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_paper_date
            ON paper_trades(entry_time)
        """)

        conn.commit()


def daily_summary():

    init_db()

    with get_connection() as conn:

        rows = conn.execute("""
            SELECT realized_pnl
            FROM paper_trades
            WHERE substr(entry_time, 1, 10) = ?
              AND status = 'CLOSED'
        """, (today(),)).fetchall()

        realized = sum(
            float(row["realized_pnl"] or 0)
            for row in rows
        )

        open_count = conn.execute("""
            SELECT COUNT(*)
            FROM paper_trades
            WHERE status = 'OPEN'
        """).fetchone()[0]

        daily_entries = conn.execute("""
            SELECT COUNT(*)
            FROM paper_trades
            WHERE substr(entry_time, 1, 10) = ?
        """, (today(),)).fetchone()[0]

    return {
        "date": today(),
        "realized_pnl": round(realized, 2),
        "daily_loss_limit": DAILY_MAX_LOSS,
        "remaining_loss_capacity": round(
            max(0, DAILY_MAX_LOSS + realized), 2
        ),
        "open_trades": open_count,
        "daily_entries": daily_entries,
        "trading_stopped": realized <= -DAILY_MAX_LOSS
    }


def open_paper_trade(
    symbol,
    entry_price,
    stop_loss,
    target
):

    init_db()

    symbol = symbol.strip().upper()

    if not symbol:
        raise ValueError("Invalid symbol")

    entry_price = float(entry_price)
    stop_loss = float(stop_loss)
    target = float(target)

    if entry_price <= 0:
        raise ValueError("Invalid entry price")

    if not (0 < stop_loss < entry_price < target):
        raise ValueError("Invalid BUY entry, SL or target")

    risk_per_share = entry_price - stop_loss

    quantity = int(RISK_PER_TRADE / risk_per_share)

    if quantity < 1:
        raise ValueError(
            "Risk per share exceeds ₹100. Trade rejected."
        )

    trade_risk = quantity * risk_per_share

    with get_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        summary = conn.execute("""
            SELECT COALESCE(SUM(realized_pnl), 0)
            FROM paper_trades
            WHERE substr(entry_time, 1, 10) = ?
              AND status = 'CLOSED'
        """, (today(),)).fetchone()[0]

        if summary <= -DAILY_MAX_LOSS:
            raise ValueError("Daily loss limit reached")

        open_count = conn.execute("""
            SELECT COUNT(*)
            FROM paper_trades
            WHERE status = 'OPEN'
        """).fetchone()[0]

        if open_count >= MAX_OPEN_TRADES:
            raise ValueError("Maximum open trades reached")

        daily_count = conn.execute("""
            SELECT COUNT(*)
            FROM paper_trades
            WHERE substr(entry_time, 1, 10) = ?
        """, (today(),)).fetchone()[0]

        if daily_count >= MAX_DAILY_TRADES:
            raise ValueError("Maximum daily trades reached")

        duplicate = conn.execute("""
            SELECT id FROM paper_trades
            WHERE symbol = ? AND status = 'OPEN'
        """, (symbol,)).fetchone()

        if duplicate:
            raise ValueError("This symbol already has an open trade")

        cursor = conn.execute("""
            INSERT INTO paper_trades (
                symbol,
                quantity,
                entry_price,
                stop_loss,
                target,
                status,
                entry_time
            )
            VALUES (?, ?, ?, ?, ?, 'OPEN', ?)
        """, (
            symbol,
            quantity,
            entry_price,
            stop_loss,
            target,
            now_ist().isoformat()
        ))

        conn.commit()

        return {
            "status": "paper_trade_opened",
            "trade_id": cursor.lastrowid,
            "symbol": symbol,
            "quantity": quantity,
            "entry_price": entry_price,
            "stop_loss": stop_loss,
            "target": target,
            "planned_risk": round(trade_risk, 2),
            "mode": "PAPER_ONLY"
        }


def close_paper_trade(symbol, exit_price):

    init_db()

    symbol = symbol.strip().upper()
    exit_price = float(exit_price)

    if not symbol or exit_price <= 0:
        raise ValueError("Invalid symbol or exit price")

    with get_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        trade = conn.execute("""
            SELECT * FROM paper_trades
            WHERE symbol = ? AND status = 'OPEN'
            ORDER BY id DESC LIMIT 1
        """, (symbol,)).fetchone()

        if not trade:
            raise ValueError("No open paper trade for this symbol")

        pnl = (
            exit_price - trade["entry_price"]
        ) * trade["quantity"]

        conn.execute("""
            UPDATE paper_trades
            SET exit_price = ?,
                realized_pnl = ?,
                status = 'CLOSED',
                exit_time = ?
            WHERE id = ?
        """, (
            exit_price,
            pnl,
            now_ist().isoformat(),
            trade["id"]
        ))

        conn.commit()

        return {
            "status": "paper_trade_closed",
            "trade_id": trade["id"],
            "symbol": symbol,
            "quantity": trade["quantity"],
            "entry_price": trade["entry_price"],
            "exit_price": exit_price,
            "realized_pnl": round(pnl, 2),
            "mode": "PAPER_ONLY"
        }


def get_trade_history():

    init_db()

    with get_connection() as conn:

        rows = conn.execute("""
            SELECT * FROM paper_trades
            ORDER BY id DESC
            LIMIT 100
        """).fetchall()

    return [dict(row) for row in rows]


def get_open_trades():

    init_db()

    with get_connection() as conn:

        rows = conn.execute("""
            SELECT * FROM paper_trades
            WHERE status = 'OPEN'
            ORDER BY id DESC
        """).fetchall()

    return [dict(row) for row in rows]
