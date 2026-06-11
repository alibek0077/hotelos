# """
# HotelOS - PostgreSQL Storage (Supabase)
# JSON o'rniga PostgreSQL ishlatiladi
# """
# import os
# import json
# import datetime
# from typing import Any
# from sqlalchemy import create_engine, text

# # Supabase connection
# DATABASE_URL = os.environ.get(
#     "DATABASE_URL",
#     "postgresql://postgres:Panjiyev12345@db.xquzrpvaifqazvqucfvj.supabase.co:5432/postgres"
# )

# engine = create_engine(DATABASE_URL)


# def _init_tables():
#     """Jadvallarni yaratish — agar mavjud bo'lmasa"""
#     with engine.connect() as conn:
#         conn.execute(text("""
#             CREATE TABLE IF NOT EXISTS hotelos_store (
#                 name    TEXT NOT NULL,
#                 key     TEXT NOT NULL,
#                 value   JSONB NOT NULL,
#                 PRIMARY KEY (name, key)
#             )
#         """))
#         conn.commit()
#     print("✅ PostgreSQL jadval tayyor")


# def load(name: str, default: Any = None) -> Any:
#     """Jadvaldan ma'lumot yuklash"""
#     with engine.connect() as conn:
#         rows = conn.execute(
#             text("SELECT key, value FROM hotelos_store WHERE name = :name"),
#             {"name": name}
#         ).fetchall()

#     if not rows:
#         return default if default is not None else {}

#     return {row[0]: row[1] for row in rows}


# def save(name: str, data: dict) -> None:
#     """Ma'lumotni jadvalga saqlash"""
#     if not isinstance(data, dict):
#         return

#     with engine.connect() as conn:
#         # Mavjud kalitlarni o'chirish
#         current_keys = list(data.keys())
#         if current_keys:
#             conn.execute(
#                 text("DELETE FROM hotelos_store WHERE name = :name AND key != ALL(:keys)"),
#                 {"name": name, "keys": current_keys}
#             )
#         else:
#             conn.execute(
#                 text("DELETE FROM hotelos_store WHERE name = :name"),
#                 {"name": name}
#             )

#         # Yangi ma'lumotlarni saqlash
#         for key, value in data.items():
#             conn.execute(
#                 text("""
#                     INSERT INTO hotelos_store (name, key, value)
#                     VALUES (:name, :key, :value::jsonb)
#                     ON CONFLICT (name, key)
#                     DO UPDATE SET value = EXCLUDED.value
#                 """),
#                 {"name": name, "key": str(key), "value": json.dumps(value)}
#             )
#         conn.commit()


# def seed_rooms():
#     """120 xona, 6 qavat"""
#     existing = load("rooms", {})
#     if existing:
#         print(f"✅ {len(existing)} ta xona allaqachon mavjud")
#         return

#     FLOOR_PATTERN = (
#         ["single"] * 8 +
#         ["double"] * 6 +
#         ["suite"]  * 4 +
#         ["accessible"] * 2
#     )

#     rooms = {}
#     base_time = datetime.datetime(2025, 1, 1, 8, 0, 0)
#     counter = 0

#     for floor in range(1, 7):
#         for pos in range(1, 21):
#             room_num = f"{floor}{pos:02d}"
#             rtype    = FLOOR_PATTERN[pos - 1]
#             cleaned  = (base_time + datetime.timedelta(hours=counter)).isoformat()
#             rooms[room_num] = {
#                 "room_number":   room_num,
#                 "floor":         floor,
#                 "room_type":     rtype,
#                 "status":        "clean",
#                 "guest_id":      None,
#                 "cleaned_at":    cleaned,
#                 "near_elevator": (pos == 1),
#                 "near_stairs":   (pos == 20),
#             }
#             counter += 1

#     save("rooms", rooms)
#     print(f"✅ {len(rooms)} ta xona Supabase ga yuklandi")


# def seed_technicians():
#     """4 ta texnik"""
#     existing = load("technicians", {})
#     if existing:
#         return

#     technicians = {
#         "T001": {"id": "T001", "name": "Alisher Texnik", "busy": False},
#         "T002": {"id": "T002", "name": "Bobur Texnik",   "busy": False},
#         "T003": {"id": "T003", "name": "Sardor Texnik",  "busy": False},
#         "T004": {"id": "T004", "name": "Jasur Texnik",   "busy": False},
#     }
#     save("technicians", technicians)
#     print("✅ 4 ta texnik Supabase ga yuklandi")


# # Startup
# _init_tables()
# seed_rooms()
# seed_technicians()


"""
HotelOS - PostgreSQL Storage (Supabase)
JSON o'rniga PostgreSQL ishlatiladi
"""
import os
import json
import datetime
from typing import Any
from sqlalchemy import create_engine, text

# Supabase connection
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://postgres:Panjiyev12345@db.xquzrpvaifqazvqucfvj.supabase.co:5432/postgres"
)

engine = create_engine(DATABASE_URL)


def _init_tables():
    """Jadvallarni yaratish — agar mavjud bo'lmasa"""
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS hotelos_store (
                name    TEXT NOT NULL,
                key     TEXT NOT NULL,
                value   JSONB NOT NULL,
                PRIMARY KEY (name, key)
            )
        """))
        conn.commit()
    print("✅ PostgreSQL jadval tayyor")


def load(name: str, default: Any = None) -> Any:
    """Jadvaldan ma'lumot yuklash"""
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT key, value FROM hotelos_store WHERE name = :name"),
            {"name": name}
        ).fetchall()

    if not rows:
        return default if default is not None else {}

    return {row[0]: row[1] for row in rows}


def save(name: str, data: dict) -> None:
    """Ma'lumotni PostgreSQL ga saqlash"""
    if not isinstance(data, dict):
        return

    with engine.begin() as conn:

        # Eski yozuvlarni o'chirish
        conn.execute(
            text("DELETE FROM hotelos_store WHERE name = :name"),
            {"name": name}
        )

        # Yangi yozuvlarni qo'shish
        for key, value in data.items():
            conn.execute(
                text("""
                    INSERT INTO hotelos_store (name, key, value)
                    VALUES (:name, :key, CAST(:value AS JSONB))
                """),
                {
                    "name": name,
                    "key": str(key),
                    "value": json.dumps(value)
                }
            )


def seed_rooms():
    """120 xona, 6 qavat"""
    existing = load("rooms", {})
    if existing:
        print(f"✅ {len(existing)} ta xona allaqachon mavjud")
        return

    FLOOR_PATTERN = (
        ["single"] * 8 +
        ["double"] * 6 +
        ["suite"] * 4 +
        ["accessible"] * 2
    )

    rooms = {}
    base_time = datetime.datetime(2025, 1, 1, 8, 0, 0)
    counter = 0

    for floor in range(1, 7):
        for pos in range(1, 21):
            room_num = f"{floor}{pos:02d}"
            rtype = FLOOR_PATTERN[pos - 1]
            cleaned = (
                base_time + datetime.timedelta(hours=counter)).isoformat()
            rooms[room_num] = {
                "room_number":   room_num,
                "floor":         floor,
                "room_type":     rtype,
                "status":        "clean",
                "guest_id":      None,
                "cleaned_at":    cleaned,
                "near_elevator": (pos == 1),
                "near_stairs":   (pos == 20),
            }
            counter += 1

    save("rooms", rooms)
    print(f"✅ {len(rooms)} ta xona Supabase ga yuklandi")


def seed_technicians():
    """4 ta texnik"""
    existing = load("technicians", {})
    if existing:
        return

    technicians = {
        "T001": {"id": "T001", "name": "Alisher Texnik", "busy": False},
        "T002": {"id": "T002", "name": "Bobur Texnik",   "busy": False},
        "T003": {"id": "T003", "name": "Sardor Texnik",  "busy": False},
        "T004": {"id": "T004", "name": "Jasur Texnik",   "busy": False},
    }
    save("technicians", technicians)
    print("✅ 4 ta texnik Supabase ga yuklandi")


# # Startup
# _init_tables()
# seed_rooms()
# seed_technicians()
