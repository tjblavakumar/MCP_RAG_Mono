import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AccessControlService:
    def __init__(self, db_path: str = "data/access_control.db") -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")

    def init_db(self) -> None:
        cur = self._conn.cursor()
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS groups (
                name TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                group_name TEXT NOT NULL REFERENCES groups(name),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_name TEXT NOT NULL REFERENCES groups(name),
                doc_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(group_name, doc_id)
            );
        """)
        cur.execute("INSERT OR IGNORE INTO groups (name) VALUES ('Admin')")
        cur.execute("INSERT OR IGNORE INTO groups (name) VALUES ('Reader')")
        # Seed default admin user if no users exist
        row = cur.execute("SELECT COUNT(*) as cnt FROM users").fetchone()
        if row["cnt"] == 0:
            cur.execute(
                "INSERT INTO users (user_id, group_name, created_at) VALUES (?, ?, ?)",
                ("admin", "Admin", self._now()),
            )
        self._conn.commit()

    def backfill_admin_permissions(self, doc_ids: list[str]) -> int:
        """Grant Admin access to existing documents that have no permissions yet."""
        count = 0
        now = self._now()
        for doc_id in doc_ids:
            existing = self._conn.execute(
                "SELECT id FROM permissions WHERE group_name = 'Admin' AND doc_id = ?",
                (doc_id,),
            ).fetchone()
            if not existing:
                self._conn.execute(
                    "INSERT OR IGNORE INTO permissions (group_name, doc_id, created_at) VALUES ('Admin', ?, ?)",
                    (doc_id, now),
                )
                count += 1
        if count:
            self._conn.commit()
        return count

    # ── User operations ──────────────────────────────────────────────

    def create_user(self, user_id: str, group_name: str) -> dict[str, Any]:
        if group_name not in ("Admin", "Reader"):
            raise ValueError(f"Invalid group name: {group_name}")
        existing = self.get_user(user_id)
        if existing:
            raise FileExistsError(f"User already exists: {user_id}")
        now = self._now()
        self._conn.execute(
            "INSERT INTO users (user_id, group_name, created_at) VALUES (?, ?, ?)",
            (user_id, group_name, now),
        )
        self._conn.commit()
        return {"user_id": user_id, "group_name": group_name, "created_at": now}

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT user_id, group_name, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def list_users(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT user_id, group_name, created_at FROM users ORDER BY created_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_user(self, user_id: str) -> bool:
        cur = self._conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        self._conn.commit()
        return cur.rowcount > 0

    # ── Permission operations ────────────────────────────────────────

    def grant_permission(self, group_name: str, doc_id: str) -> dict[str, Any]:
        # Check group exists
        grp = self._conn.execute("SELECT name FROM groups WHERE name = ?", (group_name,)).fetchone()
        if not grp:
            raise LookupError(f"Group not found: {group_name}")
        now = self._now()
        self._conn.execute(
            "INSERT OR IGNORE INTO permissions (group_name, doc_id, created_at) VALUES (?, ?, ?)",
            (group_name, doc_id, now),
        )
        self._conn.commit()
        row = self._conn.execute(
            "SELECT group_name, doc_id, created_at FROM permissions WHERE group_name = ? AND doc_id = ?",
            (group_name, doc_id),
        ).fetchone()
        return dict(row)

    def revoke_permission(self, group_name: str, doc_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM permissions WHERE group_name = ? AND doc_id = ?",
            (group_name, doc_id),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def get_group_permissions(self, group_name: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT doc_id FROM permissions WHERE group_name = ?", (group_name,)
        ).fetchall()
        return [r["doc_id"] for r in rows]

    def get_doc_permissions(self, doc_id: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT group_name FROM permissions WHERE doc_id = ?", (doc_id,)
        ).fetchall()
        return [r["group_name"] for r in rows]

    def delete_doc_permissions(self, doc_id: str) -> int:
        cur = self._conn.execute("DELETE FROM permissions WHERE doc_id = ?", (doc_id,))
        self._conn.commit()
        return cur.rowcount

    def grant_admin_access(self, doc_id: str) -> None:
        self.grant_permission("Admin", doc_id)

    def get_allowed_doc_ids(self, group_name: str, all_doc_ids: list[str] | None = None) -> list[str]:
        """
        Get document IDs accessible to a group.
        - Admin group: returns all_doc_ids (all documents) if provided, otherwise returns explicit permissions
        - Reader group: returns only explicitly granted permissions
        """
        if group_name == "Admin" and all_doc_ids is not None:
            return all_doc_ids
        return self.get_group_permissions(group_name)

    # ── Helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()
