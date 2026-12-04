"""TC-027：定版文件哈希校验。"""
import shutil

from algorithms import integrity


def test_frozen_files_match_manifest():
    assert integrity.check_frozen() == []


def test_tampered_file_is_detected(tmp_path):
    fg = tmp_path / 'fieldguard'
    shutil.copytree(integrity.FG_DIR, fg)
    with open(fg / 'rules.py', 'a', encoding='utf-8') as f:
        f.write('\n# 改动\n')
    assert integrity.check_frozen(str(fg)) == ['fieldguard/rules.py']
