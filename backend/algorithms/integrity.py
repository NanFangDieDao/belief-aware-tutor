"""定版代码完整性校验（DOC-04 3.1，TC-027）：文件哈希必须与研究点二冻结清单一致。"""
import hashlib
import json
import os

FG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fieldguard')


def check_frozen(fg_dir=FG_DIR):
    """返回不一致的文件列表；空列表表示通过。"""
    manifest = json.load(open(os.path.join(fg_dir, 'FREEZE.json'), encoding='utf-8'))
    bad = []
    for rel, digest in manifest['files'].items():
        local = os.path.join(fg_dir, rel.split('/', 1)[1] if rel.startswith('fieldguard/') else rel)
        try:
            actual = hashlib.sha256(open(local, 'rb').read()).hexdigest()
        except FileNotFoundError:
            actual = None
        if actual != digest:
            bad.append(rel)
    return bad


def require_frozen(fg_dir=FG_DIR):
    bad = check_frozen(fg_dir)
    if bad:
        raise RuntimeError(f'研究点二定版文件与冻结清单不一致：{bad}')
