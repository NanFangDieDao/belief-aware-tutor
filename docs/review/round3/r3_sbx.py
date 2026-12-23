import sys
sys.path.insert(0, '.')
from app.core.sandbox_client import BwrapBackend, SandboxClient
b = BwrapBackend()
print('run_as', b.run_as)
print(SandboxClient(b).self_test('/home/user/belief-aware-tutor/backend'))
probes = {
 'status': "print(''.join(l for l in open('/proc/self/status') if l.split(':')[0] in ('Uid','Gid','CapInh','CapPrm','CapEff','CapBnd','CapAmb','NoNewPrivs','Seccomp')))",
 'setuid_bins': "import os\nprint([p for d in ('/usr/bin','/usr/sbin','/usr/lib') for p in (os.path.join(d,f) for f in os.listdir(d)) if os.path.isfile(p) and os.stat(p).st_mode & 0o4000][:20])",
 'setuid0': "import os\ntry:\n    os.setuid(0); print('ROOT!', os.getuid())\nexcept Exception as e:\n    print('setuid blocked', e)",
 'stdin': "import sys\nprint(repr(sys.stdin.read()[:50]) if sys.stdin else 'no stdin')",
 'thread_nonjudge': "import threading\nt=threading.Thread(target=lambda: print('thread ok'))\nt.start(); t.join()",
}
for k, c in probes.items():
    r = b.run(c, 5)
    print('==', k, r.ok, r.stdout[-700:], r.stderr[-300:])
