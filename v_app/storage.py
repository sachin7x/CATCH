"""SQLite-backed, tenant-isolated conversation storage."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteSessionStore:
    """Durable conversation store with tenant-scoped composite keys."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        configured_path = database_path or os.getenv("V_APP_DB_PATH")
        self.database_path = str(
            Path(configured_path).expanduser()
            if configured_path
            else Path.home() / ".local" / "share" / "catch-vapp" / "conversations.sqlite3"
        )
        if self.database_path == ":memory:":
            raise ValueError("SQLiteSessionStore requires a file-backed database for persistence")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._initialize()
        if os.name == "posix":
            os.chmod(self.database_path, 0o600)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    tenant_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, session_id)
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (tenant_id, session_id)
                        REFERENCES conversations (tenant_id, session_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_tenant_session_id
                    ON messages (tenant_id, session_id, id);
                CREATE INDEX IF NOT EXISTS idx_conversations_tenant_updated
                    ON conversations (tenant_id, updated_at DESC);
                """
            )

    def append_message(
        self,
        tenant_id: str,
        session_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if role not in {"user", "assistant", "system"}:
            raise ValueError("Unsupported conversation message role")
        now = _utc_now()
        metadata_json = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"))
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO conversations (tenant_id, session_id, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (tenant_id, session_id)
                DO UPDATE SET updated_at = excluded.updated_at
                """,
                (tenant_id, session_id, now, now),
            )
            cursor = connection.execute(
                """
                INSERT INTO messages (tenant_id, session_id, role, content, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (tenant_id, session_id, role, content, metadata_json, now),
            )
            message_id = cursor.lastrowid
        return {
            "id": message_id,
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "created_at": now,
        }

    def list_messages(
        self, tenant_id: str, session_id: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(limit, 500))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, role, content, metadata_json, created_at
                FROM messages
                WHERE tenant_id = ? AND session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (tenant_id, session_id, bounded_limit),
            ).fetchall()
        rows.reverse()
        return [
            {
                "id": row["id"],
                "role": row["role"],
                "content": row["content"],
                "metadata": json.loads(row["metadata_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def list_sessions(self, tenant_id: str, limit: int = 50) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(limit, 100))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT c.session_id, c.created_at, c.updated_at,
                       COUNT(m.id) AS message_count
                FROM conversations AS c
                LEFT JOIN messages AS m
                  ON m.tenant_id = c.tenant_id AND m.session_id = c.session_id
                WHERE c.tenant_id = ?
                GROUP BY c.tenant_id, c.session_id
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (tenant_id, bounded_limit),
            ).fetchall()
        return [dict(row) for row in rows]
