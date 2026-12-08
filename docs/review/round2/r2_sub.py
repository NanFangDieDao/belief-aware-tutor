import sys
sys.path.insert(0, '.')
from app.core.sandbox_client import BwrapBackend
b = BwrapBackend()
code = ("import _interpreters as m\ni = m.create('legacy')\nprint('created', i, flush=True)\n"
        "r = m.exec(i, \"import os\\nprint('in sub', flush=True)\\npid = os.fork()\\nif pid == 0:\\n    os._exit(0)\\nprint('SUBINTERP_FORK_OK', flush=True)\")\n"
        "print('ret', r, flush=True)\n")
r = b.run(code, 5)
print(r.ok, repr(r.stdout[-600:]), repr(r.stderr[-600:]))
