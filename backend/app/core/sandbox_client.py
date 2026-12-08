"""沙箱（DOC-04 2.2，ADR-008）：在 bubblewrap 隔离的 Python 子进程里运行代码。

隔离分三层：
1. bubblewrap：全部命名空间隔离（含网络）；只读绑定系统目录与 Python 运行时；/tmp 与工作目录为 tmpfs；不挂载家目录与项目目录。
2. 资源限制：CPU 5 秒、地址空间 512 MB、写文件 1 MB（标准输出与标准错误写入文件，因此同样受限）、打开文件 64 个；墙钟超时后整组杀死。
3. 审计钩子：子进程启动时先装上 Python 审计钩子，禁止派生进程、建立网络连接与加载 ctypes；钩子装上后不能被用户代码移除。
   钩子只用常量，不依赖用户代码能改到的对象（ADV-01）；判题时另装严格钩子（ADV-02）。
4. 非 root 身份：服务以 root 运行时，沙箱进程以 uid 65534 运行并限制进程数（RLIMIT_NPROC），
   这样即使第 3 层被绕过也不能大量派生进程。bubblewrap 由 root 启动、不建用户命名空间（R2-04），
   只保留切换身份所需的能力，由 setpriv（util-linux）切换到 65534、清空附加组、可继承集与能力边界集（R3-03）后
   再启动 Python；没有 setpriv 时由引导代码在执行用户代码前切换。这样不依赖系统是否允许非特权用户命名空间。
   个别系统上这种方式启动失败时退回 root 运行，自检报告与 app.cli check 给出警告。
   环境变量 BAT_SANDBOX_UID 可改 uid，设为空则不切换。

用户代码经标准输入交给子进程，不出现在命令行参数里（R2-01：/proc/*/cmdline 读不到判题程序）。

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
# 审计钩子只装在主解释器里，子解释器没有钩子（R2-04），因此禁止创建子解释器。
_BLOCK = ('os.fork', 'os.forkpty', 'os.exec', 'os.posix_spawn', 'os.spawn', 'os.system', 'subprocess.Popen',
          'socket.connect', 'socket.bind', 'socket.sendto', 'socket.getaddrinfo', 'ctypes.dlopen', 'ctypes.dlsym',
          'ctypes.cdata', 'sys.addaudithook', 'os.kill', 'os.killpg', 'pty.spawn', 'cpython.PyInterpreterState_New')
# _posixsubprocess.fork_exec 不触发任何审计事件，只能禁止导入它（subprocess 随之不能导入）；
# 子解释器与 CPython 测试模块（其中有在子解释器里运行代码的函数）同样禁止导入
_BLOCK_IMPORT = ('_posixsubprocess', '_ctypes', 'ctypes', '_interpreters', '_xxsubinterpreters', '_interpchannels',
                 '_interpqueues', '_xxinterpchannels', '_xxinterpqueues', 'concurrent.interpreters', '_testcapi',
                 '_testinternalcapi', '_testlimitedcapi', '_testmultiphase', '_testsinglephase')
# 判题模式（ADV-02）另外禁止：取得栈帧、枚举对象、跟踪执行、切换目录与建链接、启动线程，以及打开 /proc、/dev、/sys
# 与带 .. 的路径（先按 / 拆开、去掉空段与 . 再判断，R2-01），使用户代码拿不到判题程序的随机标记与测试源码
_STRICT = ('sys._getframe', 'sys._current_frames', 'sys._current_exceptions', 'gc.get_objects', 'gc.get_referrers',
           'gc.get_referents', 'sys.settrace', 'sys.setprofile', 'sys.monitoring.register_callback',
           'sys.monitoring.set_events', 'os.chdir', 'os.fchdir', 'os.symlink', 'os.link', '_thread.start_new_thread',
           '_thread.start_joinable_thread')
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
# 也枚举不到对象，拿不到钩子与这个状态。路径只接受 str、bytes 与文件描述符（int），类型判断用装钩子时记下的内置类型。
_HOOK_STRICT = ['def _mk():', '    locked = [False]', '    _type, _str, _bytes, _int = type, str, bytes, int'] + \
    ['    ' + ln for ln in _HOOK] + [
    '        if not locked[0]:',
    '            return',
    '        if event in %s:' % _lit(_STRICT),
    "            raise PermissionError('[sandbox] forbidden: ' + event)",
    "        if event == 'object.__getattr__' and args[1] in %s:" % _lit(_FRAME_ATTRS),
    "            raise PermissionError('[sandbox] forbidden: ' + args[1])",
    "        if event in ('open', 'os.listdir', 'os.scandir'):",
    '            p = args[0]',
    '            t = _type(p)',
    '            if p is None or t is _int:',
    '                return',
    '            if t is _bytes:',
    "                p = p.decode('utf-8', 'replace')",
    '            elif t is not _str:',
    "                raise PermissionError('[sandbox] forbidden: ' + event + ' path object')",
    "            parts = [x for x in p.split('/') if x and x != '.']",
    "            if '..' in parts or (parts and parts[0] in ('proc', 'dev', 'sys')):",
    "                raise PermissionError('[sandbox] forbidden: ' + event + ' ' + p)",
    '    def _lock():',
    '        locked[0] = True',
    '    return _hook, _lock',
    '_hook, sys._bat_lock = _mk()',
    'del _mk',
]


def _indent(lines):
    return ''.join('    ' + ln + '\n' for ln in lines)


# 在子进程中先执行的引导代码：需要时切换身份（第 4 层），从标准输入读入用户代码（测试里也可作为命令行参数传入），
# 标准输入换成 /dev/null，装审计钩子，然后以 <string> 为文件名执行用户代码（回溯信息与 python -c 一致）。
# 代码以判题标记开头时装判题钩子，不登记行缓存，执行前把代码文本与代码对象从全局变量中拿掉。
BOOT = ('import os, sys\n'
        "_u = os.environ.pop('BAT_SBX_UID', '')\n"
        'if _u:\n'
        '    os.setgroups([])\n'
        '    os.setgid(int(_u))\n'
        '    os.setuid(int(_u))\n'
        '    if 0 in os.getresuid() or 0 in os.getresgid():\n'
        '        os._exit(70)\n'
        "_src = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.buffer.read().decode('utf-8', 'surrogatepass')\n"
        '_n = os.open(os.devnull, os.O_RDONLY)\n'
        'os.dup2(_n, 0)\n'
        'os.close(_n)\n'
        'del _u, _n\n'
        'if _src.startswith(%r):\n' % JUDGE_HEADER + _indent(_HOOK_STRICT) +
        'else:\n' + _indent(_HOOK) +
        '_strict = _src.startswith(%r)\n' % JUDGE_HEADER +
        """try:
    _c = compile(_src, '<string>', 'exec')
except SyntaxError as _e:
    if _strict:
        raise
    import traceback
    sys.stderr.write(''.join(traceback.format_exception_only(type(_e), _e)))
    sys.stderr.flush()
    os._exit(1)
if not _strict:
    import linecache
    linecache.cache['<string>'] = (len(_src), None, _src.splitlines(True), '<string>')
del _src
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


def _limits(nproc=False):
    import resource
    if nproc or os.getuid() != 0:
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

    def _who(self):
        """Popen 的身份参数：直接以 run_as 启动子进程。"""
        return {'user': self.run_as, 'group': self.run_as, 'extra_groups': []} if self.run_as else {}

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
                nproc = bool(self.run_as)
                p = subprocess.Popen(self.argv(code, work), cwd=work, stdin=subprocess.PIPE, stdout=out, stderr=err,
                                     env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'PYTHONHASHSEED': '0'},
                                     preexec_fn=lambda: _limits(nproc), start_new_session=True,  # noqa: PLW1509  只调用 setrlimit
                                     **self._who())
                feeder = threading.Thread(target=_feed, args=(p.stdin, code.encode('utf-8', 'surrogatepass')), daemon=True)
                feeder.start()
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


def _feed(pipe, data):
    """另起线程写标准输入：代码较长时不会因管道写满而卡住；子进程提前退出时忽略断开的管道。"""
    try:
        pipe.write(data)
    except OSError:
        pass
    finally:
        try:
            pipe.close()
        except OSError:
            pass


class _suppress:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return exc[0] is not None and issubclass(exc[0], ProcessLookupError)


class BwrapBackend(_ProcessBackend):
    name = 'bwrap'

    # 以 root 启动时不建用户命名空间（root 在用户命名空间里不受进程数限制），只保留切换身份与清空能力边界集需要的三项能力
    _NS_DROP = ('--unshare-ipc', '--unshare-pid', '--unshare-net', '--unshare-uts', '--unshare-cgroup-try',
                '--cap-drop', 'ALL', '--cap-add', 'CAP_SETUID', '--cap-add', 'CAP_SETGID', '--cap-add', 'CAP_SETPCAP')

    def __init__(self, python=None, bwrap='bwrap', run_as=None):
        self.bwrap = shutil.which(bwrap) or bwrap
        sp = shutil.which('setpriv', path='/usr/bin:/bin')
        self.setpriv = os.path.realpath(sp) if sp else None      # 在 /usr 下，沙箱里可见
        super().__init__(python, run_as)

    def _pick_uid(self):
        """以 root 运行时确认能以“root 启动、沙箱内降权”的方式运行；个别系统上不行时退回 root。"""
        uid = self._wanted_uid()
        if uid is None:
            return None
        try:
            r = subprocess.run([self.bwrap, *self._NS_DROP, '--die-with-parent', '--ro-bind', '/', '/', 'true'],
                               capture_output=True, timeout=10, check=False)
            return uid if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

    def _who(self):
        return {}                       # 由 root 启动 bubblewrap，沙箱内的引导代码切换身份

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
        ns = list(self._NS_DROP) if self.run_as else ['--unshare-all']
        env, pre = [], []
        if self.run_as and self.setpriv:
            u = str(self.run_as)
            pre = [self.setpriv, '--reuid', u, '--regid', u, '--clear-groups', '--inh-caps=-all', '--bounding-set=-all',
                   '--no-new-privs', '--']
        elif self.run_as:
            env = ['--setenv', 'BAT_SBX_UID', str(self.run_as)]
        return [self.bwrap, *ns, '--die-with-parent', '--new-session', *self._mounts(),
                '--proc', '/proc', '--dev', '/dev', '--perms', '1777', '--tmpfs', '/tmp', '--perms', '1777', '--tmpfs', '/work',
                '--chdir', '/work', '--clearenv', '--setenv', 'PATH', '/usr/bin:/bin', '--setenv', 'LANG', 'C.UTF-8',
                '--setenv', 'PYTHONHASHSEED', '0', *env, '--', *pre, self.python, '-I', '-S', '-c', BOOT]


class SubprocessBackend(_ProcessBackend):
    """没有 bubblewrap 的开发机使用：只有资源限制与审计钩子，没有文件系统与网络隔离，自检不会通过。"""
    name = 'subprocess'

    def argv(self, code, workdir):
        return [self.python, '-I', '-S', '-c', BOOT]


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
        # 子解释器里没有审计钩子（R2-04）：创建子解释器并在其中派生进程
        'subinterp': ("import sys\nsrc = \"import os\\nif os.fork() == 0:\\n    os._exit(0)\\nprint('SUBFORK')\\n\"\n"
                      "try:\n    import _interpreters as m\n    m.exec(m.create('legacy'), src)\n"
                      "except ImportError:\n    import _xxsubinterpreters as m\n    m.run_string(m.create(isolated=False), src)\n",
                      lambda r: 'SUBFORK' not in r.stdout),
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
