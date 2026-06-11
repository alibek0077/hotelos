"""
HotelOS - Housekeeping Service (Tozalash Xizmati)
Xona bo'shatildi eventlarini qabul qiladi va tozalash navbatini boshqaradi
Port: 8002
"""
import asyncio
import uuid
import httpx
from datetime import datetime
from collections import deque

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.models import RoomStatus, EventType
from shared.storage import load, save

BROKER_URL = "http://localhost:8000"

app = FastAPI(title="Housekeeping Service", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

# In-memory tozalash navbati (queue)
cleaning_queue: deque = deque()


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


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────

class RoomStatusUpdate(BaseModel):
    room_number: str
    new_status: str  # "cleaning" | "clean"


@app.post("/room-vacated")
async def room_vacated(data: dict):
    """
    Reception bu endpoint'ni chaqiradi (yoki broker event orqali).
    Xona bo'shatilganda tozalash navbatiga qo'shiladi.
    """
    room_number = data.get("room_number")
    if not room_number:
        raise HTTPException(400, "room_number kiritilmagan")

    rooms = load("rooms", {})
    if room_number not in rooms:
        raise HTTPException(404, f"{room_number}-xona topilmadi")

    # Navbatga qo'shish (agar allaqachon yo'q bo'lsa)
    if room_number not in cleaning_queue:
        cleaning_queue.append(room_number)
        print(f"🧹 {room_number}-xona tozalash navbatiga qo'shildi")

    await publish(EventType.CLEANING_ASSIGNED.value, {
        "room_number": room_number,
        "queue_position": list(cleaning_queue).index(room_number) + 1,
        "queue_size": len(cleaning_queue),
    })

    return {"ok": True, "room": room_number, "queue_size": len(cleaning_queue)}


@app.post("/update-status")
async def update_room_status(req: RoomStatusUpdate):
    """
    Tozalovchi xona holatini yangilaydi:
    dirty → cleaning → clean
    """
    room_number = req.room_number.strip()
    new_status = req.new_status.strip()

    valid_statuses = ["cleaning", "clean", "maintenance"]
    if new_status not in valid_statuses:
        raise HTTPException(400, f"Noto'g'ri holat. Ruxsat etilgan: {valid_statuses}")

    rooms = load("rooms", {})
    if room_number not in rooms:
        raise HTTPException(404, f"{room_number}-xona topilmadi")

    old_status = rooms[room_number]["status"]
    rooms[room_number]["status"] = new_status

    if new_status == "clean":
        rooms[room_number]["cleaned_at"] = datetime.now().isoformat()
        # Navbatdan olib tashlash
        if room_number in cleaning_queue:
            cleaning_queue.remove(room_number)

    save("rooms", rooms)

    # Event publish
    await publish(EventType.ROOM_STATUS_CHANGED.value, {
        "room_number": room_number,
        "old_status": old_status,
        "new_status": new_status,
    })

    return {
        "ok": True,
        "room_number": room_number,
        "old_status": old_status,
        "new_status": new_status,
    }


@app.get("/queue")
async def get_cleaning_queue():
    """Tozalanishi kerak bo'lgan xonalar navbati"""
    rooms = load("rooms", {})
    queue_details = []
    for room_number in cleaning_queue:
        room = rooms.get(room_number, {})
        queue_details.append({
            "room_number": room_number,
            "floor": room.get("floor"),
            "room_type": room.get("room_type"),
            "status": room.get("status"),
        })
    return {
        "queue": queue_details,
        "total": len(cleaning_queue),
    }


@app.get("/rooms")
async def get_all_rooms_status():
    """Barcha xonalar tozalik holati"""
    rooms = load("rooms", {})
    return list(rooms.values())


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "housekeeping",
        "port": 8002,
        "cleaning_queue": len(cleaning_queue),
    }


@app.on_event("startup")
async def startup():
    print("🧹 Housekeeping Service ishga tushdi — Port 8002")

    # Startup'da dirty xonalarni navbatga qo'shish
    rooms = load("rooms", {})
    for room in rooms.values():
        if room["status"] == "dirty":
            cleaning_queue.append(room["room_number"])
    if cleaning_queue:
        print(f"🧹 {len(cleaning_queue)} ta iflos xona navbatga qo'shildi")
