"""
Simple Key-Value Database for Manga Pipeline.

Uses SQLite to persist state across server restarts.
We store Pydantic models as JSON strings.
"""

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).resolve().parent / "manga_state.db"

# Thread-local storage for DB connections
_local = threading.local()

def get_db():
    if not hasattr(_local, "conn"):
        _local.conn = sqlite3.connect(str(DB_PATH))
        _local.conn.row_factory = sqlite3.Row
        _init_db(_local.conn)
    return _local.conn

def _init_db(conn: sqlite3.Connection):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS kv_store (
            namespace TEXT NOT NULL,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            PRIMARY KEY (namespace, key)
        )
    """)
    conn.commit()

class KVStore:
    """A dictionary-like interface backed by SQLite."""
    
    def __init__(self, namespace: str, model_cls: Any = None):
        self.namespace = namespace
        self.model_cls = model_cls
        
        # Ensure DB is initialized
        get_db()

    def get(self, key: str) -> Optional[Any]:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT value FROM kv_store WHERE namespace = ? AND key = ?",
            (self.namespace, key)
        )
        row = cursor.fetchone()
        if not row:
            return None
            
        data = json.loads(row["value"])
        if self.model_cls:
            # If it's a Pydantic model
            if hasattr(self.model_cls, "model_validate"):
                return self.model_cls.model_validate(data)
            return self.model_cls(**data)
        return data

    def __setitem__(self, key: str, value: Any):
        conn = get_db()
        cursor = conn.cursor()
        
        if hasattr(value, "model_dump"):
            json_str = value.model_dump_json()
        elif hasattr(value, "json"):
            json_str = value.json()
        else:
            json_str = json.dumps(value)
            
        cursor.execute(
            "INSERT OR REPLACE INTO kv_store (namespace, key, value) VALUES (?, ?, ?)",
            (self.namespace, key, json_str)
        )
        conn.commit()

    def __getitem__(self, key: str) -> Any:
        val = self.get(key)
        if val is None:
            raise KeyError(key)
        return val
        
    def __contains__(self, key: str) -> bool:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM kv_store WHERE namespace = ? AND key = ?",
            (self.namespace, key)
        )
        return cursor.fetchone() is not None

    def __delitem__(self, key: str):
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM kv_store WHERE namespace = ? AND key = ?",
            (self.namespace, key)
        )
        conn.commit()

    def values(self) -> list[Any]:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT value FROM kv_store WHERE namespace = ?",
            (self.namespace,)
        )
        results = []
        for row in cursor.fetchall():
            data = json.loads(row["value"])
            if self.model_cls:
                if hasattr(self.model_cls, "model_validate"):
                    results.append(self.model_cls.model_validate(data))
                else:
                    results.append(self.model_cls(**data))
            else:
                results.append(data)
        return results
        
    def get_all_keys(self) -> list[str]:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT key FROM kv_store WHERE namespace = ?",
            (self.namespace,)
        )
        return [row["key"] for row in cursor.fetchall()]
