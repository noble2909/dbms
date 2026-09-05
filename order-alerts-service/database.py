import sqlite3
from flask import g
from config import Config

def get_db():
    """Obtain a SQLite database connection with row factory enabled."""
    if "db" not in g:
        g.db = sqlite3.connect(
            Config.DATABASE_PATH,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON;")
    return g.db

def close_db(e=None):
    """Close the database connection at the end of the request context."""
    db = g.pop("db", None)
    if db is not None:
        db.close()

def check_db_connection():
    """Verify that the SQLite database file exists and is accessible."""
    try:
        conn = sqlite3.connect(Config.DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT 1;")
        cursor.fetchone()
        conn.close()
        return True, None
    except Exception as exc:
        return False, str(exc)
