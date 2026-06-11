"""
HotelOS - Maintenance Service (Texnik Xizmat)
Ustuvorlik navbat algoritmi bilan muammo hisobotlarini boshqarish
Port: 8004
"""
import uuid
import httpx
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.models import (
    MaintenanceRequest, MaintenanceTicket,
    MaintenancePriority, MaintenanceStatus, EventType
)
from shared.storage import load, save

BROKER_URL = "http://localhost:8000"

app = FastAPI(title="Maintenance Service", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

# Ustuvorlik tartibi (pastroq = muhimroq)
PRIORITY_ORDER = {
    MaintenancePriority.CRITICAL.value: 0,
    MaintenancePriority.HIGH.value:     1,
    MaintenancePriority.NORMAL.value:   2,
    MaintenancePriority.LOW.value:      3,
}


async def publish(topic: str, payload: dict):
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{BROKER_URL}/publish",
                json={"topic": topic, "payload": payload},
                timeout=5.0,
            )
        except Exception as e:
            print(f"❌ Broker xato: {e}")


def get_sorted_tickets() -> list[dict]:
    """
    Ustuvorlik navbat algoritmi:
    1. Ustuvorlik darajasi (Critical → Low)
    2. Bir xil ustuvorlikda — avval yaratilgan ustuvor (FIFO)
    """
    tickets = load("tickets", {})
    open_tickets = [
        t for t in tickets.values()
        if t["status"] in [MaintenanceStatus.OPEN.value, MaintenanceStatus.ASSIGNED.value]
    ]
    return sorted(
        open_tickets,
        key=lambda t: (
            PRIORITY_ORDER.get(t["priority"], 99),
            t["created_at"],
        )
    )


def assign_technician(ticket_id: str) -> dict | None:
    """
    Keyingi bo'sh texnikni topib tayinlash
    """
    technicians = load("technicians", {})
    available = [t for t in technicians.values() if not t["busy"]]

    if not available:
        return None

    technician = available[0]
    tickets = load("tickets", {})

    if ticket_id not in tickets:
        return None

    # Tayinlash
    tickets[ticket_id]["status"] = MaintenanceStatus.ASSIGNED.value
    tickets[ticket_id]["assigned_to"] = technician["name"]
    technicians[technician["id"]]["busy"] = True

    save("tickets", tickets)
    save("technicians", technicians)

    return technician


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────

@app.post("/report")
async def report_issue(req: MaintenanceRequest):
    """Texnik muammo bildirish"""

    # Kiritishni tekshirish
    room_number = req.room_number.strip()
    if not room_number:
        raise HTTPException(400, "Xona raqami kiritilmagan")
    if not req.description.strip():
        raise HTTPException(400, "Muammo tavsifi kiritilmagan")

    rooms = load("rooms", {})
    if room_number not in rooms:
        raise HTTPException(404, f"{room_number}-xona topilmadi")

    ticket_id = "TKT-" + str(uuid.uuid4())[:6].upper()
    ticket = {
        "id": ticket_id,
        "room_number": room_number,
        "description": req.description.strip(),
        "priority": req.priority.value,
        "status": MaintenanceStatus.OPEN.value,
        "assigned_to": None,
        "created_at": datetime.now().isoformat(),
        "resolved_at": None,
    }

    tickets = load("tickets", {})
    tickets[ticket_id] = ticket
    save("tickets", tickets)

    # Texnik tayinlash
    tech = assign_technician(ticket_id)

    await publish(EventType.MAINTENANCE_UPDATED.value, {
        "ticket_id": ticket_id,
        "room_number": room_number,
        "priority": req.priority.value,
        "description": req.description,
        "status": "assigned" if tech else "open",
        "assigned_to": tech["name"] if tech else None,
    })

    return {
        "ok": True,
        "ticket_id": ticket_id,
        "priority": req.priority.value,
        "assigned_to": tech["name"] if tech else "Bo'sh texnik yo'q",
        "status": "assigned" if tech else "open",
    }


@app.patch("/ticket/{ticket_id}/resolve")
async def resolve_ticket(ticket_id: str):
    """Texnik muammoni hal etilgan deb belgilash"""
    tickets = load("tickets", {})
    if ticket_id not in tickets:
        raise HTTPException(404, f"{ticket_id} topilmadi")

    ticket = tickets[ticket_id]
    if ticket["status"] == MaintenanceStatus.RESOLVED.value:
        raise HTTPException(400, "Allaqachon hal etilgan")

    # Texnikni bo'shatish
    if ticket.get("assigned_to"):
        technicians = load("technicians", {})
        for t in technicians.values():
            if t["name"] == ticket["assigned_to"]:
                technicians[t["id"]]["busy"] = False
                break
        save("technicians", technicians)

    # Xona holatini yangilash
    rooms = load("rooms", {})
    room_number = ticket["room_number"]
    if room_number in rooms and rooms[room_number]["status"] == "maintenance":
        rooms[room_number]["status"] = "dirty"
        save("rooms", rooms)

    ticket["status"] = MaintenanceStatus.RESOLVED.value
    ticket["resolved_at"] = datetime.now().isoformat()
    tickets[ticket_id] = ticket
    save("tickets", tickets)

    await publish(EventType.MAINTENANCE_UPDATED.value, {
        "ticket_id": ticket_id,
        "room_number": ticket["room_number"],
        "status": "resolved",
        "resolved_at": ticket["resolved_at"],
    })

    return {"ok": True, "ticket_id": ticket_id, "status": "resolved"}


@app.get("/queue")
async def get_priority_queue():
    """Ustuvorlik bo'yicha tartiblangan muammolar"""
    return {
        "tickets": get_sorted_tickets(),
        "total": len(get_sorted_tickets()),
    }


@app.get("/tickets")
async def get_all_tickets(status: str | None = None):
    """Barcha yoki filtrlangan tiketlar"""
    tickets = load("tickets", {})
    result = list(tickets.values())
    if status:
        result = [t for t in result if t["status"] == status]
    return sorted(result, key=lambda x: (
        PRIORITY_ORDER.get(x["priority"], 99), x["created_at"]
    ))


@app.get("/technicians")
async def get_technicians():
    """Texniklar holati"""
    return list(load("technicians", {}).values())


@app.get("/health")
async def health():
    tickets = load("tickets", {})
    open_count = sum(1 for t in tickets.values() if t["status"] != "resolved")
    return {
        "status": "ok",
        "service": "maintenance",
        "port": 8004,
        "open_tickets": open_count,
    }


@app.on_event("startup")
async def startup():
    print("🔧 Maintenance Service ishga tushdi — Port 8004")
