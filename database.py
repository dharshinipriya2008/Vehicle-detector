
import sqlite3

DB_NAME = "vehicle_history.db"


def create_table():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS detection_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            detected_at TEXT,
            image_name TEXT,
            cars INTEGER,
            bikes INTEGER,
            result TEXT
        )
    """)

    conn.commit()
    conn.close()


def save_detection(detected_at, image_name, cars, bikes, result):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO detection_records
        (detected_at, image_name, cars, bikes, result)
        VALUES (?, ?, ?, ?, ?)
    """, (detected_at, image_name, cars, bikes, result))

    conn.commit()
    conn.close()


def get_all_detections():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT detected_at, image_name, cars, bikes, result
        FROM detection_records
        ORDER BY id DESC
    """)

    records = cursor.fetchall()
    conn.close()

    return records
