"""第 8 轮切分实测：对 make_corpus.py 生成的讲义直接跑解析与切分（规则部分，不调模型），打印章节树。
在 backend 目录下：python ../docs/review/round8/split_check.py（讲义目录 /tmp/r8corpus）"""
import sys, os, glob
sys.path.insert(0, '.')
from app.core import doc_parser as DP
from algorithms.kb_builder import split as SP
ext = {'.pdf': 'pdf', '.docx': 'docx', '.pptx': 'pptx', '.txt': 'txt', '.md': 'md'}
for p in sorted(glob.glob('/tmp/r8corpus/*')):
    ft = ext[os.path.splitext(p)[1]]
    try:
        blocks = DP.parse(p, ft)
    except Exception as e:
        print('##', os.path.basename(p), 'PARSE FAIL', e); continue
    secs = SP.sections(blocks, os.path.basename(p).rsplit('.', 1)[0], ask=None)
    print('##', os.path.basename(p), len(secs), '节')
    for s in secs:
        print(f"  {s['n']:>2} {s['kind']:<7} {(s.get('skip_reason') or ''):<10} {' › '.join(s.get('path') or [])} | {s['title']} ({len(s['text'])}字) {s.get('loc_from')}")
