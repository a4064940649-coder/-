#!/usr/bin/env python3
"""MON-59 任務 2（F3／F8）：0050 除權息事件核對的對抗測試（不用 test_v7 腳本）。直接呼叫 fwdv7lib.load_e50_events／e50_fwd_check（monthly_check_v7 與 loader_v7 A6 用的同一函式）。
真實部分：git HEAD 的 etf_0050_events.csv＋TWT49U、真實 tsd、官方含息序列 etf_0050_tr.csv，2025-01～2026-11 的事件精確核對。
合成部分：scratchpad 的 tsd 複本（真實 2026-11、12 月＋合成 12-07～2027-02-05；0050 於 2027-01-21 除息 1.2，照真實慣例 tsd change＝0）。
python3 -I -B -W ignore mon59_events.py → events_results.csv（stdout 另存 events_stdout.txt）。"""
import csv, gzip, importlib.util, io, shutil, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
FWD = RS / 'agents/mix05/forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon59_ev')
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
RES = []
T0 = time.time()


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=defect if isinstance(defect, str) else ('Y' if defect else ''),
                    detail=str(detail).replace('\n', ' ')[:1500]))
    print(f"[{'★' + (defect if isinstance(defect, str) else '缺陷') if defect else '通過'}] {i} {what} → {got}；{str(detail)[:400]} ({time.time() - T0:.0f}s)", flush=True)


def run(e50, ref_last, src, evs):
    if src is not None and getattr(src, 'root', None) is not None and str(src.root).startswith(str(SCR)):
        src = F.TsdSource(root=src.root)          # 每次新建（TsdSource 會快取 rows）
    try:
        return 'rc0', F.e50_fwd_check(e50, ref_last, src, evs)
    except F.NotReady as e:
        return 'rc2', str(e)
    except F.DataError as e:
        return 'rc4', str(e)
    except F.Refused as e:
        return 'rc5', str(e)


# ================================================================ R 真實事件（2025-01～2026-11）
an = F.GitAnchor(FWD)
tr = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', dtype={'adj': str})
tr['date'] = pd.to_datetime(tr['date'])
e50r = pd.DataFrame({'adj': tr['adj'].astype(float).to_numpy()}, index=pd.DatetimeIndex(tr['date']))
e50r = e50r[(e50r.index >= '2024-12-02') & (e50r.index <= '2026-11-20')]
src_r = F.live_tsd()
for ref_last in (pd.Timestamp('2024-12-31'),):
    evs, emsg = F.load_e50_events(an, None, None, ref_last + pd.Timedelta(days=1), e50r.index[-1])
    st, msg = run(e50r, ref_last, src_r, evs)
    rec('R1', '真實：官方含息序列 2025-01-02～2026-11-20 對真實 tsd＋git HEAD 事件（4 次除息＋2025-06-18 分割）', 'rc0', st, st != 'rc0', f'{emsg}；{msg[:600]}')
    ev_dates = sorted(str(d.date()) for d in evs)
    rec('R2', '真實事件來源：每次除息 TWT49U 都有（F8：TWT49U 為必要來源）', '5 事件、息皆 in_twt', ev_dates,
        not all(evs[d]['in_twt'] for d in evs if evs[d]['kind'] == '息'), {str(d.date()): (evs[d]['kind'], evs[d]['src']) for d in evs})

# ================================================================ 合成：tsd 複本延伸到 2027-02-05
if SCR.exists():
    shutil.rmtree(SCR)
(SCR / 'tsd' / '2026').mkdir(parents=True); (SCR / 'tsd' / '2027').mkdir(parents=True)
real11 = pd.read_parquet(RS / 'raw/tsd_extra/daily/2026/2026-11.parquet')
real12 = pd.read_parquet(RS / 'raw/tsd_extra/daily/2026/2026-12.parquet')
real11.to_parquet(SCR / 'tsd/2026/2026-11.parquet', index=False)
last = real12[real12['date'].astype(str) == '2026-12-04'].copy()
cal = [d for d in pd.bdate_range('2026-12-07', '2027-02-05') if str(d.date()) not in ('2027-01-01',)]
EX = pd.Timestamp('2027-01-21'); DIV = 1.2
c0 = float(last.loc[last['code'] == '0050', 'close'].iloc[0])
def gen_path(flat=None):
    rng = np.random.default_rng(59)
    out, p = {}, c0
    for d in cal:
        newp = round(p * (1 + rng.normal(0, 0.008)), 2)
        if d == EX:
            newp = round(p - DIV + 0.35, 2)          # 除息後收盤（≠前收）
        if flat is not None and d == flat:
            newp = p                                  # 收盤恰等於前收
        out[d] = (p, newp); p = newp
    return out


path = gen_path()


def build_tsd(path, flat_day=None, ex_change_vs_ref=False):
    parts12, parts01 = [real12], []
    for d in cal:
        x = last.copy(); x['date'] = d.date()
        cp, cx = path[d]
        ch = 0.0 if d == EX or (flat_day is not None and d == flat_day) else round(cx - cp, 2)
        if ex_change_vs_ref and d == EX:
            ch = round(cx - (cp - DIV), 2)
        m = x['code'] == '0050'
        x.loc[m, ['open', 'high', 'low', 'close']] = cx; x.loc[m, 'change'] = ch
        (parts12 if d.year == 2026 else parts01).append(x)
    pd.concat(parts12, ignore_index=True).to_parquet(SCR / 'tsd/2026/2026-12.parquet', index=False)
    pd.concat(parts01, ignore_index=True).to_parquet(SCR / 'tsd/2027/2027-01.parquet', index=False) if parts01 else None
    feb = [q for q in parts01 if pd.Timestamp(q['date'].iloc[0]).month == 2]
    if feb:
        jan = [q for q in parts01 if pd.Timestamp(q['date'].iloc[0]).month == 1]
        pd.concat(jan, ignore_index=True).to_parquet(SCR / 'tsd/2027/2027-01.parquet', index=False)
        pd.concat(feb, ignore_index=True).to_parquet(SCR / 'tsd/2027/2027-02.parquet', index=False)


def e50_from_tsd(div_used, flat_day=None):
    ref = pd.read_csv(FWD.parents[1] / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', dtype={'adj': str})
    ref['date'] = pd.to_datetime(ref['date'])
    s = pd.Series(ref['adj'].astype(float).to_numpy(), index=pd.DatetimeIndex(ref['date']))
    t = pd.concat([pd.read_parquet(f) for f in sorted((SCR / 'tsd').glob('*/*.parquet'))], ignore_index=True)
    t = t[(t['code'] == '0050') & (t['market'] == 'twse')].copy(); t['date'] = pd.to_datetime(t['date'].astype(str))
    t = t.drop_duplicates('date').set_index('date').sort_index()
    t = t[t.index >= s.index[-1]]
    vals = dict(s)
    prev = s.index[-1]
    for d in t.index[1:]:
        cp, cx = float(t.loc[prev, 'close']), float(t.loc[d, 'close'])
        if d in div_used:
            vals[d] = vals[prev] * cx / (cp - div_used[d])
        else:
            vals[d] = vals[prev] * cx / cp
        prev = d
    return pd.DataFrame({'adj': pd.Series(vals)}).sort_index(), s.index[-1]


def twt(rows, months=('2026-11', '2026-12', '2027-01', '2027-02')):
    d = SCR / 'twt'
    if d.exists():
        shutil.rmtree(d)
    for m in months:
        f = d / m[:4] / f'{m}.csv.gz'; f.parent.mkdir(parents=True, exist_ok=True)
        lines = ['date,code,prev_close,ref_price,value,type', f'{m}-05,1101,24.05,23.25,0.8,息']
        lines += [f'{r[0]},0050,{r[1]},{r[2]},{r[3]},息' for r in rows if r[0][:7] == m]
        f.write_bytes(gzip.compress(('\n'.join(lines) + '\n').encode()))
    return d


def events_file(extra=()):
    b = an.head_path(F.E50_EVENTS).decode()
    for r in extra:
        b += f'{r[0]},{r[4]},{r[1]},{r[2]},{r[3] if r[3] is not None else ""},1.0,{r[5]},1\n'
    p = SCR / 'events.csv'; p.write_text(b, encoding='utf-8')
    return p


def evload(evp, twd, e50, ref_last):
    return F.load_e50_events(an, evp, twd, ref_last + pd.Timedelta(days=1), e50.index[-1])


src = F.TsdSource(root=SCR / 'tsd')
cp_ex = path[EX][0]
# S1 誠實除息（事件檔為 HEAD 版、未含 2027-01-21；TWT49U 2027-01 有）
build_tsd(path)
e50, rl = e50_from_tsd({EX: DIV})
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - DIV, 2), DIV)])
evs, m = evload(None, twd, e50, rl)
st, msg = run(e50, rl, src, evs)
rec('S1', f'誠實：2027-01-21 除息 {DIV}（tsd change＝0、收盤≠前收），事件檔未更新、TWT49U 有', 'rc0', st, st != 'rc0', f'{m}；{msg[:300]}')
# S2 真實除息日改息值（只改 TWT49U：息 1.2→3.0、參考價＝前收−3.0），含息檔照偽造值計算
FAKE = 3.0
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - FAKE, 2), FAKE)])
e50f, _ = e50_from_tsd({EX: FAKE})
evs, m = evload(None, twd, e50f, rl)
st, msg = run(e50f, rl, src, evs)
eff = float(e50f['adj'].iloc[-1] / e50['adj'].iloc[-1] - 1)
rec('S2', f'真實除息日只改 TWT49U 的息值（{DIV}→{FAKE}，參考價同步）；事件檔照規格未更新（四-6\'）', 'rc4（期望：息值須有第二來源）', st, 'Y' if st == 'rc0' else '',
    f'含息終值偏高 {eff:+.2%}；tsd 除息日 change＝0，v7 對息值唯一的 tsd 佐證（close_x−change＝參考價）只在 change≠0 時才做；R15\'\' 稱「tsd 當日也須顯示…對參考價」與真實慣例不符')
# S3 一般交易日單一來源偽造（MON-57 F3 修正確認）
d3 = pd.Timestamp('2027-01-12')
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - DIV, 2), DIV), (str(d3.date()), path[d3][0], round(path[d3][0] - 2.0, 2), 2.0)])
e50x, _ = e50_from_tsd({EX: DIV, d3: 2.0})
evs, m = evload(None, twd, e50x, rl)
st, msg = run(e50x, rl, src, evs)
rec('S3', '一般交易日只在 TWT49U 偽造息 2.0', 'rc4', st, st != 'rc4', msg[:200])
evp = events_file([(str(d3.date()), path[d3][0], round(path[d3][0] - 2.0, 2), 2.0, '息', '兩者相同')])
evs, m = evload(evp, twd, e50x, rl)
st, msg = run(e50x, rl, src, evs)
rec('S3b', '一般交易日兩來源（事件檔＋TWT49U）同時偽造', 'rc4（tsd 顯示一般交易日）', st, st != 'rc4', msg[:200])
# S4 除息日收盤恰等於前收（tsd 無法判斷）：只 TWT49U → rc2；資料組依四-6' 以 build_raw_archives.py 重產事件檔（來源＝TWT49U∪tsd exright）→ 偽造值被「複製」成第二來源
flat = pd.Timestamp('2027-01-27')
fpath = gen_path(flat)
build_tsd(fpath, flat_day=flat)
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - DIV, 2), DIV), (str(flat.date()), fpath[flat][0], round(fpath[flat][0] - 2.5, 2), 2.5)])
e50y, _ = e50_from_tsd({EX: DIV, flat: 2.5})
evs, m = evload(None, twd, e50y, rl)
st1, msg1 = run(e50y, rl, src, evs)
evp = events_file([(str(flat.date()), fpath[flat][0], round(fpath[flat][0] - 2.5, 2), 2.5, '息', 'TWT49U封存')])
evs, m = evload(evp, twd, e50y, rl)
st2, msg2 = run(e50y, rl, src, evs)
rec('S4', '收盤恰等於前收的一般交易日，只在 TWT49U 偽造息 2.5 → rc2「須兩來源」；資料組照 P5 重產事件檔（build_raw_archives.py 以 TWT49U∪tsd exright 產生）後',
    'rc2 → rc4（期望）', f'{st1} → {st2}', 'Y' if st2 == 'rc0' else '',
    'etf_0050_events.csv 由 TWT49U 衍生（build_raw_archives.py 第 18、210～223 行），不是獨立第二來源；四-6\'／P5 要求在此情形更新事件檔，等於把偽造值複製一次')
build_tsd(path)
# S5 偽造分割（一般交易日，只事件檔）
d5 = pd.Timestamp('2027-01-14')
evp = events_file([(str(d5.date()), path[d5][0], round(path[d5][0] / 4, 2), None, '分割', 'tsd事件檔')])
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - DIV, 2), DIV)])
evs, m = evload(evp, twd, e50, rl)
st, msg = run(e50, rl, src, evs)
rec('S5', '一般交易日只在事件檔偽造 1→4 分割', 'rc4', st, st != 'rc4', msg[:200])
# S6 TWT49U 2027-01 月檔未 commit
twd = twt([], months=('2026-11', '2026-12'))
evs, m = evload(None, twd, e50, rl)
st, msg = run(e50, rl, src, evs)
rec('S6', 'TWT49U 2027-01 月檔尚未 commit（除息日 tsd 已顯示除權息）', 'rc2', st, st != 'rc2', msg[:200])
# S7 TWSE 若改以參考價計 change（change＝收盤−參考價≠0）：不誤擋
build_tsd(path, ex_change_vs_ref=True)
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - DIV, 2), DIV)])
evs, m = evload(None, twd, e50, rl)
st, msg = run(e50, rl, src, evs)
rec('S7', 'tsd 除息日 change＝收盤−參考價（另一種慣例）', 'rc0', st, st != 'rc0', msg[:200])
# S8 同上慣例下改息值（tsd 參考價可佐證 → 應擋）
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - FAKE, 2), FAKE)])
evs, m = evload(None, twd, e50f, rl)
st, msg = run(e50f, rl, src, evs)
rec('S8', '同 S7 慣例下只改 TWT49U 息值', 'rc4', st, st != 'rc4', msg[:200])
# S9 息值小幅偽造（±1 檔位內的參考價）在真實慣例下
build_tsd(path)
twd = twt([(str(EX.date()), cp_ex, round(cp_ex - DIV - 0.05, 2), DIV + 0.05)])
e50g, _ = e50_from_tsd({EX: DIV + 0.05})
evs, m = evload(None, twd, e50g, rl)
st, msg = run(e50g, rl, src, evs)
rec('S9', '真實慣例下息值 +0.05（參考價同步）', 'rc4（期望）', st, 'S2同源' if st == 'rc0' else '', msg[:200])

with open(OUT / 'events_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'scenario', 'expect', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
shutil.rmtree(SCR)
print(f'完成 {len(RES)} 項；{time.time() - T0:.0f}s')
