import sqlite3
from pathlib import Path
from config import Config

def init_db():
    schema_path = Path(__file__).parent / "schema.sql"
    db_path = Config.DATABASE_PATH

    print(f"Initializing SQLite database at: {db_path}")
    if db_path.exists():
        try:
            db_path.unlink()
        except Exception:
            pass

    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.executescript(schema_sql)
    conn.commit()
    conn.close()
    print("order_alerts.db successfully initialized with tables and seed data.")

if __name__ == "__main__":
    init_db()
