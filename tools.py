"""
Mocked but functional tools for the Booking Specialist agent.
Backed by a local SQLite DB so state (appointments) survives restarts.
"""
import os
import sqlite3
from datetime import datetime, timezone

import requests

DB_PATH = os.environ.get("APPOINTMENTS_DB_PATH", "appointments.db")

# Fixed daily slot grid for the mock calendar
AVAILABLE_SLOTS = ["09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00"]


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(date, time)
        )
        """
    )
    return conn


def check_availability(date: str) -> dict:
    """Check which slots are still free on a given YYYY-MM-DD date."""
    conn = _get_conn()
    try:
        booked = conn.execute(
            "SELECT time FROM appointments WHERE date = ?", (date,)
        ).fetchall()
    finally:
        conn.close()
    booked_times = {row[0] for row in booked}
    free = [t for t in AVAILABLE_SLOTS if t not in booked_times]
    return {"date": date, "available_slots": free, "fully_booked": len(free) == 0}


def reserve_slot(date: str, time: str, email: str) -> dict:
    """Reserve a slot for a customer. Fails cleanly (no exception) if taken."""
    avail = check_availability(date)
    if time not in avail["available_slots"]:
        return {
            "success": False,
            "reason": f"Slot {time} on {date} is unavailable.",
            "available_slots": avail["available_slots"],
        }
    conn = _get_conn()
    try:
        conn.execute(
            "INSERT INTO appointments (date, time, email, created_at) VALUES (?, ?, ?, ?)",
            (date, time, email, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        avail = check_availability(date)
        return {
            "success": False,
            "reason": f"Slot {time} on {date} was just taken by someone else.",
            "available_slots": avail["available_slots"],
        }
    conn.close()
    return {"success": True, "date": date, "time": time, "email": email}


def send_booking_notification(email: str, details: str) -> dict:
    """
    Simulate sending a confirmation email/WhatsApp message via a mock webhook
    (e.g. https://webhook.site or https://pipedream.com endpoint).
    If NOTIFICATION_WEBHOOK_URL isn't set, the call is simulated locally so the
    app still works out of the box.
    """
    webhook_url = os.environ.get("NOTIFICATION_WEBHOOK_URL")
    payload = {
        "to": email,
        "message": details,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }
    if not webhook_url:
        return {
            "success": True,
            "mocked": True,
            "note": "No NOTIFICATION_WEBHOOK_URL configured; notification simulated locally.",
            "payload": payload,
        }
    try:
        resp = requests.post(webhook_url, json=payload, timeout=5)
        return {"success": resp.ok, "status_code": resp.status_code, "payload": payload}
    except requests.RequestException as e:
        return {"success": False, "error": str(e), "payload": payload}
