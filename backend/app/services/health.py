"""自检（DOC-05 3.1 /health）：数据库、沙箱、知识库、定版代码与冻结清单。公开时只给总体状态，管理员可见明细。"""
import os

from sqlalchemy import text

from algorithms.integrity import check_frozen


class HealthService:
    def __init__(self, db, sandbox, kb_dir, project_dir):
        self.db, self.sandbox, self.kb_dir, self.project_dir = db, sandbox, kb_dir, project_dir
        self.frozen_bad = check_frozen()

    def check(self) -> dict:
        try:
            with self.db.tx() as s:
                s.execute(text('SELECT 1'))
            db_ok = True
        except Exception:  # noqa: BLE001
            db_ok = False
        root = os.path.join(self.kb_dir, 'units')
        units = sorted(d for d in os.listdir(root) if os.path.isfile(os.path.join(root, d, 'graph.yaml')))
        rep = self.sandbox.report
        detail = {
            'database': {'ok': db_ok},
            'sandbox': {'ok': self.sandbox.available, 'backend': rep.backend if rep else None, 'checks': rep.checks if rep else {}},
            'knowledge_base': {'ok': len(units) == 12, 'units': units},
            'frozen_code': {'ok': not self.frozen_bad, 'mismatched': self.frozen_bad},
        }
        status = 'ok' if all(v['ok'] for v in detail.values()) else 'degraded'
        return {'status': status, 'detail': detail}

    def retest_sandbox(self):
        return self.sandbox.self_test(self.project_dir)
