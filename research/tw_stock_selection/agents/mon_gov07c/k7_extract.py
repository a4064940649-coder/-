#!/usr/bin/env python3
"""MON-GOV07c：k＝7 口徑補列（D-188 ⑦）。
性質：只讀兩份既有可達性結果檔，取出其中已算好、但 GOV07b 提案未印出的 k＝7 格；不做新的抽樣、不跑策略回測、不讀任何前推或實盤淨值。試驗數 +0。
來源：(G) governance/GOV07a_reachability_results.json（治理組程式，20,000 次，種子 2026121802，2028 年起等長月）
      (M) agents/mon_gov07a/mon7a_results.json（稽核部程式，20,000 次，種子 77190318，2028 年起近似日曆）
兩份都以 z(1−0.05÷7) 為門檻、四條序列 PSR 與 HAC t 全過為「通過」（只看超額）。門檻數值與成員是誰無關。
用途限制：可達性表，不得用來調整任何門檻。
執行：python3 -I -B k7_extract.py"""
import json, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
GP = ROOT / 'governance/GOV07a_reachability_results.json'; MP = ROOT / 'agents/mon_gov07a/mon7a_results.json'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
G = json.loads(GP.read_text()); M = json.loads(MP.read_text())
out = dict(sources={str(GP.relative_to(ROOT)): sha(GP), str(MP.relative_to(ROOT)): sha(MP)}, z7=dict(G=G['z_k']['7'], M=M['z']['7']), nsim=dict(G=G['reps'], M=M['nsim']))
SC = ['N0_full', 'N0_late', 'I_early', 'I_full', 'II_full_lateTE', 'I_late']
NAME = {'N0_full': '無效（全期池）', 'N0_late': '無效（近年池）', 'I_early': '像 2008～2018', 'I_full': '像 2008～2026 全期',
        'II_full_lateTE': '全期平均、近年起伏', 'I_late': '像 2019 年以後'}
# ---- M：combo 位元 6+i＝k 的第 i 個（1,6,7）通過；cross[i]＝[S69 評估日前有效且不通過, S69 十次內有效且不通過, 通過或 S69 有效, 通過且評估日前停用]
def m_cell(tag, h, ki):
    r = M['runs'][tag]; n = r['nsim']; c = r['horizons'][h]['combo']
    p = sum(v for code, v in enumerate(c) if code >> (6 + ki) & 1) / n
    x = r['horizons'][h]['cross'][ki]
    eff_any = sum(r['s69_eff_by_look'][1:11]) / n
    nl = int(h[2:]); eff_by = sum(r['s69_eff_by_look'][1:nl + 1]) / n; stop_by = sum(r['s69_stop_by_look'][1:nl + 1]) / n
    return dict(pass_=p, eff_before_fail=x[0], eff_any_fail=x[1], pass_or_eff=x[2], pass_and_stopped=x[3], s69_eff_any=eff_any, s69_eff_by_eval=eff_by, s69_stop_by_eval=stop_by)
# ---- G：cells[config][block][scenario]['cells'][year][key]
def g_keys():
    b = G['cells']['MASK']; blk = list(b.keys()); return blk, list(b[blk[0]].keys())
gblk, gsc = g_keys()
out['G_blocks'] = gblk; out['G_scenarios'] = {c: G['cells']['MASK'][gblk[0]][c]['desc'] for c in gsc}
def g_cell(blk, code, y, key):
    try: return G['cells']['MASK'][blk][code]['cells'][y][key]
    except KeyError: return None
tab = {}
for b in (21, 63, 126, 252):
    for s in SC:
        for h in ('ye4', 'ye6', 'ye10'):
            for ki, k in ((1, 6), (2, 7)):
                tab[f'M|b{b}|{s}|{h}|k{k}'] = m_cell(f'V_MASK|{s}|b{b}', h, ki)
out['M'] = tab
gt = {}
for b in gblk:
    for c in gsc:
        for y in ('4', '6', '10'):
            for k in (6, 7):
                gt[f'G|{b}|{c}|{y}|k{k}'] = {key: g_cell(b, c, y, key if '%' not in key else key % k) for key in
                                              (f'stat_k{k}', f's69eff_and_fail_k{k}', f'stat_k{k}_or_s69eff', f'stat_k{k}_and_s69stop', 's69_eff10', 's69_eff_by_eval', 's69_stop_by_eval')}
out['G'] = gt
(HERE / 'k7_extract_results.json').write_text(json.dumps(out, indent=1, ensure_ascii=False))
pc = lambda v: '—' if v is None else f'{v*100:.1f}'
L = []
L.append('MON-GOV07c k＝7 補列（只看超額；V_MASK；%；每格 20,000 次；單格抽樣誤差約 ±0.1～0.7 個百分點）')
L.append(f"z7：G {out['z7']['G']:.6f}　M {out['z7']['M']:.6f}")
L.append('')
L.append('表一　6 年期（評估日 2032 年底）通過機率，k＝7（括號內 k＝6 對照）。M＝稽核部，四種區塊 21／63／126／252 日')
L.append('| 情境 | M b21 | M b63 | M b126 | M b252 | M 範圍 k7 |')
for s in SC:
    v7 = [tab[f'M|b{b}|{s}|ye6|k7']['pass_'] for b in (21, 63, 126, 252)]; v6 = [tab[f'M|b{b}|{s}|ye6|k6']['pass_'] for b in (21, 63, 126, 252)]
    L.append(f'| {NAME[s]} | ' + ' | '.join(f'{pc(a)}（{pc(c)}）' for a, c in zip(v7, v6)) + f' | {pc(min(v7))}～{pc(max(v7))} |')
L.append('')
L.append('表一之二　治理組結果檔同格（G；情境代碼照該檔）')
for b in gblk:
    for c in gsc:
        v = gt[f'G|{b}|{c}|6|k7']['stat_k7']; v6 = gt[f'G|{b}|{c}|6|k6']['stat_k6']
        if v is not None: L.append(f"  G {b} {c}（{out['G_scenarios'][c]}）：k7 {pc(v)}（k6 {pc(v6)}）")
L.append('')
L.append('表二　十年計畫與本題結論不一致（6 年期；k＝7；括號 k＝6）。M b21')
L.append('| 情境 | 十年計畫十次內說有效 | 其中 2032 年底前（6 次內）已說有效 | 十次內說有效而本題不通過 | 2032 年底前已說有效而本題不通過 | 本題通過或十年計畫有效 | 2032 年底前十年計畫建議停用 |')
for s in SC:
    a = tab[f'M|b21|{s}|ye6|k7']; c = tab[f'M|b21|{s}|ye6|k6']
    L.append(f"| {NAME[s]} | {pc(a['s69_eff_any'])} | {pc(a['s69_eff_by_eval'])} | {pc(a['eff_any_fail'])}（{pc(c['eff_any_fail'])}） | {pc(a['eff_before_fail'])}（{pc(c['eff_before_fail'])}） | {pc(a['pass_or_eff'])}（{pc(c['pass_or_eff'])}） | {pc(a['s69_stop_by_eval'])} |")
L.append('')
L.append('表二之二　同上「十次內說有效而本題不通過」4／6／10 年期，k＝7（k＝6）；M b21 與 G 主區塊')
for s in SC:
    L.append(f'  M {NAME[s]}：' + '／'.join(f"{pc(tab[f'M|b21|{s}|{h}|k7']['eff_any_fail'])}（{pc(tab[f'M|b21|{s}|{h}|k6']['eff_any_fail'])}）" for h in ('ye4', 'ye6', 'ye10')))
bm = 'block%d' % G['block_main']
for c in gsc:
    r7 = [gt.get(f'G|{bm}|{c}|{y}|k7', {}).get('s69eff_and_fail_k7') for y in ('4', '6', '10')]; r6 = [gt.get(f'G|{bm}|{c}|{y}|k6', {}).get('s69eff_and_fail_k6') for y in ('4', '6', '10')]
    if any(v is not None for v in r7): L.append(f"  G {c}（{out['G_scenarios'][c]}）：" + '／'.join(f'{pc(a)}（{pc(b_)}）' for a, b_ in zip(r7, r6)))
L.append('')
L.append('表三　其他區塊長度下「十次內說有效而本題不通過」6 年期 k＝7（M）')
for s in SC:
    L.append(f'  {NAME[s]}：' + '／'.join(f"b{b} {pc(tab[f'M|b{b}|{s}|ye6|k7']['eff_any_fail'])}" for b in (21, 63, 126, 252)))
(HERE / 'k7_extract_output.txt').write_text('\n'.join(L) + '\n'); print('\n'.join(L))
