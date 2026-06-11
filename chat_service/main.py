"""
HotelOS - Chat Service v2
Real-vaqtli xabar, o'chirish, kontaktlar
Port: 8005
"""
import uuid, shutil
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from datetime import datetime

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.storage import load, save

DATA_DIR   = Path(__file__).parent.parent / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALL_ROOM_ID = "room-ALL"

STAFF_USERS = [
    {"id": "admin1",  "name": "Sardor Panjiyev",  "role": "Admin"},
    {"id": "rec1",    "name": "Dilnoza Qodirova", "role": "Qabulchi"},
    {"id": "house1",  "name": "Bobur Toshmatov",  "role": "Tozalovchi"},
    {"id": "room1",   "name": "Malika Yusupova",  "role": "Xona Xizmati"},
    {"id": "tech1",   "name": "Alisher Xolmatov", "role": "Texnik"},
]

app = FastAPI(title="Chat Service", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


# ── WebSocket Manager ─────────────────────────────────────────────────────────

class Manager:
    def __init__(self):
        self.sockets: dict[str, WebSocket] = {}
        self.names:   dict[str, str]        = {}

    async def connect(self, uid: str, ws: WebSocket, name: str):
        await ws.accept()
        self.sockets[uid] = ws
        self.names[uid]   = name

    def disconnect(self, uid: str):
        self.sockets.pop(uid, None)
        self.names.pop(uid, None)

    @property
    def online(self) -> list[str]:
        return list(self.sockets.keys())

    async def send_to(self, uid: str, data: dict):
        ws = self.sockets.get(uid)
        if ws:
            try:
                await ws.send_json(data)
            except Exception:
                self.disconnect(uid)

    async def broadcast_room(self, room_id: str, data: dict):
        rooms = load("chat_rooms", {})
        for uid in rooms.get(room_id, {}).get("members", []):
            await self.send_to(uid, data)

    async def notify_all(self, data: dict):
        for uid in list(self.sockets.keys()):
            await self.send_to(uid, data)


manager = Manager()


# ── Yordamchi ─────────────────────────────────────────────────────────────────

def ensure_all_room():
    rooms = load("chat_rooms", {})
    if ALL_ROOM_ID not in rooms:
        rooms[ALL_ROOM_ID] = {
            "id": ALL_ROOM_ID, "name": "ALL", "type": "group",
            "members": [], "created_at": datetime.now().isoformat(),
        }
        save("chat_rooms", rooms)


def join_all(uid: str):
    rooms = load("chat_rooms", {})
    if uid not in rooms.get(ALL_ROOM_ID, {}).get("members", []):
        rooms[ALL_ROOM_ID]["members"].append(uid)
        save("chat_rooms", rooms)


def get_or_create_dm(uid1: str, uid2: str) -> dict:
    rooms = load("chat_rooms", {})
    for r in rooms.values():
        if r["type"] == "dm" and set(r["members"]) == {uid1, uid2}:
            return r
    rid  = "dm-" + str(uuid.uuid4())[:8]
    room = {"id": rid, "name": "dm", "type": "dm",
            "members": [uid1, uid2], "created_at": datetime.now().isoformat()}
    rooms[rid] = room
    save("chat_rooms", rooms)
    return room


def new_message(room_id, sender_id, sender_name, content, mtype="text", extra: dict = None) -> dict:
    msgs   = load("chat_messages", {})
    mid    = "m-" + str(uuid.uuid4())[:10]
    msg    = {
        "id": mid, "room_id": room_id,
        "sender_id": sender_id, "sender_name": sender_name,
        "content": content, "type": mtype,
        "timestamp": datetime.now().isoformat(),
        "deleted_for": [],   # user IDs that deleted "for me only"
    }
    if extra:
        msg.update(extra)
    msgs[mid] = msg
    save("chat_messages", msgs)
    return msg


def are_contacts(uid1: str, uid2: str) -> bool:
    contacts = load("chat_contacts", {})
    key = "_".join(sorted([uid1, uid2]))
    return key in contacts


@app.on_event("startup")
async def startup():
    ensure_all_room()
    print("💬 Chat Service v2 ishga tushdi — Port 8005")


# ── Users ─────────────────────────────────────────────────────────────────────

@app.get("/users/{user_id}")
async def get_users(user_id: str):
    accounts = load("guest_accounts", {})
    guests   = [{"id": a["id"], "name": a["name"], "role": "Mehmon"} for a in accounts.values()]
    users    = STAFF_USERS + guests
    result   = []
    for u in users:
        if u["id"] == user_id:
            continue
        result.append({
            **u,
            "online":      u["id"] in manager.online,
            "is_contact":  are_contacts(user_id, u["id"]),
        })
    return result


# ── Rooms ─────────────────────────────────────────────────────────────────────

@app.get("/rooms/{user_id}")
async def get_rooms(user_id: str):
    join_all(user_id)
    rooms = load("chat_rooms", {})
    msgs  = load("chat_messages", {})
    result = []
    for r in rooms.values():
        if user_id not in r.get("members", []):
            continue
        room_msgs = sorted(
            [m for m in msgs.values()
             if m["room_id"] == r["id"] and user_id not in m.get("deleted_for", [])],
            key=lambda x: x["timestamp"]
        )
        last = room_msgs[-1] if room_msgs else None
        result.append({**r, "last_message": last})

    all_rooms   = [r for r in result if r["id"] == ALL_ROOM_ID]
    other_rooms = sorted(
        [r for r in result if r["id"] != ALL_ROOM_ID],
        key=lambda x: x["last_message"]["timestamp"] if x.get("last_message") else x["created_at"],
        reverse=True
    )
    return all_rooms + other_rooms


@app.post("/rooms/dm")
async def create_dm(body: dict):
    u1, u2 = body.get("user1"), body.get("user2")
    if not u1 or not u2:
        raise HTTPException(400, "user1 va user2 kerak")
    room = get_or_create_dm(u1, u2)
    join_all(u1); join_all(u2)
    return room


@app.delete("/rooms/{room_id}")
async def delete_room(room_id: str, user_id: str):
    if room_id == ALL_ROOM_ID:
        raise HTTPException(400, "ALL xonani o'chirib bo'lmaydi")
    rooms = load("chat_rooms", {})
    if room_id not in rooms:
        raise HTTPException(404, "Xona topilmadi")
    room = rooms[room_id]
    if user_id not in room.get("members", []):
        raise HTTPException(403, "Ruxsat yo'q")

    members = room.get("members", [])
    del rooms[room_id]
    save("chat_rooms", rooms)

    # Xona xabarlarini ham o'chirish
    msgs = load("chat_messages", {})
    msgs = {k: v for k, v in msgs.items() if v["room_id"] != room_id}
    save("chat_messages", msgs)

    for uid in members:
        await manager.send_to(uid, {"event": "room_deleted", "room_id": room_id})
    return {"ok": True}


# ── Messages ──────────────────────────────────────────────────────────────────

@app.get("/rooms/{room_id}/messages")
async def get_messages(room_id: str, user_id: str = ""):
    msgs = load("chat_messages", {})
    room_msgs = sorted(
        [m for m in msgs.values()
         if m["room_id"] == room_id
         and user_id not in m.get("deleted_for", [])],
        key=lambda x: x["timestamp"]
    )
    return room_msgs[-100:]


@app.post("/rooms/{room_id}/messages")
async def send_message_rest(room_id: str, body: dict):
    rooms = load("chat_rooms", {})
    if room_id not in rooms:
        raise HTTPException(404, "Xona topilmadi")
    msg = new_message(room_id, body["sender_id"], body["sender_name"],
                      body.get("content",""), body.get("type","text"))
    await manager.broadcast_room(room_id, {"event": "new_message", "message": msg})
    return msg


@app.delete("/rooms/{room_id}/messages/{msg_id}")
async def delete_message(room_id: str, msg_id: str, user_id: str, for_everyone: bool = False):
    msgs = load("chat_messages", {})
    if msg_id not in msgs:
        raise HTTPException(404, "Xabar topilmadi")
    msg = msgs[msg_id]
    if msg["room_id"] != room_id:
        raise HTTPException(400, "Noto'g'ri xona")

    if for_everyone:
        # Hammadan o'chirish — faqat jo'natuvchi qila oladi
        if msg["sender_id"] != user_id:
            raise HTTPException(403, "Faqat o'z xabaringizni o'chirishingiz mumkin")
        del msgs[msg_id]
        save("chat_messages", msgs)
        await manager.broadcast_room(room_id, {
            "event":   "message_deleted",
            "msg_id":  msg_id,
            "room_id": room_id,
        })
    else:
        # Faqat o'zim uchun — eski xabarlarda deleted_for bo'lmasligi mumkin
        if "deleted_for" not in msg:
            msg["deleted_for"] = []
        if user_id not in msg["deleted_for"]:
            msg["deleted_for"].append(user_id)
        msgs[msg_id] = msg
        save("chat_messages", msgs)

    return {"ok": True}


# ── Contacts ──────────────────────────────────────────────────────────────────

@app.post("/contacts/request")
async def contact_request(body: dict):
    from_id   = body.get("from_id")
    from_name = body.get("from_name")
    to_id     = body.get("to_id")

    if are_contacts(from_id, to_id):
        raise HTTPException(400, "Allaqachon kontakt")

    room = get_or_create_dm(from_id, to_id)
    join_all(from_id); join_all(to_id)

    msg = new_message(
        room_id=room["id"],
        sender_id=from_id,
        sender_name=from_name,
        content=f"Kontaktga qo'shish so'rovi",
        mtype="contact_request",
        extra={"from_id": from_id, "to_id": to_id, "status": "pending"},
    )
    await manager.broadcast_room(room["id"], {"event": "new_message", "message": msg})
    return {"ok": True, "room": room, "msg": msg}


@app.post("/contacts/respond")
async def contact_respond(body: dict):
    msg_id  = body.get("msg_id")
    user_id = body.get("user_id")
    accept  = body.get("accept", False)

    msgs = load("chat_messages", {})
    if msg_id not in msgs:
        raise HTTPException(404, "So'rov topilmadi")
    msg = msgs[msg_id]
    if msg.get("type") != "contact_request":
        raise HTTPException(400, "Bu kontakt so'rovi emas")
    if msg.get("to_id") != user_id:
        raise HTTPException(403, "Bu so'rov sizga emas")

    msg["status"] = "accepted" if accept else "declined"
    msgs[msg_id]  = msg
    save("chat_messages", msgs)

    if accept:
        contacts = load("chat_contacts", {})
        key = "_".join(sorted([msg["from_id"], msg["to_id"]]))
        contacts[key] = {
            "user1": msg["from_id"],
            "user2": msg["to_id"],
            "accepted_at": datetime.now().isoformat(),
        }
        save("chat_contacts", contacts)

    await manager.broadcast_room(msg["room_id"], {
        "event":  "contact_responded",
        "msg_id": msg_id,
        "accept": accept,
        "from_id": msg["from_id"],
        "to_id":   msg["to_id"],
    })
    return {"ok": True}


@app.get("/contacts/{user_id}/info/{target_id}")
async def get_contact_info(user_id: str, target_id: str):
    if not are_contacts(user_id, target_id):
        return {"is_contact": False}

    # Mehmon ma'lumotlari
    accounts = load("guest_accounts", {})
    if target_id in accounts:
        a = accounts[target_id]
        info = {"is_contact": True, "name": a["name"],
                "phone": a.get("phone",""), "email": a.get("email","")}
        # Hozir qaysi xonada?
        active_guests = load("guests", {})
        for g in active_guests.values():
            if g.get("name") == a["name"]:
                info["room_number"] = g.get("room_number")
                break
        return info

    # Xodim ma'lumotlari
    staff = next((s for s in STAFF_USERS if s["id"] == target_id), None)
    if staff:
        return {"is_contact": True, "name": staff["name"], "role": staff["role"], "phone": ""}

    return {"is_contact": True}


@app.get("/online")
async def online_users():
    return {"online": manager.online}


# ── WebSocket ─────────────────────────────────────────────────────────────────

@app.websocket("/ws/{user_id}")
async def ws_endpoint(websocket: WebSocket, user_id: str):
    name = websocket.query_params.get("name", "Foydalanuvchi")
    await manager.connect(user_id, websocket, name)
    join_all(user_id)
    await manager.notify_all({"event": "user_online", "user_id": user_id, "name": name})

    try:
        while True:
            data  = await websocket.receive_json()
            event = data.get("event")

            if event == "send_message":
                room_id = data.get("room_id")
                rooms   = load("chat_rooms", {})
                if room_id in rooms and user_id in rooms[room_id].get("members", []):
                    msg = new_message(room_id, user_id, name,
                                      data.get("content",""), data.get("type","text"))
                    await manager.broadcast_room(room_id, {"event": "new_message", "message": msg})

            elif event == "typing":
                room_id = data.get("room_id")
                rooms   = load("chat_rooms", {})
                if room_id in rooms:
                    for uid in rooms[room_id].get("members", []):
                        if uid != user_id:
                            await manager.send_to(uid, {
                                "event": "typing", "room_id": room_id,
                                "user_id": user_id, "name": name,
                            })

    except WebSocketDisconnect:
        manager.disconnect(user_id)
        await manager.notify_all({"event": "user_offline", "user_id": user_id})


@app.get("/health")
async def health():
    return {"status": "ok", "service": "chat", "port": 8005, "online": len(manager.online)}
