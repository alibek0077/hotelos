"""
HotelOS - Shared Models
Barcha servislar uchun umumiy ma'lumot modellari
"""
from enum import Enum
from typing import Optional
from pydantic import BaseModel
from datetime import datetime


# ─── ENUMS ───────────────────────────────────────────────────────────────────

class RoomType(str, Enum):
    SINGLE = "single"
    DOUBLE = "double"
    SUITE = "suite"
    ACCESSIBLE = "accessible"

class RoomStatus(str, Enum):
    CLEAN = "clean"
    DIRTY = "dirty"
    CLEANING = "cleaning"
    OCCUPIED = "occupied"
    MAINTENANCE = "maintenance"

class OrderStatus(str, Enum):
    RECEIVED = "received"
    PREPARING = "preparing"
    DELIVERING = "delivering"
    DELIVERED = "delivered"

class MaintenancePriority(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"

class MaintenanceStatus(str, Enum):
    OPEN = "open"
    ASSIGNED = "assigned"
    RESOLVED = "resolved"

class EventType(str, Enum):
    ROOM_STATUS_CHANGED = "room_status_changed"
    GUEST_CHECKED_IN    = "guest_checked_in"
    GUEST_CHECKED_OUT   = "guest_checked_out"
    ROOM_ORDER_UPDATED  = "room_order_updated"
    MAINTENANCE_UPDATED = "maintenance_updated"
    CLEANING_ASSIGNED   = "cleaning_assigned"


# ─── ROOM MODELS ─────────────────────────────────────────────────────────────

class Room(BaseModel):
    room_number: str
    floor: int
    room_type: RoomType
    status: RoomStatus = RoomStatus.CLEAN
    guest_id: Optional[str] = None
    cleaned_at: Optional[str] = None
    near_elevator: bool = False
    near_stairs: bool = False

class RoomAssignRequest(BaseModel):
    guest_name: str
    room_type: RoomType
    floor_preference: Optional[int] = None
    near_elevator: bool = False
    near_stairs: bool = False
    nights: int = 1
    guest_account_id: Optional[str] = None   # Ro'yxatdan o'tgan mehmon ID

class CheckInResponse(BaseModel):
    success: bool
    guest_id: Optional[str] = None
    room_number: Optional[str] = None
    message: str

class CheckOutRequest(BaseModel):
    room_number: str

class CheckOutResponse(BaseModel):
    success: bool
    room_number: str
    guest_name: str
    nights: int
    room_charge: float
    order_charges: float
    total: float
    message: str


# ─── GUEST MODELS ────────────────────────────────────────────────────────────

class Guest(BaseModel):
    id: str
    name: str
    room_number: str
    room_type: RoomType
    floor: int
    check_in_time: str
    nights: int
    orders: list = []

class GuestRegisterRequest(BaseModel):
    name: str
    email: str
    phone: str
    password: str

class GuestLoginRequest(BaseModel):
    email: str
    password: str


# ─── ROOM SERVICE MODELS ─────────────────────────────────────────────────────

class OrderItem(BaseModel):
    name: str
    price: float
    quantity: int = 1

class RoomOrderRequest(BaseModel):
    room_number: str
    items: list[OrderItem]

class RoomOrder(BaseModel):
    id: str
    room_number: str
    items: list[OrderItem]
    status: OrderStatus = OrderStatus.RECEIVED
    total: float
    created_at: str


# ─── MAINTENANCE MODELS ──────────────────────────────────────────────────────

class MaintenanceRequest(BaseModel):
    room_number: str
    description: str
    priority: MaintenancePriority = MaintenancePriority.NORMAL

class MaintenanceTicket(BaseModel):
    id: str
    room_number: str
    description: str
    priority: MaintenancePriority
    status: MaintenanceStatus = MaintenanceStatus.OPEN
    assigned_to: Optional[str] = None
    created_at: str
    resolved_at: Optional[str] = None


# ─── EVENT MODEL ─────────────────────────────────────────────────────────────

class Event(BaseModel):
    type: EventType
    payload: dict
    timestamp: str = ""

    def __init__(self, **data):
        if not data.get("timestamp"):
            data["timestamp"] = datetime.now().isoformat()
        super().__init__(**data)
