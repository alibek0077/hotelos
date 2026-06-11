#!/bin/bash
# HotelOS - Barcha servislarni ishga tushirish

echo "╔══════════════════════════════════════╗"
echo "║     🏨 HotelOS Backend Starting      ║"
echo "╚══════════════════════════════════════╝"

# Data papkasini yaratish
mkdir -p data

# Eski jarayonlarni to'xtatish
pkill -f "uvicorn" 2>/dev/null
sleep 1

# Broker (port 8000) - birinchi ishga tushadi
echo "▶ Broker ishga tushmoqda   → http://localhost:8000"
uvicorn broker.main:app --port 8000 --reload &
sleep 2

# Reception (port 8001)
echo "▶ Reception ishga tushmoqda → http://localhost:8001"
uvicorn reception_service.main:app --port 8001 --reload &
sleep 1

# Housekeeping (port 8002)
echo "▶ Housekeeping ishga tushmoqda → http://localhost:8002"
uvicorn housekeeping_service.main:app --port 8002 --reload &
sleep 1

# Room Service (port 8003)
echo "▶ Room Service ishga tushmoqda → http://localhost:8003"
uvicorn room_service.main:app --port 8003 --reload &
sleep 1

# Maintenance (port 8004)
echo "▶ Maintenance ishga tushmoqda → http://localhost:8004"
uvicorn maintenance_service.main:app --port 8004 --reload &
sleep 1

# Chat Service (port 8005)
echo "▶ Chat Service ishga tushmoqda → http://localhost:8005"
mkdir -p data/uploads
uvicorn chat_service.main:app --port 8005 --reload &

echo ""
echo "✅ Barcha servislar ishga tushdi!"
echo ""
echo "📚 API Docs:"
echo "  Broker      → http://localhost:8000/docs"
echo "  Reception   → http://localhost:8001/docs"
echo "  Housekeeping→ http://localhost:8002/docs"
echo "  Room Service→ http://localhost:8003/docs"
echo "  Maintenance → http://localhost:8004/docs"
echo "  Chat        → http://localhost:8005/docs"
echo ""
echo "🔌 WebSocket: ws://localhost:8000/ws  |  ws://localhost:8005/ws/{user_id}"
echo ""
echo "Barcha servislarni to'xtatish uchun: pkill -f uvicorn"
wait
