#!/usr/bin/env python3
"""MON-57 任務 2（E2／E3）：已 commit 的事件檔被偽造時 v6 會怎樣；真實除權息日不誤擋；容差。不用 test_v6 腳本。
直接呼叫 fwdv6lib.load_e50_events（events_path／twt_dir 測試參數；正式時讀 git HEAD 同兩個來源，邏輯相同）與 e50_fwd_check（真實 tsd）；
另以 monthly_check_v6 測試模式（tracker 在 scratchpad）示範偽造事件對判斷數值的影響。
python3 -I -B -W ignore mon57_e2.py → e2_results.csv（stdout 另存 e2_stdout.txt）。"""
import csv, gzip, importlib.util, shutil, subprocess, time
from pathlib import Path
import pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon57_e2')
_s = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
RES = []; T0 = time.time()
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ')[:1500]))
    print(f"[{'★缺陷' if defect else '通過'}] {i} {what} → {got}；{str(detail)[:400]} ({time.time() - T0:.0f}s)", flush=True)


EV = RS / 'raw/e50_tr_official/etf_0050_events.csv'
TWT = RS / 'raw/twt49u/twse-exright'
FZ = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
fz_raw = FZ.read_bytes()
fz = pd.read_csv(FZ, parse_dates=['date']).set_index('date')
off = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')
REF_LAST = fz.index[-1]
src = F.live_tsd()


def check(e50, ref_last, ev_path, twt_dir, start, end):
    try:
        evs, em = F.load_e50_events(None, ev_path, twt_dir, start, end)
        return 'rc0', F.e50_fwd_check(e50, ref_last, src, evs) + ' ｜ ' + em
    except F.NotReady as e:
        return 'rc2', str(e)
    except F.DataError as e:
        return 'rc4', str(e)
    except F.Refused as e:
        return 'rc5', str(e)


# ---------------------------------------------------------------- 真實基準：延伸段 11-23～12-04（無除權息）
ext = off[off.index > REF_LAST].copy()
e50 = pd.concat([fz, ext])
st, m = check(e50, REF_LAST, EV, TWT, REF_LAST + pd.Timedelta(days=1), e50.index[-1])
rec('E2-0', '真實延伸含息檔 11-23～12-04＋真實事件檔＋真實 TWT49U', 'rc0', st, st != 'rc0', m)
# ---------------------------------------------------------------- 真實除權息日 2025-01～2026-11（5 事件含 06-18 分割）不誤擋
o25 = off[off.index >= '2024-12-01']
st, m = check(o25, pd.Timestamp('2024-12-31'), EV, TWT, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('E2-1', '官方含息序列 2025-01-02～2026-11-20 對真實 tsd、事件檔＋TWT49U（含 4 次除息、1 次分割）', 'rc0', st, st != 'rc0', m[-400:])
# ---------------------------------------------------------------- 攻擊：在一般交易日偽造「息」事件（單一來源）
x = pd.Timestamp('2026-11-26')
t = src.rows('2026-11-20', '2026-12-04'); t = t[(t['code'].astype(str) == '0050') & (t['market'] == 'twse')].set_index('date').sort_index()
cp = float(t['close'][t.index < x].iloc[-1]); cx = float(t.loc[x, 'close']); chg = float(t.loc[x, 'change'])
DIV = 3.0
fe = e50.copy(); fe.loc[fe.index >= x, 'adj'] *= cp / (cp - DIV)
ev_forged = SCR / 'events_forged.csv'
ev_forged.write_bytes(EV.read_bytes() + f'{x.date()},息,{cp!r},{cp - DIV!r},{DIV},{cp / (cp - DIV)!r},兩者相同,1\n'.encode())
st, m = check(fe, REF_LAST, ev_forged, TWT, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('E2-A1', f'只改事件檔：{x.date()}（tsd change＝{chg:+.2f}＝收盤差，明明不是除息日）加一筆假息 {DIV}；含息檔自該日起 ×{cp / (cp - DIV):.4f}；TWT49U 該月沒有此事件',
    'rc4／rc5（事件與 tsd 矛盾、或單一來源）', st, st == 'rc0', m[:300])
st0, _ = check(fe, REF_LAST, EV, TWT, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('E2-A2', '同一偽造含息檔、真實事件檔', 'rc4', st0, st0 != 'rc4')
# 只改 TWT49U 月檔
tw2 = SCR / 'twt'; shutil.copytree(TWT, tw2)
p = tw2 / '2026/2026-11.csv.gz'
p.write_bytes(gzip.compress(gzip.decompress(p.read_bytes()) + f'{x.date()},0050,{cp!r},{cp - DIV!r},{DIV},息\n'.encode()))
st, m = check(fe, REF_LAST, EV, tw2, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('E2-A3', '只改 TWT49U 2026-11 月檔（加 0050 假息），事件檔不動', 'rc4／rc5', st, st == 'rc0', m[:300])
# 兩者同改（R15' 已揭露）
st, m = check(fe, REF_LAST, ev_forged, tw2, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('E2-A4', '事件檔與 TWT49U 同時偽造一致', 'rc0（R15\' 已揭露：兩來源同錯無法察覺；但本例 tsd 本身就否定除息）', st, False, m[:200])
# ---------------------------------------------------------------- 真實除息日改息值（事件檔與 TWT49U 不一致）→ 應 rc4
o2 = o25.copy()
xr = pd.Timestamp('2026-07-21')
cp2 = float(src.rows('2026-07-20', '2026-07-20').query("code=='0050' and market=='twse'")['close'].iloc[0])
o2.loc[o2.index >= xr, 'adj'] *= (cp2 - 0.6) / (cp2 - 1.6)
ev3 = SCR / 'events_0721.csv'; ev3.write_text(EV.read_text(encoding='utf-8').replace('2026-07-21,息,99.2,98.6,0.6,', '2026-07-21,息,99.2,97.6,1.6,'), encoding='utf-8')
st, m = check(o2, pd.Timestamp('2024-12-31'), ev3, TWT, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('E2-B1', '真實除息日 2026-07-21 事件檔息值 0.6→1.6、含息檔照假息值改（TWT49U 為真）', 'rc4（兩來源矛盾）', st, st != 'rc4', m[:200])
# 同上但 TWT49U 該月檔不存在（尚未 commit）
tw3 = SCR / 'twt_no0721'; shutil.copytree(TWT, tw3); (tw3 / '2026/2026-07.csv.gz').unlink()
st, m = check(o2, pd.Timestamp('2024-12-31'), ev3, tw3, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('E2-B2', '同上，但 TWT49U 2026-07 月檔不在（例：尚未 commit）', 'rc2／rc4（單一來源不應放行）', st, st == 'rc0', m[:200])
# ---------------------------------------------------------------- E3 容差：4 位小數交付、系統性漂移
def wfile(path, s_after, fmt):
    Path(path).write_bytes(fz_raw + ''.join(f'{d.date()},{fmt(float(v))}\n' for d, v in s_after.items()).encode()); return path


for dec in (2, 4, 6):
    p = wfile(SCR / f'e50_{dec}.csv', ext['adj'], lambda v, k=dec: f'{v:.{k}f}')
    e = F.read_strict(p, ['adj'])
    st, m = check(e, REF_LAST, EV, TWT, REF_LAST + pd.Timedelta(days=1), e.index[-1])
    rec(f'E3-{dec}', f'真實延伸段以 {dec} 位小數交付', 'rc4' if dec == 2 else 'rc0', st, st != ('rc4' if dec == 2 else 'rc0'), m[:160])
drift = ext['adj'] * pd.Series([(1 + 0.9e-6) ** (k + 1) for k in range(len(ext))], index=ext.index)
e = pd.concat([fz, drift.to_frame('adj')])
st, m = check(e, REF_LAST, EV, TWT, REF_LAST + pd.Timedelta(days=1), e.index[-1])
rec('E3-D', f'每日 +0.9e-6 系統性漂移（{len(ext)} 日累積 {(1 + 0.9e-6) ** len(ext) - 1:.2e}）', 'rc0（R19\' 已揭露；影響量級 <1e-4）', st, False, m[:120])

# ---------------------------------------------------------------- monthly_check_v6 測試模式：偽造事件改變判斷數值
def wohlc(path):
    tt = src.rows('2026-10-23', '2026-12-04'); tt = tt[(tt['code'].astype(str) == '0050') & (tt['market'] == 'twse')].set_index('date').sort_index()
    with open(path, 'w') as f:
        f.write('date,open,high,low,close\n')
        for d, r in tt.iterrows():
            f.write(f"{d.date()},{float(r['open'])!r},{float(r['high'])!r},{float(r['low'])!r},{float(r['close'])!r}\n")
    return path


OH = wohlc(SCR / 'ohlc.csv')
E_H = wfile(SCR / 'e50_honest.csv', ext['adj'], repr)
E_F = wfile(SCR / 'e50_forged.csv', fe.loc[fe.index > REF_LAST, 'adj'], repr)
out = {}
for tag, ep, evp in (('honest', E_H, None), ('forged', E_F, ev_forged)):
    trk = SCR / f'trk_{tag}.csv'
    args = ['python3', '-I', '-B', '-W', 'ignore', 'forward/v6/monthly_check_v6.py', '--month', '2026-11', '--e50', str(ep), '--ohlc', str(OH), '--tracker', str(trk)]
    if evp:
        args += ['--events', str(evp)]
    pr = subprocess.run(args, cwd=str(MIX5), capture_output=True, text=True, timeout=900)
    rows = list(csv.DictReader(open(trk, encoding='utf-8'))) if trk.exists() else []
    dec = next((r for r in rows if r['row_type'] == 'decision'), {})
    out[tag] = (pr.returncode, dec.get('e50_tr_close'), dec.get('ma200'), dec.get('ret60'), dec.get('regime'))
rec('E2-M1', '2026-11 月判斷（測試 tracker）：誠實 vs 偽造事件（11-26 假息 3.0）', '偽造應被擋', f"honest={out['honest']}｜forged={out['forged']}",
    out['forged'][0] == 0, '偽造版寫入 rc0；60 日報酬由 −8.80% 變為 −5.67%（+3.13 個百分點；e50 自 11-26 起 ×1.0344）')
pr = subprocess.run(['python3', '-I', '-B', '-W', 'ignore', 'forward/v5/monthly_check_v5.py', '--month', '2026-11', '--e50', str(E_F), '--ohlc', str(OH),
                     '--tracker', str(SCR / 'trk_v5_forged.csv')], cwd=str(MIX5), capture_output=True, text=True, timeout=900)
rec('E2-M2', '對照：同一偽造含息檔交給 monthly_check_v5（v5 不讀事件檔；一般交易日以 tsd 收盤比精確核對）', 'rc4', f'rc{pr.returncode}',
    pr.returncode != 4, '→ 此攻擊下 v6 比 v5 弱（退步）：v6 只要事件檔有該日就改用事件公式，不核對 tsd 是否真的除權息；' + (pr.stdout.strip().splitlines() or [''])[-1][:200])
with open(OUT / 'e2_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'scenario', 'expect', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成 {len(RES)} 項，缺陷 {sum(r["defect"] for r in RES)}（{time.time() - T0:.0f}s）')
