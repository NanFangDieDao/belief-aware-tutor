import sys
sys.path.insert(0, '.')
from app.core.sandbox_client import BwrapBackend
b = BwrapBackend()
code = ("import _interpreters as m\ni = m.create('legacy')\n"
        "m.exec(i, \"import os, time\\nn = 0\\nfor _ in range(200):\\n    try:\\n        pid = os.fork()\\n    except OSError as e:\\n        print('STOP', n, e, flush=True)\\n        break\\n    if pid == 0:\\n        time.sleep(2)\\n        os._exit(0)\\n    n += 1\\nprint('FORKED', n, flush=True)\")\n")
r = b.run(code, 5)
print(r.ok, repr(r.stdout[-300:]))
