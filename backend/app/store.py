"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS

# 凭证本库位初始台账：主库/备用库各 10 本，每个库保留余量 4 本。
VOUCHER_LOCATION_SEED = [
    ("MAIN", "主库", 10, 4),
    ("BACKUP", "备用库", 10, 4),
]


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
            self._init_voucher_tables(db)

    # ── 检疫凭证本库位领用批准单专用表 ──
    def _init_voucher_tables(self, db: sqlite3.Connection) -> None:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS voucher_locations (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                on_hand INTEGER NOT NULL,
                reserve_qty INTEGER NOT NULL
            )
            """
        )
        db.executemany(
            "INSERT OR IGNORE INTO voucher_locations VALUES (?,?,?,?)",
            VOUCHER_LOCATION_SEED,
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS voucher_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                status TEXT NOT NULL,
                applicant TEXT NOT NULL,
                district TEXT NOT NULL,
                request_qty INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                approved_at TEXT,
                lines TEXT NOT NULL,
                ledger TEXT NOT NULL,
                printed TEXT NOT NULL,
                idem_key TEXT
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS voucher_idem (
                request_id TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                response TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

    @contextmanager
    def voucher_tx(self):
        """凭证本专用写事务：BEGIN IMMEDIATE 让并发出库确认在数据库层串行化。"""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def voucher_locations(db: sqlite3.Connection) -> list[dict]:
        rows = db.execute(
            "SELECT code, name, on_hand, reserve_qty FROM voucher_locations ORDER BY code"
        ).fetchall()
        return [
            {"code": code, "name": name, "on_hand": on_hand, "reserve_qty": reserve_qty}
            for code, name, on_hand, reserve_qty in rows
        ]

    @staticmethod
    def voucher_orders(db: sqlite3.Connection) -> list[dict]:
        rows = db.execute(
            """
            SELECT id, status, applicant, district, request_qty, created_at, approved_at,
                   lines, ledger, printed, idem_key
            FROM voucher_orders ORDER BY id
            """
        ).fetchall()
        return [
            {
                "id": oid,
                "status": status,
                "applicant": applicant,
                "district": district,
                "request_qty": request_qty,
                "created_at": created_at,
                "approved_at": approved_at,
                "lines": json.loads(lines),
                "ledger": json.loads(ledger),
                "printed": json.loads(printed),
                "idem_key": idem_key,
            }
            for oid, status, applicant, district, request_qty, created_at, approved_at,
            lines, ledger, printed, idem_key in rows
        ]

    @staticmethod
    def now_text() -> str:
        return datetime.now().isoformat(timespec="seconds")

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

    def cross_module_query(self, chain: str) -> dict:
        """跨模块数据链路聚合查询，返回指定业务链路的关联数据。"""
        chain_definitions = {
            "immunity": {
                "name": "免疫链路",
                "desc": "养殖场登记→疫苗管理→免疫记录→抗体检测",
                "modules": ["farm_register", "vaccine_manage", "immunity_record", "antibody_test"],
            },
            "outbreak": {
                "name": "疫情链路",
                "desc": "疫情报告→疫区划定→扑杀处置→消毒灭源",
                "modules": ["outbreak_report", "epidemic_zone", "cull_disposal", "disinfect_work"],
            },
            "epidemiology": {
                "name": "流行病学链路",
                "desc": "流行病学调查→疫情报告→风险评估",
                "modules": ["monitor_survey", "outbreak_report", "risk_assessment"],
            },
            "quarantine": {
                "name": "检疫链路",
                "desc": "检疫监督→养殖场登记→疫情报告",
                "modules": ["quarantine_check", "farm_register", "outbreak_report"],
            },
            "supply": {
                "name": "物资链路",
                "desc": "应急物资→扑杀处置→消毒灭源",
                "modules": ["emergency_supply", "cull_disposal", "disinfect_work"],
            },
            "compensation": {
                "name": "补偿链路",
                "desc": "扑杀处置→扑杀补偿→信息报送",
                "modules": ["cull_disposal", "compensation_fund", "data_reporting"],
            },
            "management": {
                "name": "管理链路",
                "desc": "人员培训+实验室认证+跨境联防+年度总结",
                "modules": ["personnel_train", "lab_accredit", "cross_border", "annual_summary"],
            },
        }
        definition = chain_definitions.get(chain)
        if not definition:
            return {"error": f"未知链路: {chain}", "available": list(chain_definitions)}

        with closing(self.connect()) as db:
            modules_data = []
            total_records = 0
            total_pending = 0
            total_abnormal = 0
            for module in definition["modules"]:
                rows = self.read(db, module)
                by_status = {}
                for r in rows:
                    s = r.get("status", "未知")
                    by_status[s] = by_status.get(s, 0) + 1
                created = len(rows)
                pending = sum(bool(r.get("pending")) for r in rows)
                abnormal = sum(bool(r.get("abnormal")) for r in rows)
                total_records += created
                total_pending += pending
                total_abnormal += abnormal
                modules_data.append({
                    "module": module,
                    "created": created,
                    "pending": pending,
                    "abnormal": abnormal,
                    "by_status": by_status,
                    "items": rows,
                })
        return {
            "chain": chain,
            "name": definition["name"],
            "desc": definition["desc"],
            "modules": definition["modules"],
            "summary": {
                "total_records": total_records,
                "total_pending": total_pending,
                "total_abnormal": total_abnormal,
            },
            "modules_data": modules_data,
        }

    def cross_module_overview(self) -> dict:
        """返回所有业务链路的概览摘要（不含明细数据）。"""
        chains = [
            {"id": "immunity", "name": "免疫链路",
             "modules": ["farm_register", "vaccine_manage", "immunity_record", "antibody_test"]},
            {"id": "outbreak", "name": "疫情链路",
             "modules": ["outbreak_report", "epidemic_zone", "cull_disposal", "disinfect_work"]},
            {"id": "epidemiology", "name": "流行病学链路",
             "modules": ["monitor_survey", "outbreak_report", "risk_assessment"]},
            {"id": "quarantine", "name": "检疫链路",
             "modules": ["quarantine_check", "farm_register", "outbreak_report"]},
            {"id": "supply", "name": "物资链路",
             "modules": ["emergency_supply", "cull_disposal", "disinfect_work"]},
            {"id": "compensation", "name": "补偿链路",
             "modules": ["cull_disposal", "compensation_fund", "data_reporting"]},
            {"id": "management", "name": "管理链路",
             "modules": ["personnel_train", "lab_accredit", "cross_border", "annual_summary"]},
        ]
        with closing(self.connect()) as db:
            results = []
            for chain in chains:
                total_records = 0
                total_pending = 0
                total_abnormal = 0
                for module in chain["modules"]:
                    rows = self.read(db, module)
                    total_records += len(rows)
                    total_pending += sum(bool(r.get("pending")) for r in rows)
                    total_abnormal += sum(bool(r.get("abnormal")) for r in rows)
                results.append({
                    "id": chain["id"],
                    "name": chain["name"],
                    "modules": chain["modules"],
                    "total_records": total_records,
                    "total_pending": total_pending,
                    "total_abnormal": total_abnormal,
                })
        return {"chains": results}


store = Store()
