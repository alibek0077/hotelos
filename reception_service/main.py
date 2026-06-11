"""
HotelOS - Reception Service (Qabul Xizmati)
Check-in, check-out, xona tayinlash, mehmon akkaunti
Port: 8001
"""
import uuid
import httpx
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.models import (
    RoomAssignRequest, CheckInResponse,
    CheckOutRequest, CheckOutResponse,
    RoomStatus, EventType,
    GuestRegisterRequest, GuestLoginRequest,
)
from shared.storage import load, save

BROKER_URL = "http://localhost:8000"
ROOM_PRICE_PER_NIGHT = {
    "single":     80.0,
    "double":    120.0,
    "suite":     250.0,
    "accessible":100.0,
}

app = FastAPI(title="Reception Service", version="2.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


# ─── YORDAMCHI FUNKSIYALAR ────────────────────────────────────────────────────

def find_best_room(room_type, floor_preference, near_elevator, near_stairs):
    rooms = load("rooms", {})
    candidates = [
        r for r in rooms.values()
        if r["room_type"] == room_type and r["status"] == "clean"
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda r: r.get("cleaned_at") or "")
    if floor_preference:
        fc = [r for r in candidates if r["floor"] == floor_preference]
        if fc:
            candidates = fc
    if near_elevator:
        ec = [r for r in candidates if r.get("near_elevator")]
        if ec:
            candidates = ec
    elif near_stairs:
        sc = [r for r in candidates if r.get("near_stairs")]
        if sc:
            candidates = sc
    return candidates[0]
async def publish(topic, payload):
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{BROKER_URL}/publish",
                json={"topic": topic, "payload": payload},
                timeout=5.0,
            )
        except Exception as e:
            print(f"❌ Broker xato: {e}")


def safe_account(account: dict) -> dict:
    """Parolsiz akkaunt ma'lumotlari"""
    return {k: v for k, v in account.items() if k != "password"}


# ─── GUEST AKKAUNT ────────────────────────────────────────────────────────────

@app.post("/guest/register")
async def guest_register(req: GuestRegisterRequest):
    """Yangi mehmon ro'yxatdan o'tishi"""
    if not req.name.strip():
        raise HTTPException(400, "Ism kiritilmagan")
    if not req.email.strip():
        raise HTTPException(400, "Email kiritilmagan")
    if not req.password or len(req.password) < 4:
        raise HTTPException(400, "Parol kamida 4 ta belgidan iborat bo'lishi kerak")

    accounts = load("guest_accounts", {})
    email_lower = req.email.strip().lower()

    if any(a["email"] == email_lower for a in accounts.values()):
        raise HTTPException(400, "Bu email bilan akkaunt allaqachon mavjud")

    acc_id = "G-" + str(uuid.uuid4())[:8].upper()
    account = {
        "id":              acc_id,
        "name":            req.name.strip(),
        "email":           email_lower,
        "phone":           req.phone.strip(),
        "password":        req.password,
        "created_at":      datetime.now().isoformat(),
        "current_booking": None,
        "booking_history": [],
    }
    accounts[acc_id] = account
    save("guest_accounts", accounts)

    return safe_account(account)


@app.post("/guest/login")
async def guest_login(req: GuestLoginRequest):
    """Mehmon kirishi"""
    accounts = load("guest_accounts", {})
    email_lower = req.email.strip().lower()

    account = next(
        (a for a in accounts.values()
         if a["email"] == email_lower and a["password"] == req.password),
        None
    )
    if not account:
        raise HTTPException(401, "Email yoki parol noto'g'ri")

    acc_id = account["id"]

    # Joriy bron hali faolmi tekshiruv
    if account.get("current_booking"):
        booking = account["current_booking"]
        active_guests = load("guests", {})
        guest_id = booking.get("guest_id")

        if guest_id not in active_guests:
            # Mehmon chiqib ketgan — tarixga o'tkaz
            history_entry = {
                **booking,
                "checked_out": True,
            }
            accounts[acc_id]["booking_history"].insert(0, history_entry)
            accounts[acc_id]["current_booking"] = None
            save("guest_accounts", accounts)
            account = accounts[acc_id]

    return safe_account(account)


@app.get("/guest/{acc_id}/profile")
async def get_guest_profile(acc_id: str):
    """Mehmon profili"""
    accounts = load("guest_accounts", {})
    account = accounts.get(acc_id)
    if not account:
        raise HTTPException(404, "Mehmon topilmadi")
    return safe_account(account)


@app.patch("/guest/{acc_id}/profile")
async def update_guest_profile(acc_id: str, body: dict):
    """Mehmon ma'lumotlarini yangilash"""
    accounts = load("guest_accounts", {})
    if acc_id not in accounts:
        raise HTTPException(404, "Mehmon topilmadi")

    account = accounts[acc_id]

    # Ism yangilash
    if body.get("name") and body["name"].strip():
        account["name"] = body["name"].strip()

    # Telefon yangilash
    if body.get("phone") is not None:
        account["phone"] = body["phone"].strip()

    # Parol yangilash
    if body.get("new_password"):
        if not body.get("old_password"):
            raise HTTPException(400, "Eski parolni kiriting")
        if account["password"] != body["old_password"]:
            raise HTTPException(400, "Eski parol noto'g'ri")
        if len(body["new_password"]) < 4:
            raise HTTPException(400, "Yangi parol kamida 4 ta belgi bo'lishi kerak")
        account["password"] = body["new_password"]

    accounts[acc_id] = account
    save("guest_accounts", accounts)
    return safe_account(account)


# ─── CHECK-IN ────────────────────────────────────────────────────────────────

@app.post("/checkin", response_model=CheckInResponse)
async def check_in(req: RoomAssignRequest):
    """Mehmon check-in qilish"""
    if not req.guest_name.strip():
        raise HTTPException(400, "Mehmon ismi bo'sh bo'lishi mumkin emas")
    if req.nights < 1:
        raise HTTPException(400, "Tunlar soni kamida 1 bo'lishi kerak")

    room = find_best_room(
        req.room_type.value,
        req.floor_preference,
        req.near_elevator,
        req.near_stairs,
    )

    if not room:
        return CheckInResponse(
            success=False,
            message=f"'{req.room_type.value}' turidagi bo'sh xona mavjud emas.",
        )

    guest_id = str(uuid.uuid4())[:8].upper()
    check_in_time = datetime.now().isoformat()

    guest = {
        "id":            guest_id,
        "name":          req.guest_name.strip(),
        "room_number":   room["room_number"],
        "room_type":     req.room_type.value,
        "floor":         room["floor"],
        "check_in_time": check_in_time,
        "nights":        req.nights,
        "orders":        [],
    }

    # Xonani band qilish
    rooms = load("rooms", {})
    rooms[room["room_number"]]["status"]   = "occupied"
    rooms[room["room_number"]]["guest_id"] = guest_id
    save("rooms", rooms)

    # Faol mehmonlar
    guests = load("guests", {})
    guests[guest_id] = guest
    save("guests", guests)

    # Ro'yxatdan o'tgan mehmon bo'lsa akkauntiga bog'la
    if req.guest_account_id:
        accounts = load("guest_accounts", {})
        if req.guest_account_id in accounts:
            accounts[req.guest_account_id]["current_booking"] = {
                "guest_id":      guest_id,
                "room_number":   room["room_number"],
                "room_type":     req.room_type.value,
                "floor":         room["floor"],
                "nights":        req.nights,
                "check_in_time": check_in_time,
            }
            save("guest_accounts", accounts)

    # Eventlar
    await publish(EventType.GUEST_CHECKED_IN.value, {
        "guest_id":    guest_id,
        "guest_name":  req.guest_name,
        "room_number": room["room_number"],
        "room_type":   req.room_type.value,
        "floor":       room["floor"],
        "nights":      req.nights,
    })
    await publish(EventType.ROOM_STATUS_CHANGED.value, {
        "room_number": room["room_number"],
        "old_status":  "clean",
        "new_status":  "occupied",
        "guest_name":  req.guest_name,
    })

    return CheckInResponse(
        success=True,
        guest_id=guest_id,
        room_number=room["room_number"],
        message=f"✅ {req.guest_name} — {room['room_number']}-xonaga joylashtirildi (ID: {guest_id})",
    )


# ─── CHECK-OUT ───────────────────────────────────────────────────────────────

@app.post("/checkout", response_model=CheckOutResponse)
async def check_out(req: CheckOutRequest):
    """Mehmon check-out va hisob-kitob"""
    room_number = req.room_number.strip()
    if not room_number:
        raise HTTPException(400, "Xona raqami kiritilmagan")

    rooms = load("rooms", {})
    if room_number not in rooms:
        raise HTTPException(404, f"{room_number}-xona topilmadi")

    room = rooms[room_number]
    if room["status"] != "occupied" or not room.get("guest_id"):
        raise HTTPException(400, f"{room_number}-xonada mehmon yo'q")

    guests = load("guests", {})
    guest = guests.get(room["guest_id"])
    if not guest:
        raise HTTPException(404, "Mehmon ma'lumoti topilmadi")

    # Hisob-kitob
    nights = guest["nights"]
    price_per_night = ROOM_PRICE_PER_NIGHT.get(room["room_type"], 100.0)
    room_charge = price_per_night * nights
    orders = load("orders", {})
    order_charges = sum(
        o["total"] for o in orders.values()
        if o["room_number"] == room_number and o["status"] == "delivered"
    )
    total = room_charge + order_charges

    guest_id = room["guest_id"]

    # Ro'yxatdan o'tgan mehmon akkauntini yangilash — tarixga o'tkaz
    accounts = load("guest_accounts", {})
    for acc in accounts.values():
        if acc.get("current_booking", {}) and acc["current_booking"].get("guest_id") == guest_id:
            history_entry = {
                **acc["current_booking"],
                "checkout_at":   datetime.now().isoformat(),
                "room_charge":   room_charge,
                "order_charges": order_charges,
                "total":         total,
            }
            accounts[acc["id"]]["booking_history"].insert(0, history_entry)
            accounts[acc["id"]]["current_booking"] = None
            save("guest_accounts", accounts)
            break

    # Xonani ifloslash
    rooms[room_number]["status"]   = "dirty"
    rooms[room_number]["guest_id"] = None
    save("rooms", rooms)

    # Faol mehmondan o'chir
    if guest_id in guests:
        del guests[guest_id]
    save("guests", guests)

    # Eventlar
    await publish(EventType.GUEST_CHECKED_OUT.value, {
        "guest_name":  guest["name"],
        "room_number": room_number,
        "total":       total,
        "nights":      nights,
    })
    await publish(EventType.ROOM_STATUS_CHANGED.value, {
        "room_number": room_number,
        "old_status":  "occupied",
        "new_status":  "dirty",
    })

    return CheckOutResponse(
        success=True,
        room_number=room_number,
        guest_name=guest["name"],
        nights=nights,
        room_charge=room_charge,
        order_charges=order_charges,
        total=total,
        message=f"✅ {guest['name']} check-out qildi. Jami: ${total:.2f}",
    )


# ─── XONALAR VA MEHMONLAR ─────────────────────────────────────────────────────

@app.get("/rooms")
async def get_rooms():
    rooms  = load("rooms", {})
    guests = load("guests", {})
    result = []
    for r in rooms.values():
        item = dict(r)
        if r.get("guest_id") and r["guest_id"] in guests:
            item["guest_name"] = guests[r["guest_id"]]["name"]
        else:
            item["guest_name"] = None
        result.append(item)
    return sorted(result, key=lambda x: x["room_number"])


@app.get("/guests")
async def get_guests():
    return list(load("guests", {}).values())


@app.get("/health")
async def health():
    return {"status": "ok", "service": "reception", "port": 8001}


@app.on_event("startup")
async def startup():
    print("🏨 Reception Service v2 ishga tushdi — Port 8001")
