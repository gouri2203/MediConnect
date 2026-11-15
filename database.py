import sqlite3
import os
from contextlib import contextmanager
from config import DATABASE_PATH

def get_db_connection():
    conn = sqlite3.connect(DATABASE_PATH, timeout=20.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn

@contextmanager
def get_db():
    conn = get_db_connection()
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    with get_db() as conn:
        cursor = conn.cursor()
        
        # 1. Users table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                preferred_language TEXT DEFAULT 'en',
                is_family_head INTEGER NOT NULL DEFAULT 0,
                family_role TEXT NOT NULL DEFAULT 'MEMBER',
                created_at TEXT NOT NULL
            );
        """)

        # Migration: Ensure is_family_head and family_role columns exist if table was already created
        cursor.execute("PRAGMA table_info(users);")
        user_cols = [row[1] for row in cursor.fetchall()]
        if 'is_family_head' not in user_cols:
            cursor.execute("ALTER TABLE users ADD COLUMN is_family_head INTEGER NOT NULL DEFAULT 0;")
        if 'family_role' not in user_cols:
            cursor.execute("ALTER TABLE users ADD COLUMN family_role TEXT NOT NULL DEFAULT 'MEMBER';")

        # 2. Hospitals table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS hospitals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_kn TEXT,
                area TEXT NOT NULL,
                city TEXT NOT NULL DEFAULT 'Bengaluru',
                address TEXT NOT NULL,
                phone TEXT NOT NULL,
                emergency_contact TEXT
            );
        """)

        # 3. Doctors table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hospital_id INTEGER NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                name_kn TEXT,
                specialization TEXT NOT NULL,
                qualifications TEXT NOT NULL,
                experience_years INTEGER NOT NULL,
                consultation_fee REAL NOT NULL,
                rating REAL DEFAULT 4.8,
                bio TEXT,
                bio_kn TEXT,
                available_days TEXT DEFAULT 'Mon,Tue,Wed,Thu,Fri,Sat'
            );
        """)

        # 4. Appointments table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_no TEXT UNIQUE NOT NULL,
                patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                booked_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                doctor_id INTEGER NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
                appointment_date TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'CONFIRMED',
                reason TEXT,
                created_at TEXT NOT NULL,
                rescheduled_to_id INTEGER REFERENCES appointments(id),
                cancelled_at TEXT
            );
        """)

        # Objective 3 & 4: Partial Unique Index
        # Guarantees no two CONFIRMED appointments exist for the same doctor at the same date and time.
        # When cancelled or rescheduled, status changes, instantly freeing the unique slot for recovery!
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_doctor_slot 
            ON appointments(doctor_id, appointment_date, appointment_time) 
            WHERE status = 'CONFIRMED';
        """)

        # 5. Family Links table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS family_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                relationship TEXT NOT NULL DEFAULT 'Family',
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(sender_id, receiver_id)
            );
        """)

        # 5b. Family Members table (Managed by single account holder)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS family_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                full_name TEXT NOT NULL,
                relationship TEXT NOT NULL,
                mobile_number TEXT NOT NULL,
                age INTEGER NOT NULL,
                gender TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_family_members_user 
            ON family_members(user_id);
        """)

        # Migration: Ensure family_member_id and patient_type exist on appointments table
        cursor.execute("PRAGMA table_info(appointments);")
        appt_cols = [row[1] for row in cursor.fetchall()]
        if 'family_member_id' not in appt_cols:
            cursor.execute("ALTER TABLE appointments ADD COLUMN family_member_id INTEGER REFERENCES family_members(id) ON DELETE SET NULL;")
        if 'patient_type' not in appt_cols:
            cursor.execute("ALTER TABLE appointments ADD COLUMN patient_type TEXT DEFAULT 'SELF';")

        # 6. Notifications table (offline, localized in database)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                title_en TEXT,
                message_en TEXT,
                title_kn TEXT,
                message_kn TEXT,
                title_hi TEXT,
                message_hi TEXT,
                title_te TEXT,
                message_te TEXT,
                type TEXT NOT NULL DEFAULT 'INFO',
                appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
        """)

        # Migration: Ensure localized notification columns exist
        cursor.execute("PRAGMA table_info(notifications);")
        notif_cols = [row[1] for row in cursor.fetchall()]
        for col in ['title_en', 'message_en', 'title_kn', 'message_kn', 'title_hi', 'message_hi', 'title_te', 'message_te', 'recipient_name', 'recipient_phone', 'channel', 'family_member_id']:
            if col not in notif_cols:
                if col == 'family_member_id':
                    cursor.execute("ALTER TABLE notifications ADD COLUMN family_member_id INTEGER REFERENCES family_members(id) ON DELETE SET NULL;")
                elif col == 'channel':
                    cursor.execute("ALTER TABLE notifications ADD COLUMN channel TEXT DEFAULT 'IN_APP';")
                else:
                    cursor.execute(f"ALTER TABLE notifications ADD COLUMN {col} TEXT;")

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_notifications_user_read 
            ON notifications(user_id, is_read);
        """)

if __name__ == '__main__':
    init_db()
    print("Database initialized successfully.")
