"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )
            # 条款覆盖核验等领域账本：与通用模块表隔离，记录结构由领域服务自持。
            db.execute(
                "CREATE TABLE IF NOT EXISTS ledgers (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), module),
                )
            finally:
                self.active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def ledger_names(self) -> list[str]:
        with closing(self.connect()) as db:
            return [name for (name,) in db.execute("SELECT name FROM ledgers ORDER BY name")]

    def ledger_rows(self, name: str) -> list[dict]:
        """读取领域账本；处于写事务内时复用同一连接，保证快照一致。"""
        active = self.active.get()
        if active:
            db, _module, _records = active
            row = db.execute(
                "SELECT records FROM ledgers WHERE name=?", (name,)
            ).fetchone()
            return json.loads(row[0]) if row else []
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT records FROM ledgers WHERE name=?", (name,)
            ).fetchone()
            return json.loads(row[0]) if row else []

    @staticmethod
    def read_ledger(db, name: str) -> list[dict]:
        row = db.execute(
            "SELECT records FROM ledgers WHERE name=?", (name,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    @staticmethod
    def write_ledger(db, name: str, records: list[dict]) -> None:
        db.execute("DELETE FROM ledgers WHERE name=?", (name,))
        db.execute(
            "INSERT INTO ledgers VALUES (?,?)",
            (name, json.dumps(records, ensure_ascii=False)),
        )

    @contextmanager
    def transaction(self):
        """跨账本/模块的单一写事务，避免多连接争用 SQLite 写锁。"""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            token = self.active.set((db, None, None))
            try:
                yield db
            finally:
                self.active.reset(token)

    @contextmanager
    def ledger_edit(self, name: str):
        """打开领域账本写事务，事务内对模块表与其它账本的读取共享同一快照。"""
        with self.transaction() as db:
            records = self.read_ledger(db, name)
            yield records
            self.write_ledger(db, name, records)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
