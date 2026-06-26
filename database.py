"""
NEXORA GUILD — Database Modul
==============================
SQLite orqali barcha ma'lumotlarni boshqarish.
Jadvallar: users, specialists, orders, reviews, notifications

Har bir funksiya alohida connection ochib yopadi (thread-safe, oddiy va barqaror).
"""

import sqlite3
from datetime import datetime, timedelta
from config import DB_NAME


# ==========================================================
# ULANISH YORDAMCHISI
# ==========================================================

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


# ==========================================================
# JADVALLARNI YARATISH
# ==========================================================

def init_db():
    """Bot birinchi marta ishga tushganda barcha jadvallarni yaratadi."""
    conn = get_connection()
    cur = conn.cursor()

    # ---------------- USERS ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            tg_id INTEGER UNIQUE NOT NULL,
            fullname TEXT,
            username TEXT,
            role TEXT DEFAULT 'user',
            language TEXT DEFAULT 'uz',
            referral_code TEXT,
            referred_by INTEGER,
            referral_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------------- SPECIALISTS ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS specialists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER UNIQUE NOT NULL,
            fullname TEXT,
            phone TEXT,
            specialty TEXT,
            experience TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------------- ORDERS ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER NOT NULL,
            service TEXT,
            phone TEXT,
            description TEXT,
            status TEXT DEFAULT 'pending',
            assigned_specialist INTEGER,
            rating_requested INTEGER DEFAULT 0,
            ai_suggestion TEXT,
            ai_price_estimate TEXT,
            payment_status TEXT DEFAULT 'unpaid',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------------- REVIEWS ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER UNIQUE NOT NULL,
            client_id INTEGER NOT NULL,
            specialist_tg_id INTEGER,
            rating INTEGER CHECK(rating BETWEEN 1 AND 5),
            comment TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------------- NOTIFICATIONS ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            tg_id INTEGER PRIMARY KEY,
            new_specialists INTEGER DEFAULT 1,
            promotions INTEGER DEFAULT 1,
            order_updates INTEGER DEFAULT 1
        )
    """)

    # ---------------- PAYMENTS ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            client_id INTEGER NOT NULL,
            amount TEXT,
            provider TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------------- CHAT MESSAGES (mijoz <-> mutaxassis anonim chat) ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            sender_role TEXT,
            text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------------- CHAT SESSIONS (faol chat holatini saqlash) ----------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_sessions (
            tg_id INTEGER PRIMARY KEY,
            active_order_id INTEGER,
            role TEXT
        )
    """)

    conn.commit()

    # ---------------- AVTOMATIK MIGRATSIYA ----------------
    # Agar bot eski versiyada yaratilgan database ustida ishlayotgan bo'lsa
    # (masalan 'language' ustuni hali yo'q), shu yerda yetishmagan ustunlar
    # avtomatik qo'shiladi. Bu mavjud ma'lumotlarni (foydalanuvchilar,
    # buyurtmalar) o'chirmasdan, eski bazani yangi kod bilan moslashtiradi.
    _migrate_missing_columns(cur, conn)

    conn.close()


def _migrate_missing_columns(cur, conn):
    """Har bir jadval uchun kerakli ustunlarni tekshirib, yetishmaganlarini qo'shadi."""
    required_columns = {
        "users": [
            ("language", "TEXT DEFAULT 'uz'"),
        ],
        "orders": [
            ("ai_suggestion", "TEXT"),
            ("ai_price_estimate", "TEXT"),
            ("payment_status", "TEXT DEFAULT 'unpaid'"),
        ],
    }

    for table, columns in required_columns.items():
        cur.execute(f"PRAGMA table_info({table})")
        existing_columns = {row[1] for row in cur.fetchall()}

        for col_name, col_def in columns:
            if col_name not in existing_columns:
                try:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
                    logger_migration(f"✅ Migratsiya: '{table}' jadvaliga '{col_name}' ustuni qo'shildi.")
                except Exception as e:
                    logger_migration(f"⚠️ Migratsiya xatosi ({table}.{col_name}): {e}")

    conn.commit()


def logger_migration(message: str):
    """Migratsiya xabarlarini konsolga chiqaradi (oddiy print, alohida logger shart emas)."""
    print(message)


# ==========================================================
# USERS
# ==========================================================

def add_user(tg_id, fullname, username, referred_by=None, language="uz"):
    """Yangi foydalanuvchi qo'shadi. Agar mavjud bo'lsa, hech narsa qilmaydi.
    Qaytaradi: (is_new: bool, order_number: int yoki None)"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT tg_id FROM users WHERE tg_id = ?", (tg_id,))
    existing = cur.fetchone()

    if existing:
        conn.close()
        return False, None

    referral_code = f"REF{str(tg_id)[-6:]}"

    cur.execute("""
        INSERT INTO users (tg_id, fullname, username, referral_code, referred_by, language)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (tg_id, fullname, username, referral_code, referred_by, language))

    # Bildirishnoma sozlamalarini default qiymat bilan yaratamiz
    cur.execute("""
        INSERT OR IGNORE INTO notifications (tg_id) VALUES (?)
    """, (tg_id,))

    # Agar referral orqali kelgan bo'lsa, taklif qiluvchining hisobini oshiramiz
    if referred_by:
        cur.execute("""
            UPDATE users SET referral_count = referral_count + 1 WHERE tg_id = ?
        """, (referred_by,))

    conn.commit()

    cur.execute("SELECT COUNT(*) as cnt FROM users")
    order_number = cur.fetchone()["cnt"]

    conn.close()
    return True, order_number


def get_user(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE tg_id = ?", (tg_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def is_admin(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT role FROM users WHERE tg_id = ?", (tg_id,))
    row = cur.fetchone()
    conn.close()
    return bool(row and row["role"] == "admin")


def add_admin(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE users SET role = 'admin' WHERE tg_id = ?", (tg_id,))
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def remove_admin(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE users SET role = 'user' WHERE tg_id = ?", (tg_id,))
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def get_all_admins():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT tg_id, fullname, username FROM users WHERE role = 'admin'")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_user_ids(only_notif_field=None):
    """Broadcast uchun barcha foydalanuvchilar ID sini qaytaradi.
    Agar only_notif_field berilsa (masalan 'promotions'), faqat shu turdagi
    bildirishnomani yoqgan foydalanuvchilarni qaytaradi."""
    conn = get_connection()
    cur = conn.cursor()
    if only_notif_field:
        cur.execute(f"""
            SELECT u.tg_id FROM users u
            JOIN notifications n ON u.tg_id = n.tg_id
            WHERE n.{only_notif_field} = 1
        """)
    else:
        cur.execute("SELECT tg_id FROM users")
    rows = cur.fetchall()
    conn.close()
    return [r["tg_id"] for r in rows]


def count_users():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as cnt FROM users")
    cnt = cur.fetchone()["cnt"]
    conn.close()
    return cnt


def count_users_today():
    conn = get_connection()
    cur = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    cur.execute("SELECT COUNT(*) as cnt FROM users WHERE DATE(created_at) = ?", (today,))
    cnt = cur.fetchone()["cnt"]
    conn.close()
    return cnt


# ==========================================================
# SPECIALISTS
# ==========================================================

def add_specialist_application(tg_id, fullname, phone, specialty, experience):
    """Mutaxassislikka ariza qo'shadi. Agar allaqachon ariza bo'lsa, qayta qo'shmaydi."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, status FROM specialists WHERE tg_id = ?", (tg_id,))
    existing = cur.fetchone()
    if existing:
        conn.close()
        return False, existing["status"]

    cur.execute("""
        INSERT INTO specialists (tg_id, fullname, phone, specialty, experience, status)
        VALUES (?, ?, ?, ?, ?, 'pending')
    """, (tg_id, fullname, phone, specialty, experience))
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return True, new_id


def get_specialist_by_tg_id(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM specialists WHERE tg_id = ?", (tg_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_specialist_by_id(spec_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM specialists WHERE id = ?", (spec_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def update_specialist_status(spec_id, status):
    """status: 'accepted' yoki 'rejected'"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE specialists SET status = ? WHERE id = ?", (status, spec_id))
    conn.commit()
    conn.close()


def count_specialists():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT status, COUNT(*) as cnt FROM specialists GROUP BY status")
    rows = cur.fetchall()
    conn.close()
    result = {"pending": 0, "accepted": 0, "rejected": 0}
    for r in rows:
        result[r["status"]] = r["cnt"]
    result["total"] = sum(result.values())
    return result


def count_specialists_today():
    conn = get_connection()
    cur = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    cur.execute("SELECT COUNT(*) as cnt FROM specialists WHERE DATE(created_at) = ?", (today,))
    cnt = cur.fetchone()["cnt"]
    conn.close()
    return cnt


def get_specialists_page(page=0, per_page=5):
    """Tasdiqlangan mutaxassislarni reyting bo'yicha tartiblab, sahifalab qaytaradi.
    Qaytaradi: (specialists_list, total_count)"""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT s.id, s.tg_id, s.fullname, s.specialty,
               COALESCE(AVG(r.rating), 0) as avg_rating,
               COUNT(r.id) as review_count
        FROM specialists s
        LEFT JOIN reviews r ON s.tg_id = r.specialist_tg_id
        WHERE s.status = 'accepted'
        GROUP BY s.tg_id
        ORDER BY avg_rating DESC, review_count DESC
        LIMIT ? OFFSET ?
    """, (per_page, page * per_page))
    rows = cur.fetchall()

    cur.execute("SELECT COUNT(*) as cnt FROM specialists WHERE status = 'accepted'")
    total = cur.fetchone()["cnt"]

    conn.close()
    return [dict(r) for r in rows], total


# ==========================================================
# ORDERS
# ==========================================================

def add_order(client_id, service, phone, description):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO orders (client_id, service, phone, description, status)
        VALUES (?, ?, ?, ?, 'pending')
    """, (client_id, service, phone, description))
    conn.commit()
    order_id = cur.lastrowid
    conn.close()
    return order_id


def get_order(order_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def update_order_status(order_id, status):
    """status: 'accepted' yoki 'rejected'"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    conn.commit()
    conn.close()


def mark_rating_requested(order_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE orders SET rating_requested = 1 WHERE id = ?", (order_id,))
    conn.commit()
    conn.close()


def get_user_orders(client_id, limit=5):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM orders
        WHERE client_id = ?
        ORDER BY id DESC
        LIMIT ?
    """, (client_id, limit))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_orders(limit=10):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM orders
        ORDER BY id DESC
        LIMIT ?
    """, (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_orders():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as cnt FROM orders")
    cnt = cur.fetchone()["cnt"]
    conn.close()
    return cnt


def count_orders_today():
    conn = get_connection()
    cur = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    cur.execute("SELECT COUNT(*) as cnt FROM orders WHERE DATE(created_at) = ?", (today,))
    cnt = cur.fetchone()["cnt"]
    conn.close()
    return cnt


def get_orders_pending_rating():
    """24 soat oldin 'accepted' bo'lgan, lekin hali reyting so'ralmagan buyurtmalar."""
    conn = get_connection()
    cur = conn.cursor()
    cutoff = (datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        SELECT * FROM orders
        WHERE status = 'accepted'
          AND rating_requested = 0
          AND created_at <= ?
    """, (cutoff,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ==========================================================
# REVIEWS
# ==========================================================

def add_review(order_id, client_id, specialist_tg_id, rating, comment=None):
    """Reyting qo'shadi. Agar shu order_id uchun allaqachon baho bo'lsa, False qaytaradi."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id FROM reviews WHERE order_id = ?", (order_id,))
    if cur.fetchone():
        conn.close()
        return False

    cur.execute("""
        INSERT INTO reviews (order_id, client_id, specialist_tg_id, rating, comment)
        VALUES (?, ?, ?, ?, ?)
    """, (order_id, client_id, specialist_tg_id, rating, comment))
    conn.commit()
    conn.close()
    return True


def get_specialist_avg_rating(specialist_tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT COALESCE(AVG(rating), 0) as avg_rating, COUNT(*) as cnt
        FROM reviews WHERE specialist_tg_id = ?
    """, (specialist_tg_id,))
    row = cur.fetchone()
    conn.close()
    return row["avg_rating"], row["cnt"]


def get_overall_avg_rating():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COALESCE(AVG(rating), 0) as avg_rating FROM reviews")
    avg = cur.fetchone()["avg_rating"]
    conn.close()
    return round(avg, 1)


# ==========================================================
# NOTIFICATIONS
# ==========================================================

def get_notification_settings(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM notifications WHERE tg_id = ?", (tg_id,))
    row = cur.fetchone()
    if not row:
        cur.execute("INSERT OR IGNORE INTO notifications (tg_id) VALUES (?)", (tg_id,))
        conn.commit()
        cur.execute("SELECT * FROM notifications WHERE tg_id = ?", (tg_id,))
        row = cur.fetchone()
    conn.close()
    return dict(row)


def toggle_notification(tg_id, field):
    """field: 'new_specialists', 'promotions' yoki 'order_updates'"""
    allowed_fields = {"new_specialists", "promotions", "order_updates"}
    if field not in allowed_fields:
        return None

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO notifications (tg_id) VALUES (?)", (tg_id,))
    cur.execute(f"SELECT {field} FROM notifications WHERE tg_id = ?", (tg_id,))
    current = cur.fetchone()[field]
    new_value = 0 if current == 1 else 1
    cur.execute(f"UPDATE notifications SET {field} = ? WHERE tg_id = ?", (new_value, tg_id))
    conn.commit()
    conn.close()
    return new_value


# ==========================================================
# TIL (LANGUAGE)
# ==========================================================

def set_user_language(tg_id, language):
    """language: 'uz', 'ru' yoki 'en'"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE users SET language = ? WHERE tg_id = ?", (language, tg_id))
    conn.commit()
    conn.close()


def get_user_language(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT language FROM users WHERE tg_id = ?", (tg_id,))
    row = cur.fetchone()
    conn.close()
    return row["language"] if row and row["language"] else "uz"


# ==========================================================
# AI TAVSIYA
# ==========================================================

def save_ai_suggestion(order_id, suggestion_text, price_estimate=None):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE orders SET ai_suggestion = ?, ai_price_estimate = ? WHERE id = ?",
        (suggestion_text, price_estimate, order_id)
    )
    conn.commit()
    conn.close()


# ==========================================================
# TO'LOVLAR (PAYMENTS)
# ==========================================================

def add_payment(order_id, client_id, amount, provider):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO payments (order_id, client_id, amount, provider, status)
        VALUES (?, ?, ?, ?, 'pending')
    """, (order_id, client_id, amount, provider))
    conn.commit()
    payment_id = cur.lastrowid
    conn.close()
    return payment_id


def update_payment_status(payment_id, status):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE payments SET status = ? WHERE id = ?", (status, payment_id))
    if status == "paid":
        cur.execute("SELECT order_id FROM payments WHERE id = ?", (payment_id,))
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE orders SET payment_status = 'paid' WHERE id = ?", (row["order_id"],))
    conn.commit()
    conn.close()


def get_payment(payment_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM payments WHERE id = ?", (payment_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ==========================================================
# ANONIM CHAT (MIJOZ <-> MUTAXASSIS)
# ==========================================================

def start_chat_session(tg_id, order_id, role):
    """role: 'client' yoki 'specialist'"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO chat_sessions (tg_id, active_order_id, role)
        VALUES (?, ?, ?)
        ON CONFLICT(tg_id) DO UPDATE SET active_order_id = excluded.active_order_id, role = excluded.role
    """, (tg_id, order_id, role))
    conn.commit()
    conn.close()


def end_chat_session(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM chat_sessions WHERE tg_id = ?", (tg_id,))
    conn.commit()
    conn.close()


def get_chat_session(tg_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM chat_sessions WHERE tg_id = ?", (tg_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_chat_message(order_id, sender_id, sender_role, text):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO chat_messages (order_id, sender_id, sender_role, text)
        VALUES (?, ?, ?, ?)
    """, (order_id, sender_id, sender_role, text))
    conn.commit()
    conn.close()


def get_chat_other_party(order_id, sender_tg_id):
    """Berilgan order_id bo'yicha chatning ikkinchi tomonini topadi.
    Agar sender mijoz bo'lsa -> mutaxassisni qaytaradi, aksincha."""
    order = get_order(order_id)
    if not order:
        return None
    if order["client_id"] == sender_tg_id:
        return order.get("assigned_specialist")
    return order["client_id"]


# ==========================================================
# XIZMATLAR BO'YICHA QIDIRUV (inline search)
# ==========================================================

def search_specialists_by_keyword(keyword, limit=5):
    """specialty maydonida kalit so'z bo'yicha qidiradi (tasdiqlangan mutaxassislar orasida)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.id, s.tg_id, s.fullname, s.specialty,
               COALESCE(AVG(r.rating), 0) as avg_rating,
               COUNT(r.id) as review_count
        FROM specialists s
        LEFT JOIN reviews r ON s.tg_id = r.specialist_tg_id
        WHERE s.status = 'accepted' AND s.specialty LIKE ?
        GROUP BY s.tg_id
        ORDER BY avg_rating DESC
        LIMIT ?
    """, (f"%{keyword}%", limit))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]