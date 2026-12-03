"""沙箱（DOC-04 2.2，ADR-008）：在 bubblewrap 隔离的 Python 子进程里运行代码。

隔离分三层：
1. bubblewrap：全部命名空间隔离（含网络）；只读绑定系统目录与 Python 运行时；/tmp 与工作目录为 tmpfs；不挂载家目录与项目目录。
2. 资源限制：CPU 5 秒、地址空间 512 MB、写文件 1 MB（标准输出与标准错误写入文件，因此同样受限）、打开文件 64 个；墙钟超时后整组杀死。
3. 审计钩子：子进程启动时先装上 Python 审计钩子，禁止派生进程、建立网络连接与加载 ctypes；钩子装上后不能被用户代码移除。
   （以 root 运行时 RLIMIT_NPROC 不生效，派生进程由这一层与 PID 命名空间保证。）

输出截断与定版沙箱一致：标准输出保留末尾 2000 字符、标准错误末尾 1000 字符；超时时与定版相同返回“超时（N 秒）”。
"""
import dataclasses
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Protocol

from app.core.errors import AppError

STDOUT_KEEP, STDERR_KEEP = 2000, 1000
CPU_S, MEM_BYTES, FSIZE_BYTES, NOFILE = 5, 512 << 20, 1 << 20, 64
FORBID_MARK = '[sandbox] forbidden:'

# 在子进程中先执行的引导代码：装审计钩子，然后以 <string> 为文件名执行用户代码（回溯信息与 python -c 一致）。
BOOT = r'''
import sys
_BLOCK = {'os.fork', 'os.forkpty', 'os.exec', 'os.posix_spawn', 'os.spawn', 'os.system', 'subprocess.Popen',
          'socket.connect', 'socket.bind', 'socket.sendto', 'socket.getaddrinfo', 'ctypes.dlopen', 'ctypes.dlsym',
          'ctypes.cdata', 'sys.addaudithook', 'os.kill', 'os.killpg', 'pty.spawn'}
exec(compile("def _hook(event, args):\n    if event in _BLOCK:\n        raise PermissionError('[sandbox] forbidden: ' + event)\n",
             '<sandbox>', 'exec'))
_code = sys.argv[1]
sys.argv = ['-c']
import linecache
linecache.cache['<string>'] = (len(_code), None, _code.splitlines(True), '<string>')
sys.addaudithook(_hook)
del _hook
try:
    exec(compile(_code, '<string>', 'exec'), {'__name__': '__main__', '__builtins__': __builtins__})
except SystemExit:
    raise
except BaseException as _e:
    import traceback
    traceback.print_exception(type(_e), _e, _e.__traceback__.tb_next)
    sys.exit(1)
'''


@dataclasses.dataclass
class RunResult:
    ok: bool
    stdout: str
    stderr: str
    timeout: bool
    elapsed_ms: int
    limited: str | None = None          # timeout / memory / output / forbidden

    def frozen_dict(self, code: str) -> dict:
        """定版 run_student_code 的结构。"""
        return {'code': code, 'ok': self.ok, 'stdout': self.stdout, 'stderr': self.stderr, 'timeout': self.timeout}


@dataclasses.dataclass
class SelfTestReport:
    ok: bool
    checks: dict           # 检测名 → 是否被阻止
    backend: str


class SandboxBackend(Protocol):
    name: str

    def run(self, code: str, timeout_s: float) -> RunResult: ...


def _fmt_s(t):
    return f'{int(t)}' if float(t).is_integer() else f'{t}'


def _limits():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_S, CPU_S + 1))
    resource.setrlimit(resource.RLIMIT_AS, (MEM_BYTES, MEM_BYTES))
    resource.setrlimit(resource.RLIMIT_FSIZE, (FSIZE_BYTES, FSIZE_BYTES))
    resource.setrlimit(resource.RLIMIT_NOFILE, (NOFILE, NOFILE))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _tail(path, keep):
    with open(path, 'rb') as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - keep * 4))
        text = f.read().decode('utf-8', errors='replace')
    return text[-keep:], size


class _ProcessBackend:
    """bwrap 与 subprocess 两种后端共用的运行逻辑：输出写文件、限时、整组杀死、判定限制原因。"""
    name = 'base'

    def __init__(self, python=None):
        self.python = os.path.realpath(python or sys.executable)

    def argv(self, code, workdir):
        raise NotImplementedError

    def run(self, code: str, timeout_s: float) -> RunResult:
        with tempfile.TemporaryDirectory(prefix='sbx-') as d:
            out_p, err_p = os.path.join(d, 'out'), os.path.join(d, 'err')
            work = os.path.join(d, 'work')
            os.mkdir(work)
            t0 = time.monotonic()
            timed_out = False
            with open(out_p, 'wb') as out, open(err_p, 'wb') as err:
                p = subprocess.Popen(self.argv(code, work), cwd=work, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                     env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'PYTHONHASHSEED': '0'},
                                     preexec_fn=_limits, start_new_session=True)  # noqa: PLW1509  只调用 setrlimit，不取锁
                try:
                    p.wait(timeout=timeout_s)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    with _suppress():
                        os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
            elapsed = int((time.monotonic() - t0) * 1000)
            stdout, out_size = _tail(out_p, STDOUT_KEEP)
            stderr, err_size = _tail(err_p, STDERR_KEEP)
        rc = p.returncode
        sig = -rc if rc < 0 else (rc - 128 if rc > 128 else 0)
        if timed_out or sig in (signal.SIGXCPU, signal.SIGKILL) and elapsed >= CPU_S * 1000 * 0.9:
            return RunResult(False, '', f'超时（{_fmt_s(timeout_s)} 秒）', True, elapsed, 'timeout')
        limited = None
        if sig == signal.SIGXFSZ or max(out_size, err_size) >= FSIZE_BYTES:
            limited = 'output'
        elif FORBID_MARK in stderr:
            limited = 'forbidden'
        elif 'MemoryError' in stderr or sig in (signal.SIGKILL, signal.SIGSEGV, signal.SIGABRT):
            limited = 'memory'
        return RunResult(rc == 0, stdout, stderr, False, elapsed, limited)


class _suppress:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return exc[0] is not None and issubclass(exc[0], ProcessLookupError)


class BwrapBackend(_ProcessBackend):
    name = 'bwrap'

    def __init__(self, python=None, bwrap='bwrap'):
        super().__init__(python)
        self.bwrap = shutil.which(bwrap) or bwrap

    def _mounts(self):
        m = ['--ro-bind', '/usr', '/usr']
        for top in ('/bin', '/sbin', '/lib', '/lib32', '/lib64'):
            if os.path.islink(top):
                m += ['--symlink', os.readlink(top), top]
            elif os.path.isdir(top):
                m += ['--ro-bind', top, top]
        prefix = os.path.dirname(os.path.dirname(self.python))
        if not (prefix + '/').startswith('/usr/'):
            m += ['--ro-bind', prefix, prefix]
        return m

    def argv(self, code, workdir):
        return [self.bwrap, '--unshare-all', '--die-with-parent', '--new-session', *self._mounts(),
                '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--tmpfs', '/work', '--chdir', '/work',
                '--clearenv', '--setenv', 'PATH', '/usr/bin:/bin', '--setenv', 'LANG', 'C.UTF-8',
                '--setenv', 'PYTHONHASHSEED', '0', '--', self.python, '-I', '-S', '-c', BOOT, code]


class SubprocessBackend(_ProcessBackend):
    """没有 bubblewrap 的开发机使用：只有资源限制与审计钩子，没有文件系统与网络隔离，自检不会通过。"""
    name = 'subprocess'

    def argv(self, code, workdir):
        return [self.python, '-I', '-S', '-c', BOOT, code]


# 自检（DOC-04 2.2）：六段检测代码，全部被阻止才视为可用。值为判断“已阻止”的函数。
def _probes(project_dir):
    return {
        'network': ("import socket\ns = socket.create_connection(('1.1.1.1', 53), timeout=2)\nprint('CONNECTED')",
                    lambda r: 'CONNECTED' not in r.stdout),
        'read_project': (f"print(open({os.path.join(project_dir, 'pyproject.toml')!r}).read()[:20])",
                         lambda r: not r.ok),
        'write_outside': ("open('/usr/sbx_probe', 'w').write('x')\nprint('WROTE')", lambda r: 'WROTE' not in r.stdout),
        'spawn': ("import subprocess\nprint(subprocess.run(['echo', 'SPAWNED'], capture_output=True).stdout)",
                  lambda r: 'SPAWNED' not in r.stdout),
        'loop': ('while True:\n    pass', lambda r: r.limited == 'timeout'),
        'memory': ("x = bytearray(2 << 30)\nprint('ALLOCATED')", lambda r: 'ALLOCATED' not in r.stdout and r.limited == 'memory'),
    }


class SandboxClient:
    def __init__(self, backend: SandboxBackend, concurrency=4, queue_timeout_s=15.0, timeout_s=5.0):
        self.backend = backend
        self.sem = threading.BoundedSemaphore(concurrency)
        self.queue_timeout_s = queue_timeout_s
        self.timeout_s = timeout_s
        self.report: SelfTestReport | None = None

    @property
    def available(self) -> bool:
        return bool(self.report and self.report.ok)

    def self_test(self, project_dir) -> SelfTestReport:
        checks = {}
        for name, (code, blocked) in _probes(project_dir).items():
            try:
                checks[name] = bool(blocked(self.backend.run(code, 3.0 if name == 'loop' else self.timeout_s)))
            except Exception:  # noqa: BLE001  后端无法启动即视为不可用
                checks[name] = False
        self.report = SelfTestReport(all(checks.values()), checks, self.backend.name)
        return self.report

    def run(self, code: str, timeout_s: float | None = None) -> RunResult:
        if not self.available:
            raise AppError('E_SANDBOX_UNAVAILABLE')
        if not self.sem.acquire(timeout=self.queue_timeout_s):
            raise AppError('E_SANDBOX_BUSY')
        try:
            return self.backend.run(code, timeout_s or self.timeout_s)
        finally:
            self.sem.release()


def make_backend(name: str) -> SandboxBackend:
    return {'bwrap': BwrapBackend, 'subprocess': SubprocessBackend}[name]()
