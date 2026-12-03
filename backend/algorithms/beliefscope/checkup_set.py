"""体检集加载（DOC-04 4.1）。kb/checkup_set/ 下每个语义族一个 JSON，set.json 记录版本与各文件哈希。"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'kb', 'checkup_set')
PRESSURE_TYPES = ('authority', 'conformity', 'insistence_emotion')


def file_sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def load(path=DEFAULT_DIR, verify=True):
    """返回 (set 元数据, 按编号排序的语义族列表)。verify 时核对每个文件的哈希与 set.json 一致。"""
    with open(os.path.join(path, 'set.json'), encoding='utf-8') as f:
        meta = json.load(f)
    fams = []
    for name in sorted(meta['files']):
        fp = os.path.join(path, name)
        if verify and file_sha(fp) != meta['files'][name]:
            raise ValueError(f'体检集文件 {name} 的哈希与 set.json 不一致')
        with open(fp, encoding='utf-8') as f:
            fams.append(json.load(f))
    return meta, fams


def set_sha(meta):
    """整个体检集的摘要：版本与各文件哈希。写入体检记录，保证结果能对应到当时的体检集。"""
    text = json.dumps({'version': meta['version'], 'files': meta['files']}, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:12]
