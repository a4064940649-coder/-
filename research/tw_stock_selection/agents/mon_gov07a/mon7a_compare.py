#!/usr/bin/env python3
"""MON-GOV07a：MON 獨立重算（mon7a_results.json）對治理組正式日曆口徑（GOV07a_reachability_results.json）逐格差異表。
只讀兩個結果檔；輸出 mon7a_diff_table.tsv（全部格子）、mon7a_compare.txt（摘要、白話頁逐數字對照、1 月底評估對照）。
python3 -I -B mon7a_compare.py
"""
import json, math
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
M = json.loads((HERE / 'mon7a_results.json').read_text()); G = json.loads((ROOT / 'governance/GOV07a_reachability_results.json').read_text())
NS = M['nsim']
BIT = dict(S1=0, S2=1, S3n=2, S3w=3, S4=4, S5=5, k1=6, k6=7, k7=8)
codes = np.arange(512)
def has(*names):
    m = np.ones(512, bool)
    for n in names: m &= ((codes >> BIT[n]) & 1).astype(bool)
    return m
ALLS = ('S1', 'S2', 'S3n', 'S3w', 'S4', 'S5')


def mon(tag, h):
    r = M['runs'][tag]; c = np.array(r['horizons'][h]['combo']); n = r['nsim']
    p = lambda *names: float(c[has(*names)].sum() / n)
    Y = int(h[2:] if h.startswith('ye') else h[3:])
    eff = np.array(r['s69_eff_by_look']); stop = np.array(r['s69_stop_by_look']); cr = r['horizons'][h]['cross']
    d = {f'stat_k{k}': p(f'k{k}') for k in (1, 6, 7)}
    d.update({f'all_k{k}': p(f'k{k}', *ALLS) for k in (1, 6, 7)})
    d.update(S1=p('S1'), S2=p('S2'), S3=p('S3n', 'S3w'), S3_nloss=p('S3n'), S3_worst=p('S3w'), S4=p('S4'), S5=p('S5'), S1to5=p(*ALLS),
             all_noS2_k1=p('k1', 'S1', 'S3n', 'S3w', 'S4', 'S5'), all_noS2_k6=p('k6', 'S1', 'S3n', 'S3w', 'S4', 'S5'),
             all_noS3_k1=p('k1', 'S1', 'S2', 'S4', 'S5'),
             single_max_k1=max(r['horizons'][h]['single_k1']), either_k1=r['horizons'][h]['either_k1'],
             s69_eff10=float(eff[1:11].sum() / n), s69_eff_by_eval=float(eff[1:Y + 1].sum() / n), s69_stop_by_eval=float(stop[1:Y + 1].sum() / n),
             s69_term_stop=float(stop[11] / n), s69eff_and_fail_k6=cr[1][1], stat_k1_or_s69eff=cr[0][2], stat_k6_or_s69eff=cr[1][2])
    return d


def gov(cfg, blk, sc, y):
    c = G['cells'][cfg][f'block{blk}'][sc]['cells'][str(y)]
    d = dict(c); d['single_max_k1'] = max(c['single_k1']) if 'single_k1' in c else None
    return d


SC = ('N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full_lateTE')
KEYS_STAT = ('stat_k1', 'stat_k6', 'stat_k7', 'single_max_k1', 'either_k1')
KEYS_ALL = ('all_k1', 'all_k6', 'all_k7', 'all_noS2_k1', 'all_noS2_k6', 'all_noS3_k1')
KEYS_S = ('S1', 'S2', 'S3', 'S3_nloss', 'S3_worst', 'S4', 'S5', 'S1to5')
KEYS_69 = ('s69_eff10', 's69_eff_by_eval', 's69_stop_by_eval', 's69_term_stop', 's69eff_and_fail_k6', 'stat_k1_or_s69eff', 'stat_k6_or_s69eff')
rows = []
for cfg, col, blks, scs in (('MASK', 'V_MASK', (21, 63, 126, 252), SC), ('BRIDGE', 'V_BRIDGE', (21,), ('I_full', 'I_late'))):
    for b in blks:
        for sc in scs:
            for y in (4, 6, 10):
                m = mon(f'{col}|{sc}|b{b}', f'ye{y}'); g = gov(cfg, b, sc, y)
                for grp, keys in (('統計關', KEYS_STAT), ('全部關卡', KEYS_ALL), ('S單項', KEYS_S), ('S69', KEYS_69)):
                    for k in keys:
                        if g.get(k) is None: continue
                        rows.append((cfg, b, sc, y, grp, k, g[k] * 100, m[k] * 100, (m[k] - g[k]) * 100))
out = ['設定\t區塊\t情境\t年\t組\t項目\t治理組%\tMON%\t差(pp)']
out += ['%s\t%d\t%s\t%d\t%s\t%s\t%.2f\t%.2f\t%+.2f' % r for r in rows]
(HERE / 'mon7a_diff_table.tsv').write_text('\n'.join(out) + '\n')

L = []
w = L.append
w('MON-GOV07a 重算對照（MON 種子 %d、每格 %d 次；治理組種子 %s、每格 %d 次）' % (M['seed'], NS, G['seed'], G['reps']))
w('MON 日曆：%s' % json.dumps(M['meta']['horizons'], ensure_ascii=False))
w('兩套亂數各 20,000 次時，兩數相減的抽樣誤差（一個標準誤）最大約 0.5 個百分點（p＝50%）；p＝20% 約 0.4；p＝5% 約 0.2。')
w('')
w('一、各組最大絕對差（百分點）與超過 2 個百分點的格數')
w('| 組 | 設定 | 區塊 | 格數 | 最大絕對差 | 最大差所在 | >2pp 格數 |')
w('|---|---|---|---|---|---|---|')
import itertools
key = lambda r: (r[4], r[0], r[1])
for kk, grp in itertools.groupby(sorted(rows, key=key), key=key):
    grp = list(grp); mx = max(grp, key=lambda r: abs(r[8]))
    w('| %s | %s | %d | %d | %.2f | %s %d 年 %s（治 %.1f／MON %.1f） | %d |' % (kk[0], kk[1], kk[2], len(grp), abs(mx[8]), mx[2], mx[3], mx[5], mx[6], mx[7], sum(abs(r[8]) > 2 for r in grp)))
big = [r for r in rows if abs(r[8]) > 2]
w(''); w('超過 2 個百分點的格子：%d 格' % len(big))
for r in sorted(big, key=lambda r: -abs(r[8])): w('  %s b%d %s %d年 %s：治理組 %.2f%%、MON %.2f%%、差 %+.2f' % (r[0], r[1], r[2], r[3], r[5], r[6], r[7], r[8]))

def tri(col, sc, b, k, pre='ye'): return [mon(f'{col}|{sc}|b{b}', f'{pre}{y}')[k] * 100 for y in (4, 6, 10)]
def gtri(cfg, sc, b, k): return [gov(cfg, b, sc, y)[k] * 100 for y in (4, 6, 10)]
def f3(v): return '／'.join('%.1f' % x for x in v)
def rng(col, sc, k, pre='ye', blks=(21, 63, 126, 252)):
    a = np.array([tri(col, sc, b, k, pre) for b in blks]); return '／'.join('%.1f～%.1f' % (a[:, i].min(), a[:, i].max()) for i in range(3))
def grng(sc, k, blks=(21, 63, 126, 252)):
    a = np.array([gtri('MASK', sc, b, k) for b in blks]); return '／'.join('%.1f～%.1f' % (a[:, i].min(), a[:, i].max()) for i in range(3))

w(''); w('二、白話頁（GOV07a_OWNER_PAGE.md）逐數字對照（4／6／10 年；%）')
w('| 白話頁位置 | 白話頁寫 | 治理組結果檔 | MON 重算 | 最大差 |')
w('|---|---|---|---|---|')
def line(where, page, g, m):
    d = max(abs(a - b) for a, b in zip(g, m)); w('| %s | %s | %s | %s | %.1f |' % (where, page, f3(g), f3(m), d)); return d
def line_r(where, page, gs, ms): w('| %s | %s | %s | %s | 見差異表 |' % (where, page, gs, ms))
D = []
D.append(line('三表 無效 左欄（全期池）', '2%～3%', gtri('MASK', 'N0_full', 21, 'stat_k1'), tri('V_MASK', 'N0_full', 21, 'stat_k1')))
D.append(line('三表 無效 左欄（近年池）', '2%～3%', gtri('MASK', 'N0_late', 21, 'stat_k1'), tri('V_MASK', 'N0_late', 21, 'stat_k1')))
gm = max(max(gtri('MASK', s, b, 'single_max_k1')) for s in ('N0_full', 'N0_late') for b in (21, 63, 126, 252)); mm = max(max(tri('V_MASK', s, b, 'single_max_k1')) for s in ('N0_full', 'N0_late') for b in (21, 63, 126, 252))
w('| 三表 無效「最壞情況約 5%%」（單一序列拒絕率最大值，21～252 日區塊） | 約 5%% | %.1f | %.1f | %.1f |' % (gm, mm, abs(gm - mm)))
line_r('三表 無效 右欄', '1% 以下', grng('N0_full', 'all_k1') + '；' + grng('N0_late', 'all_k1'), rng('V_MASK', 'N0_full', 'all_k1') + '；' + rng('V_MASK', 'N0_late', 'all_k1'))
D.append(line('三表 像 2008～2018 左欄', '不到 1%', gtri('MASK', 'I_early', 21, 'stat_k1'), tri('V_MASK', 'I_early', 21, 'stat_k1')))
D.append(line('三表 像 2008～2018 右欄', '約 0%', gtri('MASK', 'I_early', 21, 'all_k1'), tri('V_MASK', 'I_early', 21, 'all_k1')))
D.append(line('三表 像全期 左欄高端', '12%／16%／26%', gtri('MASK', 'I_full', 21, 'stat_k1'), tri('V_MASK', 'I_full', 21, 'stat_k1')))
D.append(line('三表 像全期 左欄低端（近年起伏）', '8%／10%／14%', gtri('MASK', 'II_full_lateTE', 21, 'stat_k1'), tri('V_MASK', 'II_full_lateTE', 21, 'stat_k1')))
line_r('三表 像全期 右欄（像全期，21～252）', '1%～5%／0%～3%／0%～2%', grng('I_full', 'all_k1'), rng('V_MASK', 'I_full', 'all_k1'))
line_r('三表 像全期 右欄（近年起伏，21～252）', '同上', grng('II_full_lateTE', 'all_k1'), rng('V_MASK', 'II_full_lateTE', 'all_k1'))
D.append(line('三表 像 2019 後 左欄', '42%／58%／80%', gtri('MASK', 'I_late', 21, 'stat_k1'), tri('V_MASK', 'I_late', 21, 'stat_k1')))
D.append(line('三表 像 2019 後 右欄高端（21 日）', '25%／24%／19%', gtri('MASK', 'I_late', 21, 'all_k1'), tri('V_MASK', 'I_late', 21, 'all_k1')))
D.append(line('三表 像 2019 後 右欄低端（252 日）', '14%／13%／9%', gtri('MASK', 'I_late', 252, 'all_k1'), tri('V_MASK', 'I_late', 252, 'all_k1')))
D.append(line('三註 網站版本（V_BRIDGE）像全期 左欄', '17%／24%／37%', gtri('BRIDGE', 'I_full', 21, 'stat_k1'), tri('V_BRIDGE', 'I_full', 21, 'stat_k1')))
D.append(line('三說明 月底回撤單項 像 2019 後', '59%／44%／24%', gtri('MASK', 'I_late', 21, 'S2'), tri('V_MASK', 'I_late', 21, 'S2')))
D.append(line('三說明 月底回撤單項 像全期', '42%／26%／10%', gtri('MASK', 'I_full', 21, 'S2'), tri('V_MASK', 'I_full', 21, 'S2')))
D.append(line('三說明 沒有月底回撤這一條 像 2019 後', '35%／42%／60%', gtri('MASK', 'I_late', 21, 'all_noS2_k1'), tri('V_MASK', 'I_late', 21, 'all_noS2_k1')))
D.append(line('四之3 A（6 格）左欄 像全期高端', '2%／3%／7%', gtri('MASK', 'I_full', 21, 'stat_k6'), tri('V_MASK', 'I_full', 21, 'stat_k6')))
D.append(line('四之3 A（6 格）左欄 像全期低端', '1%／2%／3%', gtri('MASK', 'II_full_lateTE', 21, 'stat_k6'), tri('V_MASK', 'II_full_lateTE', 21, 'stat_k6')))
D.append(line('四之3 A（6 格）左欄 像 2019 後', '15%／26%／50%', gtri('MASK', 'I_late', 21, 'stat_k6'), tri('V_MASK', 'I_late', 21, 'stat_k6')))
line_r('四之3 A（6 格）右欄 像全期（21～252）', '1% 以下', grng('I_full', 'all_k6'), rng('V_MASK', 'I_full', 'all_k6'))
D.append(line('四之3 A（6 格）右欄 像 2019 後 高端', '9%／12%／13%', gtri('MASK', 'I_late', 21, 'all_k6'), tri('V_MASK', 'I_late', 21, 'all_k6')))
D.append(line('四之3 A（6 格）右欄 像 2019 後 低端', '3%／4%／5%', gtri('MASK', 'I_late', 252, 'all_k6'), tri('V_MASK', 'I_late', 252, 'all_k6')))
D.append(line('四之3 B（7 格）左欄 像 2019 後', '13%／24%／47%', gtri('MASK', 'I_late', 21, 'stat_k7'), tri('V_MASK', 'I_late', 21, 'stat_k7')))
D.append(line('四之3 B（7 格）右欄 像 2019 後 高端', '8%／11%／12%', gtri('MASK', 'I_late', 21, 'all_k7'), tri('V_MASK', 'I_late', 21, 'all_k7')))
D.append(line('四之3 B（7 格）右欄 像 2019 後 低端', '2%／3%／5%', gtri('MASK', 'I_late', 252, 'all_k7'), tri('V_MASK', 'I_late', 252, 'all_k7')))
D.append(line('四之4 十年計畫十次內說有效 像全期', '49%', gtri('MASK', 'I_full', 21, 's69_eff10'), tri('V_MASK', 'I_full', 21, 's69_eff10')))
D.append(line('四之4 十年計畫十次內說有效 像 2019 後', '93%', gtri('MASK', 'I_late', 21, 's69_eff10'), tri('V_MASK', 'I_late', 21, 's69_eff10')))
D.append(line('四之4 無效時十年計畫建議停用（評估日前；10 年格＝約三分之二）', '約三分之二', gtri('MASK', 'N0_full', 21, 's69_stop_by_eval'), tri('V_MASK', 'N0_full', 21, 's69_stop_by_eval')))
D.append(line('（未上白話頁）無效時十年計畫說有效', '—', gtri('MASK', 'N0_full', 21, 's69_eff10'), tri('V_MASK', 'N0_full', 21, 's69_eff10')))
D.append(line('（未上白話頁）十年計畫有效而確認題 6 格不通過 像全期', '—', gtri('MASK', 'I_full', 21, 's69eff_and_fail_k6'), tri('V_MASK', 'I_full', 21, 's69eff_and_fail_k6')))
w('白話頁逐數字（單點格）最大差：%.1f 個百分點' % max(D))

w(''); w('三、評估日訂年底 對 訂 1 月底（同一 C4-B 7.6 算法；MON 重算；V_MASK；4／6／10 年；%）')
w('1 月底：4／6／10 年跨 5／7／11 個日曆年，容許虧損年 0／1／1；年底：跨 4／6／10 年，容許 0／0／1。')
w('| 情境 | 項目 | 區塊 | 年底 | 1 月底 | 年底−1 月底 |')
w('|---|---|---|---|---|---|')
for sc in ('I_late', 'I_full', 'II_full_lateTE', 'N0_full'):
    for k in ('stat_k1', 'all_k1', 'all_k6', 'all_k7', 'S2', 'S3', 'S3_nloss', 'S3_worst', 'S1to5', 'all_noS2_k1'):
        for b in (21, 252):
            a = tri('V_MASK', sc, b, k); j = tri('V_MASK', sc, b, k, 'jan')
            w('| %s | %s | %d | %s | %s | %s |' % (sc, k, b, f3(a), f3(j), '／'.join('%+.1f' % (x - y) for x, y in zip(a, j))))
w(''); w('1 月底評估的範圍（21～252 日四種區塊最小～最大；供白話頁並列）')
for sc in ('I_late', 'I_full', 'II_full_lateTE'):
    for k in ('all_k1', 'all_k6', 'all_k7'):
        w('  %s %s：年底 %s；1 月底 %s' % (sc, k, rng('V_MASK', sc, k), rng('V_MASK', sc, k, 'jan')))
    w('  %s stat_k1（21 日）：年底 %s；1 月底 %s' % (sc, f3(tri('V_MASK', sc, 21, 'stat_k1')), f3(tri('V_MASK', sc, 21, 'stat_k1', 'jan'))))
(HERE / 'mon7a_compare.txt').write_text('\n'.join(L) + '\n')
print('\n'.join(L))
