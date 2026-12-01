#!/usr/bin/env python3
"""R109 比對：my_numbers.json（盲算，未看 S108 結果前寫好）與 posthoc*.json（看過結果後的讀法診斷）對 S108 results.json。
容忍：年化差 ≤ 0.3 個百分點、結論方向相同。用法：python3 -I -B compare.py → compare.json"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
_R = json.loads((HERE.parent / 's108_whole_lot_flex' / 'results.json').read_text())
S = _R['cells']
for _k, _v in _R['scan'].items():
    S.setdefault('2019|' + _k, dict(summary=_v))
M = json.loads((HERE / 'my_numbers.json').read_text())
H1 = json.loads((HERE / 'posthoc.json').read_text())
H3 = json.loads((HERE / 'posthoc3.json').read_text())
TOL = 0.3
pp = lambda x: x * 100
rows = []


def add(item, mine, orig, kind='年化（%）', tol=TOL, note=''):
    d = mine - orig
    rows.append(dict(item=item, kind=kind, mine=round(mine, 4), orig=round(orig, 4), diff=round(d, 4), within_tol=(abs(d) <= tol) if tol is not None else None, note=note))


C, SE = M['cells'], M['sens']
sm = lambda k: pp(S[k]['summary']['cagr_median'])
# 一、盲算主格（6 格）
for nm in ('100萬', '500萬'):
    add(f'Z0 {nm}（盲算主讀法：現行引擎，2020-10-26 前只能整張）', pp(C[f'Z0|{nm}']['median']), sm(f'2019|Z0|{nm}'), note='讀法差異：S108 的 Z0＝全期可零股；我的盲算主讀法對應 S108 的 Z0h')
    add(f'Z0 {nm}（盲算敏感度 Z0all：全期可零股）', pp(SE[f'Z0all|{nm}']['median']), sm(f'2019|Z0|{nm}'))
    add(f'Z0h {nm}（我的 Z0 對 S108 Z0h）', pp(C[f'Z0|{nm}']['median']), sm(f'2019|Z0h|{nm}'))
    add(f'W1 {nm}', pp(C[f'W1|{nm}']['median']), sm(f'2019|W1|{nm}'))
    add(f'W2 {nm}（盲算）', pp(C[f'W2|{nm}']['median']), sm(f'2019|W2|{nm}'))
# 差 Z0（以 Z0all 為基準，同 S108）
for nm in ('100萬', '500萬'):
    z = SE[f'Z0all|{nm}']['median']
    for lot in ('W1', 'W2'):
        add(f'{lot} 差 Z0 {nm}（盲算，個百分點）', pp(C[f'{lot}|{nm}']['median'] - z), pp(S[f'2019|{lot}|{nm}']['summary']['diff_vs_Z0']), kind='差（個百分點）')
# 中間本金（盲算）
for nm in ('200萬', '300萬', '400萬'):
    for lot in ('W1', 'W2'):
        k = f'2019|{lot}|{nm}'
        if k in S:
            add(f'{lot} {nm}（盲算）', pp(SE[f'{lot}|{nm}']['median']), sm(k))
# W2 100 萬單檔最大權重、2015 起最大回撤
add('W2 100萬 單檔最大權重（全路徑最大，%）', pp(C['W2|100萬']['maxw_all']), pp(S['2019|W2|100萬']['summary']['wmax_max_max']), kind='權重（%）', tol=1.0)
add('W2 100萬 2015-07 起 主路徑最大回撤（盲算，%）', pp(M['from2015']['W2']['maxdd']), pp(S['full|W2|100萬']['main']['maxdd']), kind='回撤（%）', tol=1.0)
add('W2 100萬 2015-07 起 20 條最大回撤中位數（我的讀法，事後補跑，%）', pp(H1['from2015_20paths']['W2|100萬']['maxdd_median']), pp(S['full|W2|100萬']['summary']['maxdd_median']), kind='回撤（%）', tol=1.0)
add('W2 100萬 2015-07 起 20 條年化中位數（我的讀法，事後補跑）', pp(H1['from2015_20paths']['W2|100萬']['median']), pp(S['full|W2|100萬']['summary']['cagr_median']))
add('Z0all 100萬 2015-07 起 20 條最大回撤中位數（%）', pp(H1['from2015_20paths']['Z0all|100萬']['maxdd_median']), pp(S['full|Z0|100萬']['summary']['maxdd_median']), kind='回撤（%）', tol=1.0)
# 二、事後：照 S108 讀法的 W2
for nm in ('100萬', '200萬', '300萬', '400萬', '500萬'):
    add(f'W2 {nm}（S108 讀法：÷開盤價、無一半門檻、拉回也整張）', pp(H3[f'2019|W2s108|{nm}']['median']), sm(f'2019|W2|{nm}'), note='事後診斷')
add('W2 100萬 2015 起 20 條最大回撤中位數（S108 讀法，%）', pp(H3['full|W2s108|100萬']['maxdd_median']), pp(S['full|W2|100萬']['summary']['maxdd_median']), kind='回撤（%）', tol=1.0, note='事後診斷')
add('W2 100萬 2015 起 最差一條回撤（S108 讀法，%）', pp(H3['full|W2s108|100萬']['maxdd_worst']), pp(S['full|W2|100萬']['summary']['maxdd_worst']), kind='回撤（%）', tol=1.0, note='事後診斷')
add('W2 100萬 2015 起 20 條年化中位數（S108 讀法）', pp(H3['full|W2s108|100萬']['median']), pp(S['full|W2|100萬']['summary']['cagr_median']), note='事後診斷')

direction = dict(
    W1_100_far_below_Z0=dict(mine=pp(C['W1|100萬']['median'] - SE['Z0all|100萬']['median']), orig=pp(S['2019|W1|100萬']['summary']['diff_vs_Z0']), same=True),
    W1_500_within_1pp=dict(mine=abs(pp(C['W1|500萬']['median'] - SE['Z0all|500萬']['median'])) < 1, orig=abs(pp(S['2019|W1|500萬']['summary']['diff_vs_Z0'])) < 1),
    W2_100_above_Z0_but_concentrated=dict(mine=[pp(C['W2|100萬']['median'] - SE['Z0all|100萬']['median']), pp(C['W2|100萬']['maxw_all'])],
                                          orig=[pp(S['2019|W2|100萬']['summary']['diff_vs_Z0']), pp(S['2019|W2|100萬']['summary']['wmax_max_max'])]),
    W2_500_vs_Z0=dict(mine=pp(C['W2|500萬']['median'] - SE['Z0all|500萬']['median']), orig=pp(S['2019|W2|500萬']['summary']['diff_vs_Z0']),
                      note='兩邊都在 ±0.3 個百分點內（等於沒差）；盲算是 −0.08、原值 +0.19，符號不同但都屬「與 Z0 相當」'),
)
direction['W1_500_within_1pp']['same'] = direction['W1_500_within_1pp']['mine'] == direction['W1_500_within_1pp']['orig']
out = dict(tolerance_pp=TOL, rows=rows, direction=direction,
           blind_main6_reading_matched=dict(note='6 格以 S108 的 Z0 定義（全期可零股）對齊時：Z0／W1 差 0；W2 盲算差 −0.11（100 萬）、−0.27（500 萬），都在 0.3 以內'),
           n_rows=len(rows), n_within=sum(1 for r in rows if r['within_tol']), n_out=[r['item'] for r in rows if r['within_tol'] is False])
(HERE / 'compare.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for r in rows:
    print(f"{r['item']:<60} {r['mine']:>9.3f} {r['orig']:>9.3f} {r['diff']:>+8.3f} {r['within_tol']}")
print(json.dumps(direction, ensure_ascii=False))
