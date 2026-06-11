"""
HotelOS - Custom Message Broker
Servislar o'rtasida xabar almashish + WebSocket broadcast
Port: 8000
"""
import asyncio
import json
from collections import defaultdict
from datetime import datetime
from typing import Callable

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="HotelOS Broker", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── WebSocket Manager ────────────────────────────────────────────────────────

class ConnectionManager:
    """Barcha ulangan dashboard mijozlarini boshqarish"""

    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
        print(f"🔌 Dashboard ulandi. Jami: {len(self.active)}")

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)
        print(f"🔌 Dashboard uzildi. Jami: {len(self.active)}")

    async def broadcast(self, message: dict):
        """Barcha ulangan dashboardlarga xabar yuborish"""
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


# ─── Pub/Sub Broker ───────────────────────────────────────────────────────────

class Broker:
    """Oddiy in-memory Pub/Sub broker"""

    def __init__(self):
        # topic -> list of async callback functions
        self._subscribers: dict[str, list[Callable]] = defaultdict(list)
        self._history: list[dict] = []  # oxirgi 100 ta event

    def subscribe(self, topic: str, callback: Callable):
        self._subscribers[topic].append(callback)
        print(f"📡 Subscribe: {topic}")

    async def publish(self, topic: str, payload: dict):
        event = {
            "type": topic,
            "payload": payload,
            "timestamp": datetime.now().isoformat(),
        }
        self._history.append(event)
        if len(self._history) > 100:
            self._history.pop(0)

        print(f"📨 Event: {topic} → {payload}")

        # 1. Servis subscriber'lariga yuborish
        for cb in self._subscribers.get(topic, []):
            try:
                await cb(payload)
            except Exception as e:
                print(f"❌ Subscriber xato: {e}")

        # 2. Dashboard'ga WebSocket orqali broadcast
        await manager.broadcast(event)

    def get_history(self, limit: int = 50) -> list:
        return self._history[-limit:]


broker = Broker()


# ─── HTTP Endpoints (servislar broker'ga publish qilish uchun) ────────────────

class PublishRequest(BaseModel):
    topic: str
    payload: dict


@app.post("/publish")
async def publish_event(req: PublishRequest):
    """Istalgan servis shu endpoint orqali event publish qiladi"""
    await broker.publish(req.topic, req.payload)
    return {"ok": True, "topic": req.topic}


@app.get("/events")
async def get_events(limit: int = 50):
    """Oxirgi eventlar tarixi"""
    return broker.get_history(limit)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "broker",
        "connected_dashboards": len(manager.active),
    }


# ─── WebSocket Endpoint ───────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Dashboard shu endpoint'ga ulanadi.
    Har bir yangi event real vaqtda yuboriladi.
    """
    await manager.connect(websocket)
    
    # Ulanishda oxirgi 20 ta eventni yuborish (initial state)
    history = broker.get_history(20)
    await websocket.send_json({
        "type": "connection_established",
        "payload": {"history": history},
        "timestamp": datetime.now().isoformat(),
    })

    try:
        while True:
            # Dashboard'dan ping kelishini kutish (ulanishni tirik saqlash)
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ─── Startup ──────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    print("🚀 HotelOS Broker ishga tushdi — Port 8000")
    print("📡 WebSocket: ws://localhost:8000/ws")
    print("📮 Publish: POST http://localhost:8000/publish")
