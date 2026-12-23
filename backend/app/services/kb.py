"""知识库（DOC-04 3.1、5.3，FR-KB-01）：12 个单元、预处理结果、依据核验、练习任务。进程启动时加载一次，所有会话共享（只读）。"""
import hashlib
import os

import yaml

from algorithms import units as U
from algorithms.fieldguard.grounding import Grounder, load_prep
from app.core.settings import BACKEND

FG_CFG = os.path.join(BACKEND, 'algorithms', 'fieldguard', 'configs', 'fg_full.yaml')
SYSTEM_PROMPT = os.path.join(BACKEND, 'algorithms', 'vendor', 'b0_system_prompt.txt')


def _yaml(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)


class KbService:
    def __init__(self, kb_dir, cache_dir):
        self.kb_dir = kb_dir
        self.cache_dir = cache_dir
        self.fg_cfg = _yaml(FG_CFG)
        self.rt = U.load_runtime(os.path.join(kb_dir, 'units'))
        self.unit_ids = sorted(self.rt['unit_nodes'])
        self.prep = load_prep(os.path.join(kb_dir, 'prep'), self.unit_ids)
        os.makedirs(cache_dir, exist_ok=True)
        c = self.fg_cfg
        self.grounder = Grounder(self.rt, prep=self.prep, enabled=c.get('use_grounding', True), use_docs=c.get('use_docs', True),
                                 use_constraints=c.get('use_constraints', True), cache_path=os.path.join(cache_dir, 'probe_cache.json'))
        with open(SYSTEM_PROMPT, encoding='utf-8') as f:
            self.system_prompt = f.read().strip()
        tasks = _yaml(os.path.join(kb_dir, 'tasks.yaml'))
        self.tasks_version = tasks['version']
        self.tasks = tasks['units']
        self.names = {u: _yaml(os.path.join(kb_dir, 'units', u, 'graph.yaml'))['name'] for u in self.unit_ids}

    def warm_up(self):
        """预先求出全部命题的依据核验结果，之后各会话并发读取时不再触发计算。"""
        for v in self.rt['nodes']:
            self.grounder.get(v)
        self.grounder.save_cache()

    def units(self, unit_ids=None) -> list[dict]:
        ids = [u for u in (unit_ids or self.unit_ids) if u in self.names]
        return [{'id': u, 'title': self.names[u], 'tasks': [{'idx': i, **t} for i, t in enumerate(self.tasks.get(u, []))]}
                for u in ids]

    def has_unit(self, u):
        return u in self.names

    def title(self, u):
        return self.names.get(u, u)

    def content_sha(self):
        h = hashlib.sha256()
        for root, _d, files in sorted(os.walk(self.kb_dir)):
            for f in sorted(files):
                if f.endswith(('.yaml', '.json')) and 'checkup_set' not in root:
                    with open(os.path.join(root, f), 'rb') as fh:
                        h.update(fh.read())
        return h.hexdigest()[:12]
