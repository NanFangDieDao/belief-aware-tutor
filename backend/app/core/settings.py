"""运行配置（DOC-04 第 7 节）。全部取自环境变量（前缀 BAT_），部署时写在 deploy/.env，不入库。"""
import dataclasses
import os

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(BACKEND)


def _env(name, default, cast=str):
    v = os.environ.get('BAT_' + name)
    if v is None or v == '':
        return default
    if cast is bool:
        return v.strip().lower() in ('1', 'true', 'yes', 'on')
    return cast(v)


@dataclasses.dataclass
class Settings:
    data_dir: str = os.path.join(REPO, 'data')
    db_path: str = ''                      # 默认 <data_dir>/app.db
    host: str = '127.0.0.1'
    port: int = 8000
    turn_threads: int = 24                 # 每轮处理线程池（DOC-03 第 10 节）
    checkup_workers: int = 1               # 长任务工作协程：体检 1 个、复盘 2 个
    audit_workers: int = 2
    lecture_workers: int = 2               # 讲义导入（变更 C-017；U9-11 起默认 2，并按片轮转）
    turn_limit_s: float = 90.0             # 学生一轮的整体时限；模型无响应时到时结束，学生可重发（U4-04）
    exercise_turn_limit_s: float = 150.0   # 要出练习的一轮放宽到这个时限（出题与检验要多次调用模型，R10S-04）
    sandbox_backend: str = 'bwrap'         # bwrap / subprocess（subprocess 只用于没有 bubblewrap 的开发机，自检不会通过）
    sandbox_concurrency: int = 4
    sandbox_queue_timeout_s: float = 15.0
    sandbox_timeout_s: float = 5.0
    cookie_name: str = 'bat_session'
    cookie_secure: bool = False            # 以 HTTPS 对外时设为 1
    model_key_envs: str = 'DASHSCOPE_API_KEY'   # 模型可引用的密钥环境变量，逗号分隔（ADV-03）
    trusted_proxies: str = '127.0.0.1,::1'      # 只信任这些来源地址给出的 X-Forwarded-For（ADV-05）
    api_docs: bool = False                 # 是否开放 /docs 与 /openapi.json（ADV-07，默认关闭）
    session_hours: float = 12.0
    log_dir: str = ''                      # 默认 <data_dir>/logs；设为 '-' 时只输出到标准错误
    cache_dir: str = ''                    # 默认 <data_dir>/cache（依据核验缓存）
    frontend_dist: str = os.path.join(REPO, 'frontend', 'dist')
    kb_dir: str = os.path.join(BACKEND, 'kb')
    run_migrations: bool = True
    backup_dir: str = ''                   # 默认 <data_dir>/backups（DOC-11）
    backup_keep_days: int = 14
    backup_at: str = '04:00'               # 每日备份时刻（北京时间）
    sample_lectures: bool = True           # 示例讲义（开发与测试用）；从环境变量读取时默认关闭，正式版不提供（R16-15）

    def __post_init__(self):
        self.db_path = self.db_path or os.path.join(self.data_dir, 'app.db')
        self.log_dir = self.log_dir or os.path.join(self.data_dir, 'logs')
        self.cache_dir = self.cache_dir or os.path.join(self.data_dir, 'cache')
        self.backup_dir = self.backup_dir or os.path.join(self.data_dir, 'backups')

    @classmethod
    def from_env(cls, **overrides):
        base = {f.name: _env(f.name.upper(), f.default, type(f.default) if f.default is not None else str)
                for f in dataclasses.fields(cls)}
        if os.environ.get('BAT_SAMPLE_LECTURES') in (None, ''):
            base['sample_lectures'] = False
        base.update(overrides)
        return cls(**base)
