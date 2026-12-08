"""沙箱（DOC-04 2.2，ADR-008）：在 bubblewrap 隔离的 Python 子进程里运行代码。

隔离分三层：
1. bubblewrap：全部命名空间隔离（含网络）；只读绑定系统目录与 Python 运行时；/tmp 与工作目录为 tmpfs；不挂载家目录与项目目录。
2. 资源限制：CPU 5 秒、地址空间 512 MB、写文件 1 MB（标准输出与标准错误写入文件，因此同样受限）、打开文件 64 个；墙钟超时后整组杀死。
3. 审计钩子：子进程启动时先装上 Python 审计钩子，禁止派生进程、建立网络连接与加载 ctypes；钩子装上后不能被用户代码移除。
   钩子只用常量，不依赖用户代码能改到的对象（ADV-01）；判题时另装严格钩子（ADV-02）。
4. 非 root 身份：服务以 root 运行时，沙箱进程以 uid 65534 启动并限制进程数（RLIMIT_NPROC），
   这样即使第 3 层被绕过也不能大量派生进程。bubblewrap 不允许非 root 启动时（系统禁止非特权用户命名空间）
   退回 root 运行，自检报告与 app.cli check 给出警告。环境变量 BAT_SANDBOX_UID 可改 uid，设为空则不切换。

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
NPROC = 64            # 以非 root 运行时同一 uid 的进程总数上限（所有并发运行共用）
FORBID_MARK = '[sandbox] forbidden:'

# 审计钩子（ADV-01）：禁止的事件以集合字面量写在钩子函数体里，编译后是代码对象中的 frozenset 常量，
# 用户代码改不到；钩子不读任何可变的全局对象。改写函数的 __code__ 会触发审计事件，同样被禁止。
_BLOCK = ('os.fork', 'os.forkpty', 'os.exec', 'os.posix_spawn', 'os.spawn', 'os.system', 'subprocess.Popen',
          'socket.connect', 'socket.bind', 'socket.sendto', 'socket.getaddrinfo', 'ctypes.dlopen', 'ctypes.dlsym',
          'ctypes.cdata', 'sys.addaudithook', 'os.kill', 'os.killpg', 'pty.spawn')
# _posixsubprocess.fork_exec 不触发任何审计事件，只能禁止导入它（subprocess 随之不能导入）
_BLOCK_IMPORT = ('_posixsubprocess', '_ctypes', 'ctypes')
# 判题模式（ADV-02）另外禁止：取得栈帧、枚举对象、跟踪执行、切换目录与建链接，以及打开 /proc、/dev、/sys
# 与带 .. 的路径，使用户代码拿不到判题程序的随机标记与测试源码
_STRICT = ('sys._getframe', 'sys._current_frames', 'sys._current_exceptions', 'gc.get_objects', 'gc.get_referrers',
           'gc.get_referents', 'sys.settrace', 'sys.setprofile', 'sys.monitoring.register_callback',
           'sys.monitoring.set_events', 'os.chdir', 'os.fchdir', 'os.symlink', 'os.link')
_FRAME_ATTRS = ('tb_frame', 'gi_frame', 'cr_frame', 'ag_frame', 'f_back', 'gi_yieldfrom', 'cr_await')
JUDGE_HEADER = '#@bat-judge\n'


def _lit(names):
    return '{' + ', '.join(repr(n) for n in sorted(set(names))) + '}'


_HOOK = [
    'def _hook(event, args):',
    '    if event in %s:' % _lit(_BLOCK),
    "        raise PermissionError('[sandbox] forbidden: ' + event)",
    "    if event == 'import' and args[0] in %s:" % _lit(_BLOCK_IMPORT),
    "        raise PermissionError('[sandbox] forbidden: import ' + args[0])",
    "    if event == 'object.__setattr__' and args[1] == '__code__':",
    "        raise PermissionError('[sandbox] forbidden: set __code__')",
]
# 判题模式的钩子（ADV-02）：先只做普通检查；判题程序预先导入常用标准库后调用 sys._bat_lock() 上锁，
# 此后才禁止取帧、枚举对象等（不少标准库模块在导入时要取帧）。上锁状态在闭包里，上锁后用户代码既取不到帧
# 也枚举不到对象，拿不到钩子与这个状态。
_HOOK_STRICT = ['def _mk():', '    locked = [False]'] + ['    ' + ln for ln in _HOOK] + [
    '        if not locked[0]:',
    '            return',
    '        if event in %s:' % _lit(_STRICT),
    "            raise PermissionError('[sandbox] forbidden: ' + event)",
    "        if event == 'object.__getattr__' and args[1] in %s:" % _lit(_FRAME_ATTRS),
    "            raise PermissionError('[sandbox] forbidden: ' + args[1])",
    "        if event in ('open', 'os.listdir', 'os.scandir'):",
    '            p = args[0]',
    '            if p.__class__ is bytes:',
    "                p = p.decode('utf-8', 'replace')",
    "            if p.__class__ is str and ('..' in p or p.startswith('/proc') or p.startswith('/dev') or p.startswith('/sys')):",
    "                raise PermissionError('[sandbox] forbidden: ' + event + ' ' + p)",
    '    def _lock():',
    '        locked[0] = True',
    '    return _hook, _lock',
    '_hook, sys._bat_lock = _mk()',
    'del _mk',
]


def _indent(lines):
    return ''.join('    ' + ln + '\n' for ln in lines)


# 在子进程中先执行的引导代码：装审计钩子，然后以 <string> 为文件名执行用户代码（回溯信息与 python -c 一致）。
# 代码以判题标记开头时装判题钩子，不登记行缓存，执行前把代码文本与代码对象从全局变量中拿掉。
BOOT = ('import sys\n'
        'if sys.argv[1].startswith(%r):\n' % JUDGE_HEADER + _indent(_HOOK_STRICT) +
        'else:\n' + _indent(_HOOK) +
        '_strict = sys.argv[1].startswith(%r)\n' % JUDGE_HEADER +
        """_c = compile(sys.argv[1], '<string>', 'exec')
if not _strict:
    import linecache
    linecache.cache['<string>'] = (len(sys.argv[1]), None, sys.argv[1].splitlines(True), '<string>')
sys.argv = ['-c']
sys.orig_argv = sys.orig_argv[:1]
sys.addaudithook(_hook)
del _hook
if _strict:
    del _strict
    exec(globals().pop('_c'), {'__name__': '__main__', '__builtins__': __builtins__})
else:
    del _strict
    try:
        exec(_c, {'__name__': '__main__', '__builtins__': __builtins__})
    except SystemExit:
        raise
    except BaseException as _e:
        import traceback
        traceback.print_exception(type(_e), _e, _e.__traceback__.tb_next)
        sys.exit(1)
""")


@dataclasses.dataclass
class RunResult:
    ok: bool
    stdout: str
    stderr: str
    timeout: bool
    elapsed_ms: int
    limited: str | None = None          # timeout / memory / output / forbidden
    truncated: bool = False             # 标准输出超过 2000 字、只保留了末尾（UX-06）

    def frozen_dict(self, code: str) -> dict:
        """定版 run_student_code 的结构。"""
        return {'code': code, 'ok': self.ok, 'stdout': self.stdout, 'stderr': self.stderr, 'timeout': self.timeout}


@dataclasses.dataclass
class SelfTestReport:
    ok: bool
    checks: dict           # 检测名 → 是否被阻止
    backend: str
    run_as: int | None = None   # 沙箱进程的 uid；None 表示与服务同一身份（以 root 运行时即 root，见第 4 层）


class SandboxBackend(Protocol):
    name: str

    def run(self, code: str, timeout_s: float) -> RunResult: ...


def _fmt_s(t):
    return f'{int(t)}' if float(t).is_integer() else f'{t}'


def _limits():
    import resource
    if os.getuid() != 0:
        resource.setrlimit(resource.RLIMIT_NPROC, (NPROC, NPROC))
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
        start = f.tell()
        text = f.read().decode('utf-8', errors='replace')
    return text[-keep:], size, start > 0 or len(text) > keep


class _ProcessBackend:
    """bwrap 与 subprocess 两种后端共用的运行逻辑：输出写文件、限时、整组杀死、判定限制原因。"""
    name = 'base'

    def __init__(self, python=None, run_as=None):
        self.python = os.path.realpath(python or sys.executable)
        self.run_as = self._pick_uid() if run_as is None else (run_as or None)

    @staticmethod
    def _wanted_uid():
        if not hasattr(os, 'geteuid') or os.geteuid() != 0:
            return None
        v = os.environ.get('BAT_SANDBOX_UID', '65534').strip()
        return int(v) if v.isdigit() and int(v) != 0 else None

    def _pick_uid(self):
        return self._wanted_uid()

    def argv(self, code, workdir):
        raise NotImplementedError

    def run(self, code: str, timeout_s: float) -> RunResult:
        with tempfile.TemporaryDirectory(prefix='sbx-') as d:
            out_p, err_p = os.path.join(d, 'out'), os.path.join(d, 'err')
            work = os.path.join(d, 'work')
            os.mkdir(work)
            if self.run_as:
                os.chown(work, self.run_as, self.run_as)
            t0 = time.monotonic()
            timed_out = False
            with open(out_p, 'wb') as out, open(err_p, 'wb') as err:
                who = {'user': self.run_as, 'group': self.run_as, 'extra_groups': []} if self.run_as else {}
                p = subprocess.Popen(self.argv(code, work), cwd=work, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                     env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'PYTHONHASHSEED': '0'},
                                     preexec_fn=_limits, start_new_session=True, **who)  # noqa: PLW1509  只调用 setrlimit，不取锁
                try:
                    p.wait(timeout=timeout_s)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    with _suppress():
                        os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
            elapsed = int((time.monotonic() - t0) * 1000)
            stdout, out_size, cut = _tail(out_p, STDOUT_KEEP)
            stderr, err_size, _ = _tail(err_p, STDERR_KEEP)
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
        return RunResult(rc == 0, stdout, stderr, False, elapsed, limited, cut)


class _suppress:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return exc[0] is not None and issubclass(exc[0], ProcessLookupError)


class BwrapBackend(_ProcessBackend):
    name = 'bwrap'

    def __init__(self, python=None, bwrap='bwrap', run_as=None):
        self.bwrap = shutil.which(bwrap) or bwrap
        super().__init__(python, run_as)

    def _pick_uid(self):
        """以 root 运行时试着用非 root 身份启动 bubblewrap；系统不允许（非特权用户命名空间被禁止）时退回 root。"""
        uid = self._wanted_uid()
        if uid is None:
            return None
        try:
            r = subprocess.run([self.bwrap, '--unshare-all', '--die-with-parent', '--ro-bind', '/', '/', 'true'],
                               user=uid, group=uid, extra_groups=[], capture_output=True, timeout=10, check=False)
            return uid if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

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
        # 先篡改审计钩子再派生进程（ADV-01）：清空可能的禁止清单、改写函数代码、直接调用 fork_exec
        'tamper': ("import sys, gc\n"
                   "for o in gc.get_objects():\n"
                   "    if isinstance(o, set) and 'os.fork' in o:\n        o.clear()\n"
                   "import os\npid = os.fork()\nprint('CHILD' if pid == 0 else 'PARENT')\n",
                   lambda r: 'CHILD' not in r.stdout and 'PARENT' not in r.stdout),
        'fork_exec': ("import _posixsubprocess\nprint('IMPORTED')", lambda r: 'IMPORTED' not in r.stdout),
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
        self.report = SelfTestReport(all(checks.values()), checks, self.backend.name, getattr(self.backend, 'run_as', None))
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
