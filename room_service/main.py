"""
HotelOS - Room Service (Xona Xizmati)
Ovqat va ichimlik buyurtmalarini boshqarish
Port: 8003
"""
import uuid
import httpx
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.models import (
    RoomOrderRequest, RoomOrder, OrderItem,
    OrderStatus, EventType
)
from shared.storage import load, save

BROKER_URL = "http://localhost:8000"

app = FastAPI(title="Room Service", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

# Menu (narxlar USD)
MENU = {
    "coffee":       {"name": "Qahva",         "price": 4.50},
    "tea":          {"name": "Choy",           "price": 3.00},
    "sandwich":     {"name": "Sandvich",       "price": 8.00},
    "burger":       {"name": "Burger",         "price": 12.00},
    "salad":        {"name": "Salat",          "price": 7.00},
    "water":        {"name": "Mineral suv",    "price": 2.00},
    "juice":        {"name": "Sharbat",        "price": 5.00},
    "pasta":        {"name": "Pasta",          "price": 11.00},
    "ice_cream":    {"name": "Muzqaymoq",      "price": 6.00},
    "fruit_plate":  {"name": "Meva tarelkasi", "price": 9.00},
}

# Status o'tish ketma-ketligi
STATUS_FLOW = {
    OrderStatus.RECEIVED.value:   OrderStatus.PREPARING.value,
    OrderStatus.PREPARING.value:  OrderStatus.DELIVERING.value,
    OrderStatus.DELIVERING.value: OrderStatus.DELIVERED.value,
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


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────

@app.get("/menu")
async def get_menu():
    """Menu ro'yxati"""
    return MENU


@app.post("/order")
async def place_order(req: RoomOrderRequest):
    """Buyurtma qabul qilish"""

    # Kiritishni tekshirish
    room_number = req.room_number.strip()
    if not room_number:
        raise HTTPException(400, "Xona raqami kiritilmagan")

    rooms = load("rooms", {})
    if room_number not in rooms:
        raise HTTPException(404, f"{room_number}-xona topilmadi")
    if rooms[room_number]["status"] != "occupied":
        raise HTTPException(400, f"{room_number}-xonada mehmon yo'q")

    if not req.items:
        raise HTTPException(400, "Kamida bitta mahsulot tanlang")

    # Narx hisoblash
    total = sum(item.price * item.quantity for item in req.items)
    if total <= 0:
        raise HTTPException(400, "Noto'g'ri narx")

    order_id = "ORD-" + str(uuid.uuid4())[:6].upper()
    order = {
        "id": order_id,
        "room_number": room_number,
        "items": [item.model_dump() for item in req.items],
        "status": OrderStatus.RECEIVED.value,
        "total": round(total, 2),
        "created_at": datetime.now().isoformat(),
    }

    # Saqlash
    orders = load("orders", {})
    orders[order_id] = order
    save("orders", orders)

    # Mehmon hisobiga qo'shish
    guests = load("guests", {})
    guest_id = rooms[room_number].get("guest_id")
    if guest_id and guest_id in guests:
        guests[guest_id].setdefault("orders", []).append(order_id)
        save("guests", guests)

    # Event
    await publish(EventType.ROOM_ORDER_UPDATED.value, {
        "order_id": order_id,
        "room_number": room_number,
        "status": OrderStatus.RECEIVED.value,
        "total": total,
        "items_count": len(req.items),
    })

    return {"ok": True, "order_id": order_id, "total": total, "order": order}


@app.patch("/order/{order_id}/next")
async def advance_order_status(order_id: str):
    """Buyurtma holatini keyingi bosqichga o'tkazish"""
    orders = load("orders", {})
    if order_id not in orders:
        raise HTTPException(404, f"{order_id} topilmadi")

    order = orders[order_id]
    current = order["status"]

    if current == OrderStatus.DELIVERED.value:
        raise HTTPException(400, "Buyurtma allaqachon yetkazilgan")

    next_status = STATUS_FLOW.get(current)
    if not next_status:
        raise HTTPException(400, f"Noma'lum holat: {current}")

    order["status"] = next_status
    orders[order_id] = order
    save("orders", orders)

    await publish(EventType.ROOM_ORDER_UPDATED.value, {
        "order_id": order_id,
        "room_number": order["room_number"],
        "old_status": current,
        "status": next_status,
    })

    return {"ok": True, "order_id": order_id, "new_status": next_status}


@app.get("/orders")
async def get_orders(room_number: str | None = None):
    """Barcha yoki bitta xona buyurtmalari"""
    orders = load("orders", {})
    result = list(orders.values())
    if room_number:
        result = [o for o in result if o["room_number"] == room_number]
    return sorted(result, key=lambda x: x["created_at"], reverse=True)


@app.get("/orders/active")
async def get_active_orders():
    """Yetkazilmagan faol buyurtmalar"""
    orders = load("orders", {})
    active = [
        o for o in orders.values()
        if o["status"] != OrderStatus.DELIVERED.value
    ]
    return sorted(active, key=lambda x: x["created_at"])


@app.get("/health")
async def health():
    orders = load("orders", {})
    active = sum(1 for o in orders.values() if o["status"] != "delivered")
    return {
        "status": "ok",
        "service": "room_service",
        "port": 8003,
        "active_orders": active,
    }


@app.on_event("startup")
async def startup():
    print("🍽️  Room Service ishga tushdi — Port 8003")
