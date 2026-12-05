"""准备步骤一致性检查工具的流程（TC-079 的执行脚本；实际一致率在服务器上用真实审稿模型测得）。"""
import json

from tools import prep_check


def test_prep_check_runs_on_sample_units(mock_api, tmp_path):
    res = prep_check.run(mock_api, str(tmp_path), units=['DF', 'AL'])
    assert [u['unit'] for u in res['units']] == ['AL', 'DF']
    df = next(u for u in res['units'] if u['unit'] == 'DF')
    assert df['total'] == len(df['negations']) + len(df['judgements']) and set(df['judgements']) == {'DF5', 'DF11'}
    assert all(x['equivalent'] for x in df['negations'].values())
    saved = json.loads((tmp_path / 'prep_check.json').read_text(encoding='utf-8'))
    assert saved['agreement'] == res['agreement'] and (tmp_path / 'summary.md').exists()
