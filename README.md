# 🏨 HotelOS Backend — API Documentation

## Arxitektura

```
React Frontend
      │
      ├── REST API calls ──────────────────────────────┐
      │                                                 │
      └── WebSocket ──► BROKER (:8000) ◄──────────────┤
                            │                          │
                    Event Publish/Subscribe            │
                            │                         │
              ┌─────────────┼─────────────┐           │
              ▼             ▼             ▼           ▼
        Reception      Housekeeping  Room Service  Maintenance
         (:8001)          (:8002)      (:8003)       (:8004)
```

## O'rnatish

```bash
cd hotelos
pip install -r requirements.txt
chmod +x start.sh
./start.sh
```

## Portlar

| Servis | Port | API Docs |
|--------|------|----------|
| Broker (WebSocket) | 8000 | http://localhost:8000/docs |
| Reception | 8001 | http://localhost:8001/docs |
| Housekeeping | 8002 | http://localhost:8002/docs |
| Room Service | 8003 | http://localhost:8003/docs |
| Maintenance | 8004 | http://localhost:8004/docs |

---

## 🔌 WebSocket (Real-time Dashboard)

```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onopen = () => {
  console.log('Ulandi!');
  // Har 30 sekundda ping
  setInterval(() => ws.send('ping'), 30000);
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log(data.type, data.payload);
  // Event turlari (quyida)
};
```

### WebSocket Event Turlari

```typescript
type EventType =
  | 'connection_established'   // Ulanishda — history bilan
  | 'room_status_changed'      // Xona holati o'zgardi
  | 'guest_checked_in'         // Mehmon check-in qildi
  | 'guest_checked_out'        // Mehmon check-out qildi
  | 'room_order_updated'       // Buyurtma holati o'zgardi
  | 'maintenance_updated'      // Texnik muammo yangilandi
  | 'cleaning_assigned'        // Xona tozalashga tayinlandi
  | 'pong'                     // Ping javobi
```

### Event Payload Misollari

```json
// room_status_changed
{
  "type": "room_status_changed",
  "payload": {
    "room_number": "204",
    "old_status": "occupied",
    "new_status": "dirty"
  },
  "timestamp": "2025-06-01T10:00:00"
}

// guest_checked_in
{
  "type": "guest_checked_in",
  "payload": {
    "guest_id": "A1B2C3D4",
    "guest_name": "Sardor Panjiyev",
    "room_number": "203",
    "room_type": "suite",
    "floor": 2,
    "nights": 3
  }
}

// room_order_updated
{
  "type": "room_order_updated",
  "payload": {
    "order_id": "ORD-A1B2C3",
    "room_number": "301",
    "status": "delivering",
    "total": 24.50
  }
}
```

---

## 🏨 Reception Service — Port 8001

### Check-in
```
POST /checkin
```
```json
// Request
{
  "guest_name": "Sardor Panjiyev",
  "room_type": "double",        // single | double | suite | accessible
  "floor_preference": 2,        // ixtiyoriy
  "near_elevator": false,       // ixtiyoriy
  "near_stairs": false,         // ixtiyoriy
  "nights": 3
}

// Response (muvaffaqiyatli)
{
  "success": true,
  "guest_id": "A1B2C3D4",
  "room_number": "204",
  "message": "✅ Sardor Panjiyev — 204-xonaga joylashtirildi"
}

// Response (xona yo'q)
{
  "success": false,
  "guest_id": null,
  "room_number": null,
  "message": "Afsuski, 'double' turidagi bo'sh xona mavjud emas."
}
```

### Check-out
```
POST /checkout
```
```json
// Request
{ "room_number": "204" }

// Response
{
  "success": true,
  "room_number": "204",
  "guest_name": "Sardor Panjiyev",
  "nights": 3,
  "room_charge": 360.00,
  "order_charges": 24.50,
  "total": 384.50,
  "message": "✅ Sardor Panjiyev check-out qildi. Jami: $384.50"
}
```

### Barcha Xonalar
```
GET /rooms
```
```json
// Response
[
  {
    "room_number": "101",
    "floor": 1,
    "room_type": "single",
    "status": "clean",          // clean | dirty | cleaning | occupied | maintenance
    "guest_id": null,
    "guest_name": null,
    "cleaned_at": "2025-01-01T08:00:00",
    "near_elevator": false,
    "near_stairs": true
  }
]
```

### Faol Mehmonlar
```
GET /guests
```

---

## 🧹 Housekeeping Service — Port 8002

### Xona Holatini Yangilash
```
POST /update-status
```
```json
// Request
{
  "room_number": "204",
  "new_status": "cleaning"   // cleaning | clean | maintenance
}
```

### Bo'shatilgan Xonani Navbatga Qo'shish
```
POST /room-vacated
```
```json
{ "room_number": "204" }
```

### Tozalash Navbati
```
GET /queue
```
```json
{
  "queue": [
    {
      "room_number": "204",
      "floor": 2,
      "room_type": "double",
      "status": "dirty"
    }
  ],
  "total": 1
}
```

---

## 🍽️ Room Service — Port 8003

### Menu
```
GET /menu
```
```json
{
  "coffee":    { "name": "Qahva",     "price": 4.50 },
  "tea":       { "name": "Choy",      "price": 3.00 },
  "sandwich":  { "name": "Sandvich",  "price": 8.00 },
  ...
}
```

### Buyurtma Berish
```
POST /order
```
```json
// Request
{
  "room_number": "301",
  "items": [
    { "name": "Qahva",    "price": 4.50, "quantity": 2 },
    { "name": "Sandvich", "price": 8.00, "quantity": 1 }
  ]
}

// Response
{
  "ok": true,
  "order_id": "ORD-A1B2C3",
  "total": 17.00,
  "order": { ... }
}
```

### Buyurtma Holatini Oldinga Siljitish
```
PATCH /order/{order_id}/next
```
> received → preparing → delivering → delivered

### Faol Buyurtmalar
```
GET /orders/active
GET /orders?room_number=301
```

---

## 🔧 Maintenance Service — Port 8004

### Muammo Bildirish
```
POST /report
```
```json
// Request
{
  "room_number": "115",
  "description": "Dush buzilgan",
  "priority": "critical"    // critical | high | normal | low
}

// Response
{
  "ok": true,
  "ticket_id": "TKT-X1Y2Z3",
  "priority": "critical",
  "assigned_to": "Alisher Texnik",
  "status": "assigned"
}
```

### Tiketni Hal Etilgan Deb Belgilash
```
PATCH /ticket/{ticket_id}/resolve
```

### Ustuvorlik Navbati
```
GET /queue
```

### Barcha Tiketlar
```
GET /tickets?status=open
GET /tickets?status=assigned
GET /tickets?status=resolved
```

### Texniklar Holati
```
GET /technicians
```

---

## 📊 Xona Statuslari

| Status | Ma'nosi | Kimga ko'rinadi |
|--------|---------|-----------------|
| `clean` | Toza, tayinlashga tayyor | Reception, Dashboard |
| `occupied` | Band (mehmon bor) | Dashboard |
| `dirty` | Iflos (check-out bo'ldi) | Housekeeping |
| `cleaning` | Tozalanmoqda | Housekeeping, Dashboard |
| `maintenance` | Texnik xizmatda | Maintenance, Dashboard |

## 📊 Buyurtma Statuslari

`received` → `preparing` → `delivering` → `delivered`

## 📊 Texnik Tiket Statuslari

`open` → `assigned` → `resolved`

---

## React uchun Tavsiya Etiladigan State Struktura

```typescript
interface AppState {
  rooms: Room[];
  guests: Guest[];
  activeOrders: Order[];
  maintenanceQueue: Ticket[];
  cleaningQueue: string[];
  events: Event[];   // WebSocket orqali keladi
}
```

## CORS
Barcha servislar `*` uchun CORS ochiq. Development uchun muammo yo'q.
