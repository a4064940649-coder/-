#!/usr/bin/env python3
"""MON-25：(1) 成本 ×2 兩種解讀：A＝研究員實作（手續費、稅、0.3% 滑價、融券手續費 ×2；半跳動點不變；借券費 2% 不變）；
B＝PREREG 第三節「滑價＝半跳動點＋0.3%」全部 ×2（同長期基底 strict_x2：sl＝0.5×cm×tick/o＋xslip×cm）；借券費 2% 不變。
(2) 完整水下期改用「段內最大跌幅的谷底」（研究員 longlib.bears 的 trough）重算，確認與 results 相同。
沿用 m1_k1.py 前半（訊號、帳戶、統計），只改帳戶的成本倍數參數。python3 -I -B m3_x2_underwater.py > m3_out.txt"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
src = (H / 'm1_k1.py').read_text(encoding='utf-8').split('# ---------------------------------------------------------------- 主程式')[0]
src = src.replace("slp = 0.5 * tick(o) / o * cm + xs", "slp = 0.5 * tick(o) / o * HTM[0] + xs")
src = src.replace("b = p['v'] * borrow / 252 * cm", "b = p['v'] * borrow / 252 * (1.0 if cm > 0 else 0.0)")
assert src.count('HTM[0]') == 2
g = {'__file__': str(H / 'm1_k1.py'), '__name__': 'm1src', 'HTM': [1.0]}
exec(compile(src, 'm1_k1_part1', 'exec'), g)
np, pd = g['np'], g['pd']
RT = g['T'].surge_rt('B2')
ROWS = {s: g['build_rows'](RT, s, g['U']) for s in range(20)}
r = json.loads((H.parent / 'results.json').read_text())
out = {}
for name, ht in (('A_研究員實作（半跳動點×1）', 1.0), ('B_PREREG文字／基底一致（半跳動點×2）', 2.0)):
    g['HTM'][0] = ht
    E = []
    for s in range(20):
        nav, _ = g['short_account'](ROWS[s], g['LU3'], g['LD3'], borrow=0.02, cm=2.0)
        E.append(g['eval_path'](nav, g['BASE']['x2']))
    o = {}
    for k in ('TR', 'VA', 'FULL'):
        o[k] = dict(short=g['med'](g['get'](E, 'short', k, 'CAGR')), dC03=g['med'](g['get'](E, 'w0.3', k, 'dC')), dM03=g['med'](g['get'](E, 'w0.3', k, 'dM')))
    o['bears08'] = g['med'](g['get'](E, 'short_bears', '2008', 'seg_ret')); o['bears11'] = g['med'](g['get'](E, 'short_bears', '2011', 'seg_ret'))
    out[name] = o
    print(name, {k: (round(v['short']['median'] * 100, 2), round(v['dC03']['median'] * 100, 2), round(v['dM03']['median'] * 100, 2)) for k, v in o.items() if k in ('TR', 'VA', 'FULL')},
          '2008段', round(o['bears08']['median'] * 100, 2), '2011段', round(o['bears11']['median'] * 100, 2))
K = r['K1']['cost_x2']
print('研究員 results cost_x2', {k: (round(K['short'][k]['CAGR']['median'] * 100, 2), round(K['combo_w0.3'][k]['d_CAGR']['median'] * 100, 2),
                                    round(K['combo_w0.3'][k]['d_maxDD']['median'] * 100, 2)) for k in ('TR', 'VA', 'FULL')},
      '2008段', round(K['short_bears']['2008']['seg_ret']['median'] * 100, 2), '2011段', round(K['short_bears']['2011']['seg_ret']['median'] * 100, 2))
# 水下期（段內最大跌幅的谷底）
g['HTM'][0] = 1.0
b3 = g['BASE']['v3']
navs = {s: g['ser'](g['short_account'](ROWS[s], g['LU3'], g['LD3'])[0]) for s in range(20)}
for k, (a, b) in g['BEARS'].items():
    seg = b3.loc[a:b]; dd = seg / seg.cummax() - 1; trd = dd.idxmin()
    pk = b3.loc[:trd].idxmax(); pv = b3.loc[pk]
    aft = b3.loc[pk:]; rec = aft[aft >= pv].index; rec = rec[1] if len(rec) > 1 else None
    span = b3.loc[pk:rec]; dep = float(span.min() / pv - 1)
    sr = [float(navs[s].loc[pk:rec].iloc[-1] / navs[s].loc[pk:rec].iloc[0] - 1) for s in range(20)]
    dd2 = []
    for s in range(20):
        c = g['overlay'](b3, navs[s], 0.3).loc[pk:rec]
        dd2.append(float((c / c.cummax() - 1).min()) - dep)
    print(f'水下 {k:8s} {pk.date()}→{span.idxmin().date()}→{rec.date() if rec is not None else None} 深 {dep*100:.2f} 短腿中位 {np.median(sr)*100:.2f} n+ {sum(x > 0 for x in sr)} 組合淺 {np.median(dd2)*100:.2f}')
(H / 'm3_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
