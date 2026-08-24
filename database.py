"""
database.py — SQLite initialization and CRUD operations.
All SQL is explicit; no ORM dependency.
"""

import sqlite3

DB_PATH = "leads.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS searches (
    id           INTEGER  PRIMARY KEY AUTOINCREMENT,
    query        TEXT     NOT NULL,
    location     TEXT     NOT NULL,
    radius       INTEGER  NOT NULL,
    executed_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_found  INTEGER  DEFAULT 0,
    total_leads  INTEGER  DEFAULT 0
);

CREATE TABLE IF NOT EXISTS leads (
    id               INTEGER  PRIMARY KEY AUTOINCREMENT,
    place_id         TEXT     UNIQUE NOT NULL,
    business_name    TEXT     NOT NULL,
    phone            TEXT,
    address          TEXT,
    category         TEXT,
    latitude         REAL,
    longitude        REAL,
    rating           REAL,
    user_ratings     INTEGER,
    search_id        INTEGER,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (search_id) REFERENCES searches(id)
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(_SCHEMA)


def create_search(query: str, location: str, radius: int) -> int:
    with _connect() as conn:
        cursor = conn.execute(
            "INSERT INTO searches (query, location, radius) VALUES (?, ?, ?)",
            (query, location, radius),
        )
        return cursor.lastrowid


def update_search_stats(search_id: int, total_found: int, total_leads: int) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE searches SET total_found = ?, total_leads = ? WHERE id = ?",
            (total_found, total_leads, search_id),
        )


def insert_lead(lead: dict, search_id: int) -> bool:
    """Returns True if the row was newly inserted (False = duplicate place_id)."""
    sql = """
        INSERT OR IGNORE INTO leads
            (place_id, business_name, phone, address, category,
             latitude, longitude, rating, user_ratings, search_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    values = (
        lead["place_id"],
        lead["business_name"],
        lead.get("phone"),
        lead.get("address"),
        lead.get("category"),
        lead.get("latitude"),
        lead.get("longitude"),
        lead.get("rating"),
        lead.get("user_ratings"),
        search_id,
    )
    try:
        with _connect() as conn:
            cursor = conn.execute(sql, values)
            return cursor.rowcount > 0
    except sqlite3.Error as exc:
        print(f"  [DB ERROR] {exc}")
        return False


def get_total_leads() -> int:
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) FROM leads").fetchone()
        return row[0]


def fetch_all_leads() -> list[sqlite3.Row]:
    with _connect() as conn:
        return conn.execute("""
            SELECT
                l.business_name,
                l.phone,
                l.address,
                l.category,
                l.rating,
                l.user_ratings,
                s.query,
                s.location,
                l.created_at
            FROM leads l
            JOIN searches s ON l.search_id = s.id
            ORDER BY l.created_at DESC
        """).fetchall()


# ── v2 migration ──────────────────────────────────────────────────────────────

_V2_COLUMNS = [
    ("verified",      "INTEGER DEFAULT 0"),
    ("reviews_json",  "TEXT"),
    ("score",         "REAL DEFAULT 0"),
    ("mockup_path",   "TEXT"),
    ("sales_message", "TEXT"),
]


def upgrade_db() -> None:
    """Adds v2 columns to the leads table if they don't already exist."""
    with _connect() as conn:
        existing = {
            row[1]
            for row in conn.execute("PRAGMA table_info(leads)").fetchall()
        }
        for col_name, col_def in _V2_COLUMNS:
            if col_name not in existing:
                conn.execute(f"ALTER TABLE leads ADD COLUMN {col_name} {col_def}")


def insert_lead_v2(lead: dict, search_id: int) -> bool:
    """Like insert_lead but includes v2 fields (verified, reviews_json, score)."""
    sql = """
        INSERT OR IGNORE INTO leads
            (place_id, business_name, phone, address, category,
             latitude, longitude, rating, user_ratings, search_id,
             verified, reviews_json, score)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    import json
    values = (
        lead["place_id"],
        lead["business_name"],
        lead.get("phone"),
        lead.get("address"),
        lead.get("category"),
        lead.get("latitude"),
        lead.get("longitude"),
        lead.get("rating"),
        lead.get("user_ratings"),
        search_id,
        int(bool(lead.get("verified", False))),
        json.dumps(lead.get("reviews") or [], ensure_ascii=False),
        lead.get("score", 0.0),
    )
    try:
        with _connect() as conn:
            cursor = conn.execute(sql, values)
            return cursor.rowcount > 0
    except sqlite3.Error as exc:
        print(f"  [DB ERROR] {exc}")
        return False


def update_lead_mockup_path(place_id: str, mockup_path: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE leads SET mockup_path = ? WHERE place_id = ?",
            (mockup_path, place_id),
        )


def update_lead_mockup_and_message(place_id: str, mockup_path: str, sales_message: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE leads SET mockup_path = ?, sales_message = ? WHERE place_id = ?",
            (mockup_path, sales_message, place_id),
        )


def fetch_top_leads_v2(limit: int = 100) -> list[sqlite3.Row]:
    """Returns the top N leads ordered by score descending, with v2 columns."""
    with _connect() as conn:
        return conn.execute(
            """
            SELECT
                l.place_id,
                l.business_name,
                l.phone,
                l.address,
                l.category,
                l.rating,
                l.user_ratings,
                l.verified,
                l.score,
                l.mockup_path,
                l.sales_message
            FROM leads l
            WHERE l.score IS NOT NULL
            ORDER BY l.score DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
