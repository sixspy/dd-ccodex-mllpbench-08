"""SQLite 访问。"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class SqliteStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._tx_depth = 0
        # 单连接跨线程并发时，SQLite 可能抛 'not an error'；用锁把组级事务串行化
        self._write_lock = threading.RLock()

    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            # busy_timeout：并发投递争用时等待锁而不是立即抛错
            self._conn = sqlite3.connect(
                str(self.db_path), check_same_thread=False, timeout=30.0
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA busy_timeout = 30000")
        return self._conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """组级原子写：写锁串行化，嵌套调用复用同一事务，异常回滚。"""
        with self._write_lock:
            conn = self.connect()
            if self._tx_depth > 0:
                yield conn
                return
            self._tx_depth += 1
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                self._tx_depth -= 1

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        if self._tx_depth > 0:
            return self.connect().execute(sql, params)
        with self._write_lock:
            cur = self.connect().execute(sql, params)
            self.connect().commit()
            return cur

    def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict | None:
        row = self.connect().execute(sql, params).fetchone()
        return dict(row) if row else None

    def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict]:
        rows = self.connect().execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None