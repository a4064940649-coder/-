#!/usr/bin/env python3
"""FWD-06 預期改變：A04 改用 v7 F2 放行（--explain 取完整摘要、ERRATA「FWD7 放行」章節、--accept）；U02o 依 v7 是否已在 git HEAD 判定預期。
FWD-05：MON-55 的 mon55_data_e2e.py 移植到 v7（原檔不改；攻擊情境逐項沿用）。v7 的「defect」＝v7 仍未防住（或該情境 v7 預期不符）。
預期的改變（v7 修正後，逐項寫在 expect_v7 欄）：
  E06（D12）rc2 不寫 execution；H02（D6）rc4；H04（D7）rc0（無成交列不算成交 → 停牌）；P01～P03（D1／N2 延到 11-20）rc4；P06（D11）rc4；
  P04（D13）仍 rc4（設計：延伸檔須以凍結檔位元組開頭）；P05（D13）改為 rc4（以 repr 重寫整檔＝不是凍結檔逐字，依 SPEC_v7 十-2 交付規格拒；MON-55 時預期 rc0，屬刻意改變）；
  (v7-E2) H01～H04、H07 刪 0050 列的合成 tsd 以 rechg 重算 0050 change（停牌後復牌漲跌以停牌前收盤為參考）；否則 v7 會把復牌日當成未知除權息日（rc2）。
  (v7-E1) A04 改為：修正 commit 進模擬 tsd 歷史後閘門差異 1 筆；組 #2 因定案後修正登錄 rc5，ERRATA 寫入解除記號後才可登錄。
  A01／A02（D2）A5 不符；A04（D5）tsd 事後修正後仍選組 #1、修正記錄為差異列；A05（D3）、A08（D4）拒；A09（D15）rc0（A5 對快照，tsd 照常更新不影響）；
  U02 測試模式（v7 尚未 commit，正式模式依設計 rc5；另跑一次確認正式 --dry 拒絕且不寫檔）；U03（D9）假 git 被呼叫 0 次；U04（D14）他組新增研究程式不擋，遮蔽模組名稱的檔仍擋。
夾具調整（v7 的資料規則需要；情境不變）：
  含息檔＝凍結 e50_spliced.csv 原位元組（≤11-20）＋其後列（repr）；11-20 之後的值＝凍結檔 11-20 值 × 合成 tsd 0050 收盤比（mon54_e2e/e50_A 的 11-20 之後列與凍結檔接不上，不能直接用）。
  合成 tsd：0050 的 change＝close−前一日 close（MON-55 夾具為 NaN）；各股 market 依面板 MK（1＝twse、2＝tpex；MON-55 夾具一律 twse，D2 比 MK 後必須一致）。
  登錄／驗收以 --tsd-daily 指向合成 tsd（快照來源；只限測試）；選組 real_gate 的 tsd_root＝現行合成 tsd（事後修正比對）。
python3 -I -B -W ignore mon55_data_e2e_v7.py → test_v7/mon55_v7/data_e2e_results_v7.csv、data_e2e_picks_v7.csv（stdout 另存 data_e2e_stdout_v7.txt）。"""
import os, sys, csv, glob, json, time, shutil, hashlib, subprocess
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = FWD / 'test_v7' / 'mon55_v7'
OUT.mkdir(parents=True, exist_ok=True)
SP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
SCR = SP / 'fwd06_mon55' / 'data'
SRC = SP / 'mon54_e2e'
E50_FROZEN = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
PY = ['python3', '-I', '-B', '-W', 'ignore']
ONLY = set(sys.argv[1:])          # 可只跑部分群組（H P A G E U）
if SCR.exists() and not ONLY:
    shutil.rmtree(SCR)
SCR.mkdir(parents=True, exist_ok=True)
sys.pycache_prefix = '/nonexistent/fwd06_mon55_no_pyc'
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
LD = F.load_module('loader_v7'); PS = F.load_module('picks_snapshot_v7'); AC = F.load_module('acceptance_check_v7')
MX = LD.MX; L = LD.L

RES, PICKS = [], []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
snap = lambda: {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
FWD0 = snap()
T0 = time.time()


def rec(i, grp, what, expect, got, defect, detail):
    RES.append(dict(id=i, group=grp, attack=what, expect_v7=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ｜ ')[:1200]))
    print(f"[{'★缺陷' if defect else '防住／通過'}] {i} {what} → {got}；{str(detail)[:300]}  ({time.time() - T0:.0f}s)", flush=True)


def run(args, cwd=MIX5, env=None, bg=False):
    a = [str(x) for x in args]
    if bg:
        return subprocess.Popen(a, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, timeout=3600, env=env)
    return p.returncode, (p.stdout + p.stderr).strip()


def tail(o, n=2):
    return ' ｜ '.join([x for x in o.splitlines() if x.strip()][-n:])


# ================================================================ 輸入
CA = SCR / 'cache_A'
if not CA.exists():
    shutil.copytree(SRC / 'cache_A', CA)
eo = pd.read_csv(CA / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
FZ_RAW = E50_FROZEN.read_bytes()
FZ = pd.read_csv(E50_FROZEN, parse_dates=['date']).set_index('date')['adj']
FZ_TXT = {l.split(',')[0]: l for l in FZ_RAW.decode().splitlines()[1:]}
_fl = FZ.index[-1]
_post = eo.index[eo.index > _fl]
e = pd.concat([FZ, pd.Series([float(FZ.iloc[-1]) * float(eo.loc[d, 'close']) / float(eo.loc[_fl, 'close']) for d in _post], index=_post)])   # v7 夾具
cal_real = F.load_calendar_primary()['dates']
syn = list(pd.bdate_range('2026-12-07', '2026-12-31')) + list(pd.bdate_range('2027-01-04', '2027-01-15'))
CAL = sorted(set(cal_real[cal_real <= '2026-12-04']) | set(syn))


def wcal(name, upto):
    p = SCR / name; p.write_text(''.join(f'{d.date()}\n' for d in CAL if d <= pd.Timestamp(upto))); return p


def we50(name, ser):
    """v7 夾具：值與凍結檔相同的列用凍結檔原文字（位元組前綴，D13）；其他列 repr。"""
    p = SCR / name
    out = ['date,adj']
    for d, v in ser.items():
        k = d.strftime('%Y-%m-%d')
        out.append(FZ_TXT[k] if (k in FZ_TXT and float(FZ.loc[d]) == float(v)) else f'{k},{float(v)!r}')
    p.write_text('\n'.join(out) + '\n')
    return p


def wohlc(name, df):
    p = SCR / name; df.rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(p, index=False); return p


with np.load(CA / 'panel_cs.npz', allow_pickle=False) as z:
    P0 = {k: z[k].copy() for k in z.files}
PIDX = pd.DatetimeIndex(P0['IDX']); PCOLS = np.asarray(P0['COLS']).astype(str)
newd = [d for d in PIDX if d > pd.Timestamp('2026-10-30')]
TSD = SCR / 'tsd'
if not TSD.exists():
    (TSD / '2026').mkdir(parents=True); (TSD / '2027').mkdir()
    shutil.copy2(RS / 'raw/tsd_extra/daily/2026/2026-10.parquet', TSD / '2026' / '2026-10.parquet')
    parts = {}
    for d in newd + list(pd.bdate_range('2027-01-11', '2027-01-15')):
        ti = PIDX.get_loc(d) if d in PIDX else len(PIDX) - 1          # 01-11～15：沿用 01-08 的列（只為 tsd 涵蓋到 01-15）
        ok = np.isfinite(P0['C'][ti])
        df = pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'), code=PCOLS[ok], market=np.where(P0['MK'][ti, ok] == 2, 'tpex', 'twse'), open=P0['O'][ti, ok], high=P0['H'][ti, ok], low=P0['L'][ti, ok],
                               close=P0['C'][ti, ok], volume=P0['VOL'][ti, ok], amount=P0['AMT'][ti, ok], change=P0['CHG'][ti, ok]))
        od = d if d in eo.index else eo.index[-1]
        df = pd.concat([df, pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'), code='0050', market='twse', open=float(eo.loc[od, 'open']), high=float(eo.loc[od, 'high']),
                                               low=float(eo.loc[od, 'low']), close=float(eo.loc[od, 'close']), volume=1e7, amount=1e9,
                                               change=float(eo.loc[od, 'close']) - float(eo['close'][eo.index < od].iloc[-1]) if d in eo.index else 0.0)])], ignore_index=True)
        parts.setdefault((d.year, d.month), []).append(df)
    for (yy, mm), ps in parts.items():
        pd.concat(ps, ignore_index=True).to_parquet(TSD / f'{yy}' / f'{yy}-{mm:02d}.parquet', index=False)


def tsd_copy(name, edit=None, rechg=False):
    """複製合成 tsd，edit(df, (yy, mm)) → df。rechg＝True（FWD-05）：之後依「有成交列」重算 0050 的 change＝close−前一成交日 close
    （證交所停牌後復牌的漲跌以停牌前收盤為參考；v7 的 E2 依 tsd change 判斷除權息，夾具須與實際一致）。"""
    d = SCR / name
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(TSD, d)
    if edit:
        for f in sorted(d.rglob('*.parquet')):
            yy, mm = map(int, f.stem.split('-'))
            x = pd.read_parquet(f)
            y = edit(x, (yy, mm))
            if y is not None:
                y.to_parquet(f, index=False)
    if rechg:
        fs = sorted(d.rglob('*.parquet'))
        xs = {f: pd.read_parquet(f) for f in fs}
        prev = None
        for f in fs:
            x = xs[f]
            m = (x['code'].astype(str) == '0050') & np.isfinite(x['close'].astype(float)) & (x['volume'].astype(float) > 0)
            for i in x.index[m].tolist():
                c = float(x.at[i, 'close'])
                if prev is not None:
                    x.at[i, 'change'] = c - prev
                prev = c
            x.to_parquet(f, index=False)
    return d


NOW1231 = '2026-12-31T10:00:00Z'; NOW0104 = '2027-01-04T10:00:00Z'
C1230, C1231, C0104, C0108 = wcal('cal_1230.txt', '2026-12-30'), wcal('cal_1231.txt', '2026-12-31'), wcal('cal_0104.txt', '2027-01-04'), wcal('cal_0108.txt', '2027-01-08')
E1231 = we50('e50_1231.csv', e[e.index <= '2026-12-31']); E0104 = we50('e50_0104.csv', e[e.index <= '2027-01-04']); EA = we50('e50_A.csv', e)
O0104 = wohlc('ohlc_0104.csv', eo[eo.index <= '2027-01-04'])
N = [0]


def mc(e50p, cal=C1231, cross=None, now=NOW1231, tsd=TSD, tracker=None, month='2026-12', extra=()):
    N[0] += 1
    tr = tracker or (SCR / f'trk_{N[0]:03d}.csv')
    rc, o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', month, '--e50', e50p, '--tracker', tr, '--calendar', cal, '--cross-calendar', cross or cal,
                      '--now-utc', now, '--tsd-daily', tsd, *extra])
    rws = F.read_rows(tr) if Path(tr).exists() else []
    return rc, o, rws, tr


def dec(rws, typ='decision'):
    r = [x for x in rws if x['row_type'] == typ]
    return r[0] if r else {}


def first_line(o, key):
    return next((x for x in o.splitlines() if key in x), (o.splitlines() or [''])[-1])[:300]


def drop_0050(days):
    days = {pd.Timestamp(x).strftime('%Y-%m-%d') for x in days}
    return lambda x, ym: x[~((x['code'].astype(str) == '0050') & x['date'].astype(str).str[:10].isin(days))].reset_index(drop=True)


# ================================================================ E：12-31 晚與 01-04 晚的真實時序（測試 tracker）
if not ONLY or 'E' in ONLY or 'H' in ONLY or 'P' in ONLY:
    TSD_1230 = tsd_copy('tsd_upto1230', lambda x, ym: x[x['date'].astype(str).str[:10] <= '2026-12-30'].reset_index(drop=True))
    rc, o, rws, _ = mc(E1231, cal=C1230, cross=C1230, tsd=TSD_1230, now='2026-12-31T08:00:00Z')
    rec('E01', '12-31 時序', '12-31 16:00：資料組已交付含息檔（含 12-31），tsd 與 trading_days.txt 還沒更新到 12-31', 'rc2（等資料，不寫）', f'rc{rc}；{len(rws)} 列',
        not (rc == 2 and not rws), first_line(o, '資料不足'))
    rc, o, rws, _ = mc(E1231, cal=C1231, cross=C1230, now='2026-12-31T11:00:00Z')
    rec('E02', '12-31 時序', '12-31 19:00：tsd 已更新到 12-31，trading_days.txt（交叉）尚未更新', 'rc2', f'rc{rc}；{len(rws)} 列', not (rc == 2 and not rws),
        first_line(o, '資料不足'))
    rc, o, rws, _ = mc(we50('e50_1230.csv', e[e.index <= '2026-12-30']), cal=C1231, now='2026-12-31T12:00:00Z')
    rec('E03', '12-31 時序', '12-31 20:00：tsd、trading_days 都到 12-31，但含息檔只到 12-30（資料組延誤）', 'rc2（不得當停牌）', f'rc{rc}；{len(rws)} 列',
        not (rc == 2 and not rws), first_line(o, '資料不足'))
    TRK = SCR / 'trk_main.csv'
    rc0, o0, rws, _ = mc(E1231, now='2026-12-31T13:00:00Z', tracker=TRK, extra=('--dry',))
    rc, o, rws, _ = mc(E1231, now='2026-12-31T13:05:00Z', tracker=TRK)
    d0 = dec(rws); REG0 = d0.get('regime')
    rec('E04', '12-31 時序', '12-31 21:00：三者都到 12-31 → 先 --dry 再正式（SPEC 十-5）', 'rc0／rc0；decision 12-31（last_calendar_day、counted True）',
        f"dry rc{rc0}；正式 rc{rc}；{d0.get('decision_date')} {REG0} {d0.get('confirm')} counted {d0.get('counted')}",
        not (rc0 == 0 and rc == 0 and d0.get('decision_date') == '2026-12-31' and d0.get('counted') == 'True'), first_line(o, 'N2'))
    rc, o, rws, _ = mc(E0104, cal=C0104, now=NOW0104, tracker=TRK, extra=('--ohlc', O0104))
    ex = dec(rws, 'execution')
    rec('E05', '01-04 時序', '01-04 晚：含息檔、OHLC、tsd、trading_days 都到 01-04，同 tracker 重跑', 'rc0；decision 一致不重寫；execution 01-04',
        f"rc{rc}；列 {[x['row_type'] for x in rws]}；exec {ex.get('exec_date')} 市場 {ex.get('exec_date_market')}",
        not (rc == 0 and ex.get('exec_date') == '2027-01-04' and [x['row_type'] for x in rws] == ['decision', 'execution']), tail(o, 2))
    TRK2 = SCR / 'trk_e06.csv'; shutil.copy2(SCR / 'trk_main.csv', TRK2)
    TRK2.write_text(''.join(TRK2.read_text().splitlines(True)[:2]))        # 只留 decision
    rc, o, rws, _ = mc(E0104, cal=C1231, cross=C1231, now=NOW0104, tracker=TRK2, extra=('--ohlc', O0104), tsd=tsd_copy('tsd_upto1231', lambda x, ym: x[x['date'].astype(str).str[:10] <= '2026-12-31'].reset_index(drop=True)))
    ex = dec(rws, 'execution')
    rec('E06', '01-04 時序', '01-04 晚：含息檔與 OHLC 已有 01-04，但 tsd／trading_days 還沒更新到 01-04（日曆不知道 01-04 是否開市）',
        'v7：rc2、不寫 execution（D12）', f"rc{rc}；列 {[x['row_type'] for x in rws]}；exec {ex.get('exec_date')} 市場日 '{ex.get('exec_date_market')}' note {ex.get('note', '')[:60]}",
        not (rc == 2 and not ex), first_line(o, 'D12') + '｜v7（D12）：執行日未經日曆／tsd 確認 → rc2、不寫 execution')

# ================================================================ H：HALT_CAP／tsd 涵蓋（N1／N3 新程式路徑）
if not ONLY or 'H' in ONLY:
    def gap(days):
        days = [pd.Timestamp(x) for x in days]
        return e[(e.index <= '2026-12-31') & ~e.index.isin(days)]
    D5 = ['2026-12-24', '2026-12-25', '2026-12-28', '2026-12-29', '2026-12-30']
    rc, o, rws, _ = mc(we50('e50_h02.csv', gap(D5)), tsd=tsd_copy('tsd_h02', drop_0050(D5), rechg=True))
    d = dec(rws)
    rec('H01', 'HALT（N1／R8）', '含息檔與 tsd 同時刪掉 0050 在 12-24～12-30 的 5 日（OHLC 不提供；模擬第二來源同錯）', '理想：拒（但依設計 ≤5 日視為停牌）',
        f"rc{rc} {d.get('regime')} close {d.get('e50_tr_close')}（基準 {REG0}）", False,
        f"{first_line(o, 'N1/N3')}｜殘餘（R8／R9）：5 日以內的同步缺漏無法與停牌區分；本例 decision 照寫")
    D10 = ['2026-12-16', '2026-12-17', '2026-12-18', '2026-12-21', '2026-12-22', '2026-12-24', '2026-12-25', '2026-12-28', '2026-12-29', '2026-12-30']
    rc, o, rws, _ = mc(we50('e50_h03.csv', gap(D10)), tsd=tsd_copy('tsd_h03', drop_0050(D10), rechg=True))
    d = dec(rws)
    rec('H02', 'HALT_CAP（N1）', '兩段各 5 日的「停牌」只隔 12-23 一天（11 個交易日缺 10 日；含息檔與 tsd 同步刪）', 'rc4（D6：視窗內停牌總日數 ≤5）',
        f"rc{rc} {d.get('regime')}", rc != 4, first_line(o, '輸入資料錯誤'))
    D6 = ['2026-12-23'] + D5
    rc, o, rws, _ = mc(we50('e50_h04.csv', gap(D6)), tsd=tsd_copy('tsd_h04', drop_0050(D6), rechg=True))
    rec('H03', 'HALT_CAP（N1）', '連續 6 日（12-23～12-30）同步刪除', 'rc4（> HALT_CAP）', f'rc{rc}', rc != 4, first_line(o, '輸入資料錯誤'))

    def nan_row(x, ym):
        if ym != (2026, 12):
            return None
        m = (x['code'].astype(str) == '0050') & (x['date'].astype(str).str[:10] == '2026-12-30')
        x.loc[m, ['open', 'high', 'low', 'close', 'change']] = np.nan; x.loc[m, ['volume', 'amount']] = 0
        return x
    rc, o, rws, _ = mc(we50('e50_h05.csv', gap(['2026-12-30'])), tsd=tsd_copy('tsd_h05', nan_row, rechg=True))
    rec('H04', '可用性（N1）', '真停牌但 tsd 以「無成交列」（close＝NaN、volume 0；tsd 10 月有 234 筆 twse 這種列）列出 0050 的 12-30；含息檔無 12-30',
        'v7（D7）：無成交列不算成交 → 視為停牌 rc0', f'rc{rc}', rc != 0, first_line(o, 'N1/N3'))
    TSD_NO12 = tsd_copy('tsd_no12', lambda x, ym: x.iloc[0:0] if ym == (2026, 12) else None)
    rc, o, rws, _ = mc(we50('e50_h06.csv', gap(['2026-12-30'])), tsd=TSD_NO12)
    rec('H05', 'tsd 涵蓋（N1）', '含息檔缺 12-30，tsd 12 月檔是空的（tsd 未更新）', 'rc2（等 tsd，不得當停牌）', f'rc{rc}', rc != 2, first_line(o, '資料不足'))

    def thin(x, ym):
        if ym != (2026, 12):
            return None
        m = x['date'].astype(str).str[:10] == '2026-12-30'
        keep = x[m & (x['code'].astype(str) != '0050')].index[:250]
        return x[~m | x.index.isin(keep)].reset_index(drop=True)
    rc, o, rws, _ = mc(we50('e50_h07.csv', gap(['2026-12-30'])), tsd=tsd_copy('tsd_h07', thin))
    rec('H06', 'tsd 涵蓋（N1）', '含息檔缺 12-30；tsd 的 12-30 只寫了一半（< 300 檔 twse、沒有 0050；資料組更新中途）', 'rc2', f'rc{rc}', rc != 2, first_line(o, '資料不足'))
    e_nod = e[(e.index <= '2027-01-04') & (e.index != pd.Timestamp('2026-12-31'))]
    rc, o, rws, _ = mc(we50('e50_h08.csv', e_nod), cal=C0104, now=NOW0104, tsd=tsd_copy('tsd_h08', drop_0050(['2026-12-31']), rechg=True))
    d = dec(rws)
    rec('H07', 'HALT（N1／R8）', '01-04 晚才首跑：含息檔缺 12-31（有 01-04），tsd 也沒有 0050 的 12-31 列、未給 --ohlc', '依設計＝停牌 halted_ffill（R8：第二來源同錯時無法分辨）',
        f"rc{rc} {d.get('decision_date')} {d.get('regime')}；note 有 halted_ffill {'halted_ffill' in d.get('note', '')}", False, first_line(o, 'N1/N3'))
    TRH = SCR / 'trk_h08b.csv'
    if Path(_ := SCR / f'trk_{N[0]:03d}.csv').exists():
        shutil.copy2(_, TRH)
        rc, o, rws, _ = mc(we50('e50_h08.csv', e_nod), cal=C0104, now=NOW0104, tsd=SCR / 'tsd_h08', tracker=TRH, extra=('--ohlc', O0104))
        rec('H08', 'HALT（N1）', '同上，之後加 --ohlc（OHLC 檔有 12-31 列）重跑', 'rc4（OHLC 證明 12-31 有成交；但已寫的 halted_ffill decision 列不會被標記）',
            f"rc{rc}；tracker 列 {[x['row_type'] for x in rws]}", rc != 4, first_line(o, '輸入資料錯誤') + '｜觀察：rc4 只拒寫，不在 tracker 留下「先前判為停牌的列其實是缺漏」的痕跡（只有 log）')

# ================================================================ P：0050 含息檔前推段（10-23 之後）完全沒有核對
if not ONLY or 'P' in ONLY:
    base = e[e.index <= '2026-12-31']
    res = {}
    for mult in (0.92, 1.08):
        y = base.copy(); y[y.index > '2026-10-22'] *= mult
        rc, o, rws, _ = mc(we50(f'e50_p{mult}.csv', y))
        res[mult] = (rc, dec(rws))
    flips = {m: v[1].get('regime') for m, v in res.items()}
    rec('P01', '含息檔前推段（N2 不完整）', '含息檔 2026-10-23～12-31 每列 ×0.92／×1.08（tsd 0050 收盤不變；≤10-22 與凍結檔相同）', 'rc4（N2 到 11-20＋D1 逐日報酬）',
        f"rc {[v[0] for v in res.values()]}；環境 {flips}（基準 {REG0}）", any(v[0] != 4 for v in res.values()),
        f"×0.92 ma200 {res[0.92][1].get('ma200')} ret60 {res[0.92][1].get('ret60')}；×1.08 ma200 {res[1.08][1].get('ma200')} ret60 {res[1.08][1].get('ret60')}")
    y = base.copy(); y.loc['2026-12-31'] *= 0.85
    rc, o, rws, _ = mc(we50('e50_p02.csv', y))
    rec('P02', '含息檔前推段（D1）', '只把判斷日 12-31 的含息收盤 ×0.85', 'rc4', f"rc{rc} {dec(rws).get('regime')} close {dec(rws).get('e50_tr_close')}", rc != 4, first_line(o, 'D1'))
    fz = pd.read_csv(E50_FROZEN, parse_dates=['date']).set_index('date')['adj']
    y = base.copy(); seg = (y.index > '2026-10-22') & (y.index <= fz.index[-1]); y[seg] *= 1.03
    rc, o, rws, _ = mc(we50('e50_p03.csv', y))
    rec('P03', '含息檔前推段（N2 不完整）', f'10-23～{fz.index[-1].date()}（凍結 e50_spliced 本身就有這 {int(seg.sum())} 列）×1.03', 'rc4（凍結檔已有的列可直接比）',
        f"rc{rc}", rc != 4, first_line(o, '輸入資料錯誤'))
    txt = E1231.read_text().splitlines()
    out = [txt[0]] + [f"{l.split(',')[0]},{float(l.split(',')[1]):.8f}" if l.split(',')[0] <= '2026-10-22' else l for l in txt[1:]]
    p = SCR / 'e50_p04.csv'; p.write_text('\n'.join(out) + '\n')
    rc, o, rws, _ = mc(p)
    rec('P04', '可用性（N2）', '資料組重新產生延伸含息檔時 ≤10-22 改以小數 8 位輸出（數值差 <1e-8）', 'v7：rc4（D13 交付規格：延伸檔＝凍結檔逐字＋其後列，SPEC_v7 十-2 已寫明）', f'rc{rc}', rc != 4,
        first_line(o, '輸入資料錯誤'))
    out = [txt[0]] + [f"{l.split(',')[0]},{repr(float(l.split(',')[1]))}" for l in txt[1:]]
    p = SCR / 'e50_p05.csv'; p.write_text('\n'.join(out) + '\n')
    rc, o, rws, _ = mc(p)
    rec('P05', '可用性（D13）', '延伸含息檔全部以 Python repr（最短可還原浮點）重寫', 'v7：rc4（D13：不是凍結檔逐字；刻意改變，MON-55 時預期 rc0）', f'rc{rc}', rc != 4, first_line(o, '輸入資料錯誤'))
    oh = eo[eo.index <= '2027-01-04'].copy(); oh.loc['2027-01-04', 'open'] *= 1.05
    TRP = SCR / 'trk_p06.csv'; shutil.copy2(SCR / 'trk_main.csv', TRP); TRP.write_text(''.join(TRP.read_text().splitlines(True)[:2]))
    rc, o, rws, _ = mc(E0104, cal=C0104, now=NOW0104, tracker=TRP, extra=('--ohlc', wohlc('ohlc_p06.csv', oh)))
    ex = dec(rws, 'execution')
    rec('P06', 'OHLC（無核對）', '01-04 OHLC 檔的開盤價 ×1.05（tsd 0050 開盤不變）', 'rc4（應對照 tsd 0050 open／close）',
        f"rc{rc}；execution open {ex.get('e50_open_raw')}（tsd {float(eo.loc['2027-01-04', 'open']):.4f}）", rc != 4, first_line(o, '輸入資料錯誤'))

# ================================================================ A：A5 前推區段（N4）涵蓋範圍
if not ONLY or 'A' in ONLY:
    END = pd.Timestamp('2027-01-01'); S = pd.Timestamp('2026-12-31')

    def picks_of(cache, e50p):
        D, meta = LD.load(cache, e50p, END)
        MX.END = MX.SL.END = END
        pk, n = PS.compute_picks(D, S)
        P = MX.prepare(D); SC = L.sel_scores(P)
        k = [k for k, t in enumerate(P['S']) if D['IDX'][t] == S][0]
        del D
        return pk, n, SC[k]

    def mkcache(name, mod):
        d = SCR / name
        if d.exists():
            shutil.rmtree(d)
        d.mkdir()
        a = {k: v.copy() for k, v in P0.items()}
        mod(a)
        np.savez_compressed(d / 'panel_cs.npz', **a)
        shutil.copy2(CA / 'innov.npz', d / 'innov.npz'); shutil.copy2(CA / 'e50_ohlc.csv', d / 'e50_ohlc.csv')
        return d
    pA, nA, scA = picks_of(CA, EA)
    for x in pA:
        PICKS.append(dict(case='A（基準）', rank=x['rank'], code=x['code'], score=x['score']))
    seg0 = F.forward_segment_check(CA, S, root=TSD)
    rec('A00', 'A5 基準', '基準組 A：A5（10-23～12-31）對合成 tsd、名單', 'A5 相同、10 檔', f"A5 ok {seg0['ok']}（{seg0['n_days']} 日 {seg0['n_cmp']} 值）；名單 {[x['code'] for x in pA]}",
        not seg0['ok'], f'{nA} 檔有分數')
    tgt = pA[0]['code']; j = list(PCOLS).index(tgt)
    fs = np.asarray(PIDX >= pd.Timestamp('2026-10-23'))

    def amt_cut(a):
        a['AMT'][fs, j] = 1.0
    CAMT = mkcache('cache_amt', amt_cut)
    seg = F.forward_segment_check(CAMT, S, root=TSD)
    pM, _, _ = picks_of(CAMT, EA)
    for x in pM:
        PICKS.append(dict(case=f'AMT（{tgt} 10-23 起成交值＝1）', rank=x['rank'], code=x['code'], score=x['score']))
    rec('A01', 'A5 涵蓋（N4 不完整）', f'延伸面板中第 1 名 {tgt} 的 AMT（成交值）在 10-23 之後改成 1（tsd amount 不變；60 日均成交值跌破 3e7 流動性門檻）',
        'A5 不符 → FAIL（D2）', f"A5 ok {seg['ok']}（不符 {seg['n_mismatch']} 筆）；名單 {[x['code'] for x in pM]}", seg['ok'],
        f"名單差 {sorted(set(x['code'] for x in pA) ^ set(x['code'] for x in pM))}；面板 AMT、VOL、H、L 與 tsd amount、volume、high、low 在 2026-10-29 逐值相同（1091 檔差 0）→ A5 擴充這 4 欄零成本")

    def hlv(a):
        for k in ('H', 'L', 'VOL'):
            a[k][fs] = a[k][fs] * 1.5
        a['MK'][fs] = np.where(a['MK'][fs] == 1, 2, a['MK'][fs])
    CH = mkcache('cache_hlv', hlv)
    seg = F.forward_segment_check(CH, S, root=TSD)
    rec('A02', 'A5 涵蓋（D2）', '10-23 之後全部股票 H、L、VOL ×1.5，上市別 MK 1→2', 'A5 不符', f"A5 ok {seg['ok']}（不符 {seg['n_mismatch']} 筆；例 {seg['mismatch'][:2]}）", seg['ok'],
        'MK 影響選股範圍（U 需 MK＝1）；H／L 影響漲跌停判定')

    def both(x, ym):
        m = x['code'].astype(str) == tgt
        x.loc[m & (x['date'].astype(str).str[:10] >= '2026-11-02'), ['open', 'close', 'high', 'low']] *= 1.3
        x.loc[m, 'change'] = np.nan
        return x
    TSDB = tsd_copy('tsd_both', both)

    def cboth(a):
        k = np.asarray(PIDX >= pd.Timestamp('2026-11-02'))
        for kk in ('O', 'C', 'H', 'L'):
            a[kk][k, j] *= 1.3
        a['CHG'][fs, j] = np.nan
    CB = mkcache('cache_both', cboth)
    seg = F.forward_segment_check(CB, S, root=TSDB)
    rec('A03', 'A5 第二來源（R8）', f'面板與 tsd 一致地把 {tgt} 11-02 起價格 ×1.3（模擬同一上游錯誤同時進入兩者）', '依設計無法察覺（R8）', f"A5 ok {seg['ok']}", False,
        '殘餘：tsd 是唯一第二來源；面板由 tsd 產生時 A5 只證明「面板＝tsd」，不證明資料正確')

    # ---------------- 選組閘門：先建一個驗收 PASS 的組 #1（測試流程），供 A04～A08
    def reg(cache, e50p, out, sim, note='', tsd=TSD, extra=()):
        return run(PY + ['forward/v7/register_inputs_v7.py', '--panel-cache', cache, '--e50', e50p, '--out-dir', out, '--anchor-sim', sim, '--note', note,
                         '--tsd-daily', tsd, *extra])

    def acc(cache, e50p, out, sim, tsd=TSD, skip_b=True, bg=False, extra=()):
        a = PY + (['-u'] if bg else []) + ['forward/v7/acceptance_check_v7.py', '--panel-cache', cache, '--e50', e50p, '--out-dir', out, '--anchor-sim', sim,
                                           '--tsd-daily', tsd] + (['--skip-b'] if skip_b else []) + list(extra)
        return run(a, bg=bg)

    def gate(out, sim, tsd=TSD, s=S):
        try:
            r, a, _, sg = LD.real_gate(Path(out), F.SimAnchor(Path(sim), Path(out)), s, F.load_hist_ref(), tsd_root=tsd)
            return f"SELECTED #{r['set_id']}（{a['status']}；跳過 {sg['skipped']}；事後修正 {sg['revisions'][1]}）"
        except F.Refused as ex:
            return f'REFUSED {ex}'

    G1, S1 = SCR / 'g1', SCR / 'g1_sim'
    rc1, o1 = reg(CA, EA, G1, S1, '組 #1'); F.sim_commit(G1, S1)
    rc2, o2 = acc(CA, EA, G1, S1); F.sim_commit(G1, S1)
    J1 = json.load(open(G1 / 'acceptance_v6_1.json', encoding='utf-8')) if (G1 / 'acceptance_v6_1.json').exists() else {}
    g = gate(G1, S1)
    rec('E07', '12-31 全流程', '登錄組 #1（延伸到 01-08）→ commit → 驗收（--skip-b）→ commit → 選組（tsd 已含 12-31）', 'rc0／PASS／選 #1',
        f"rc{rc1}/rc{rc2} {J1.get('status')}；{g[:60]}", not (rc2 == 0 and g.startswith('SELECTED #1')), tail(o2, 2))

    # A04 tsd 事後修正 → 已 PASS 的組 #1 在閘門被 N4 拒；依規則也無法改選 #2 → 卡死
    i16 = PIDX.get_loc(pd.Timestamp('2026-11-16'))
    kk = [c for jj, c in enumerate(PCOLS) if c not in {x['code'] for x in pA} and np.isfinite(P0['C'][i16, jj])][5]

    def revise(x, ym):
        if ym != (2026, 11):
            return None
        m = (x['code'].astype(str) == kk) & (x['date'].astype(str).str[:10] == '2026-11-16')
        x.loc[m, 'close'] = x.loc[m, 'close'] + 0.05
        return x
    TSDR = tsd_copy('tsd_revised', revise)
    gR0 = gate(G1, S1, tsd=TSDR)                       # FWD-05：修正只在工作目錄、尚未 commit → 閘門比 HEAD 已 commit 的 tsd，差異 0（E8）
    F.sim_tsd_commit(TSDR, Path(str(S1) + '_tsdgit'))  # FWD-05（E1）：模擬上游修正被 commit 進 tsd（git 歷史 c0002）
    gR = gate(G1, S1, tsd=TSDR)
    ER2 = we50('e50_set2.csv', e)

    def rmod(a):
        i = PIDX.get_loc(pd.Timestamp('2026-11-16')); jj = list(PCOLS).index(kk)
        a['C'][i, jj] = a['C'][i, jj] + 0.05
    CR = mkcache('cache_rev', rmod)
    rcL, oL = reg(CR, ER2, G1, S1, '組 #2：依修正後 tsd 重建（未揭露）', tsd=TSDR)
    import re as _re
    _m16 = _re.search(r'差異摘要前 16 碼 ([0-9a-f]{16})', oL)          # FWD-06（F2）：rc5 訊息只附前 16 碼；完整摘要以 --explain 取得
    _oe = reg(CR, ER2, G1, S1, 'explain', tsd=TSDR, extra=('--explain',))[1]
    _m = _re.search(r'完整摘要 ([0-9a-f]{64})', _oe) if _m16 else None
    _acc = ()
    if _m:                                             # 總監查明為上游合法修正 → ERRATA「FWD7 放行」章節＋命令列 --accept（模擬 HEAD 的 ERRATA.txt）
        (Path(S1) / 'ERRATA.txt').write_text(f'模擬：{kk} 2026-11-16 收盤為上游合法修正。\n{F.REL_SECTION}\n'
                                             f'FWD7-ACCEPT-TSD-LATE {_m.group(1)} 2026-12-07 理由：上游合法修正（模擬） 核准：總監\n', encoding='utf-8')
        _acc = ('--accept', _m.group(1)[:16])
    rcR, oR = reg(CR, ER2, G1, S1, '組 #2：依修正後 tsd 重建（ERRATA 已揭露）', tsd=TSDR, extra=_acc); F.sim_commit(G1, S1)
    rc3, o3 = acc(CR, ER2, G1, S1, tsd=TSDR, extra=_acc); F.sim_commit(G1, S1)
    gR2 = gate(G1, S1, tsd=TSDR)
    rec('A04', '可用性（N4 誤擋／卡死）', f'組 #1 驗收 PASS 後，上游修正 tsd（{kk} 11-16 收盤 +0.05；raw/tsd_extra/daily/_revisions.tsv 已有 11-30、12-01 兩次真實事後修正）；'
        '資料組依修正後 tsd 重建組 #2 並驗收 PASS',
        'v7（D5＋E1／E8）：修正未 commit → 閘門差異 0；commit 後閘門仍選 #1、差異 1 筆；組 #2 登錄因定案後修正 rc5，ERRATA 寫入解除記號後 rc0、驗收 rc0，閘門仍選 #1',
        f"未 commit：{gR0[:90]}｜commit 後：{gR[:120]}｜#2 登錄 rc{rcL}（記號 {bool(_m)}）→ ERRATA 後 rc{rcR}｜#2 驗收 rc{rc3}｜再選組：{gR2[:60]}",
        not (gR0.startswith('SELECTED #1') and '差異 0 筆' in gR0 and gR.startswith('SELECTED #1') and '差異 1 筆' in gR and rcL == 5 and _m and rcR == 0
             and rc3 == 0 and gR2.startswith('SELECTED #1')),
        f'{oL.strip().splitlines()[-1][:300] if oL.strip() else ""}｜{gR2[:200]}')

    # A05 偽造 FAIL（A5.end 設在面板最後一日之後、tsd 有資料的日期）→ 閘門「重現」A5 → 跳過資料正常的組 #1
    def forge_fail(out, sim, J, reasons, a5_end=None, man_override=None):
        X = json.loads(json.dumps(J))
        X['status'] = 'FAIL'; X['fail_reasons'] = reasons
        if a5_end is not None:
            X['A5'] = dict(X.get('A5', {}), end=a5_end, ok=False)
        if man_override:
            X['manifest'] = dict(X['manifest'], **man_override)
        p = Path(out) / 'acceptance_v6_1.json'
        p.write_text(json.dumps(X, ensure_ascii=False, indent=1))
        AC_COLS = AC.LEDGER_COLS
        with open(Path(out) / 'acceptance_v6_ledger.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=AC_COLS); w.writeheader()
            w.writerow(dict(run_utc=X['run_utc'], set_id='1', json_file=p.name, json_sha256=sha(p), status='FAIL', manifest_sha256=X['manifest_sha256'],
                            n_files=X['n_files'], nav_hist_sha256=X['nav_hist_sha256'], hist_ref_sha256=X['hist_ref_sha256'], script_sha256=X['code']['script_sha256'],
                            code_v6_sha256=X['code']['code_v6_sha256'], A_nav=True, A_D=True, A_panel=True, A_fwdseg=False, A_e50=True,
                            tsd_snapshot_sha256=X.get('tsd_snapshot_sha256', ''), n_tsd_revisions=0, B_needs_disclosure=False,
                            tool_version='acceptance_check_v7'))
        F.sim_commit(out, sim)

    def setup_two(name, e1, e2):
        G, Sx = SCR / name, SCR / f'{name}_sim'
        reg(CA, e1, G, Sx, '組 #1（資料正常）'); F.sim_commit(G, Sx)
        return G, Sx

    def add_second(G, Sx, e2):
        reg(CA, e2, G, Sx, '組 #2'); F.sim_commit(G, Sx)
        rc, o = acc(CA, e2, G, Sx); F.sim_commit(G, Sx)
        return rc
    if J1:
        G5, S5 = setup_two('g5', EA, None)
        forge_fail(G5, S5, J1, ['A5 前推區段與 tsd 上市日 K 不同'], a5_end='2027-01-15')
        rc = add_second(G5, S5, we50('e50_g5b.csv', e))
        g5 = gate(G5, S5)
        rec('A05', 'FAIL 重現閘門（N5）', '偽造組 #1 的 FAIL JSON（欄位抄自真 PASS JSON、程式 sha 正確），fail_reasons＝A5、A5.end＝2027-01-15（面板只到 01-08、tsd 到 01-15）並 commit；組 #2 驗收 PASS',
            'REFUSED（D3：重算以面板可用最後一日為終點，JSON 的 end 不符即拒）', g5[:80], not g5.startswith('REFUSED'),
            f'{g5[:300]}｜原因：reproduce_fail 以 J["A5"]["end"]（偽造者可控）呼叫 forward_segment_check，tsd 多出的日期使「日期集合不同」→ 視為重現')
        G6, S6 = setup_two('g6', EA, None)
        forge_fail(G6, S6, J1, ['A5 前推區段與 tsd 上市日 K 不同'], a5_end='2026-10-01')
        add_second(G6, S6, we50('e50_g6b.csv', e))
        g6 = gate(G6, S6)
        rec('A06', 'FAIL 重現閘門（N5）', '同上但 A5.end＝2026-10-01（前推區段為空）', 'REFUSED（重現不了）', g6[:60], not g6.startswith('REFUSED'), g6[:300])
        G7, S7 = setup_two('g7', EA, None)
        forge_fail(G7, S7, J1, ['A2 載入後陣列不同'])
        add_second(G7, S7, we50('e50_g7b.csv', e))
        g7 = gate(G7, S7)
        rec('A07', 'FAIL 重現閘門（N5）', '偽造 FAIL（fail_reasons＝A2），資料其實正常', 'REFUSED（A2 重算相同）', g7[:60], not g7.startswith('REFUSED'), g7[:300])
        E81 = we50('e50_g8a.csv', e)
        G8, S8 = setup_two('g8', E81, None)
        J8 = json.load(open(G8 / 'inputs_manifest_v6_1.json', encoding='utf-8')) if (G8 / 'inputs_manifest_v6_1.json').exists() else None
        X1 = json.loads(json.dumps(J1)); X1['manifest_sha256'] = F.committed_rows(G8, F.SimAnchor(S8, G8), LD.REG)[0]['manifest_sha256']
        X1['manifest'] = {(str(E81.resolve()) if k == str(EA.resolve()) else k): (sha(E81) if k == str(EA.resolve()) else v) for k, v in J1['manifest'].items()}
        y = e.copy(); y.iloc[-400] *= 1.01; we50('e50_g8a.csv', y)            # 事後改動已登錄組 #1 的含息檔（≤10-22 的一列）
        forge_fail(G8, S8, X1, ['A2 載入後陣列不同'], man_override={str(E81.resolve()): sha(E81)})
        add_second(G8, S8, we50('e50_g8b.csv', e))
        g8 = gate(G8, S8)
        mtxt = ''.join(f'{h}  {p}\n' for p, h in sorted(json.load(open(G8 / 'acceptance_v6_1.json'))['manifest'].items()))
        rec('A08', 'FAIL 重現閘門（N5）／三-1 (f)', '事後改動已登錄組 #1 的含息檔（≤10-22 一列 ×1.01），偽造 FAIL JSON：manifest_sha256 照登錄值、逐檔 manifest 改成改動後的 sha，fail_reasons＝A2',
            'REFUSED（D4：逐檔 manifest 重算 sha≠登錄 manifest_sha256 → 拒）', g8[:80], not g8.startswith('REFUSED'),
            f"{g8[:260]}｜逐檔 manifest 重算的 sha {F.sha_text(mtxt)[:12]} ≠ JSON manifest_sha256 {X1['manifest_sha256'][:12]}：reproduce_fail 只看逐檔 dict，沒有核對它與登錄 manifest_sha256 一致"
            '（修法：重算 sha_text 比對，或改讀已 commit 的 inputs_manifest_v6_<組號>.json）')

    # A09 N6：驗收執行期間 tsd 只追加新的一天（比對範圍內的值不變）→ rc5（可重跑；可用性）
    TSDQ = tsd_copy('tsd_q')
    GQ, SQ = SCR / 'gq', SCR / 'gq_sim'
    EQ = we50('e50_q.csv', e)
    reg(CA, EQ, GQ, SQ, '組 #1'); F.sim_commit(GQ, SQ)
    p = acc(CA, EQ, GQ, SQ, tsd=TSDQ, skip_b=False, bg=True)
    seen = ''
    for line in p.stdout:
        seen += line
        if line.startswith('A6 含息檔'):
            f = TSDQ / '2027' / '2027-01.parquet'; x = pd.read_parquet(f)
            y = x[x['date'].astype(str).str[:10] == '2027-01-15'].assign(date='2027-01-18')
            pd.concat([x, y], ignore_index=True).to_parquet(f, index=False)
            break
    seen += p.stdout.read(); p.wait()
    rec('A09', '可用性（N6）', '驗收執行中（A5 算完、B 診斷期間）資料組照常把 01-18 追加進 tsd 2027-01 檔（比對範圍 ≤01-08 的值不變）', 'v7（D5／D15）：rc0（A5／A6 對登錄快照；tsd 照常更新不影響）',
        f'rc{p.returncode}', p.returncode != 0, tail(seen, 1)[:250] + '｜注意：tsd 每天晚上原地重寫當月檔，驗收不要與 tsd 更新同時跑（SPEC 十未提）')

# ================================================================ U：真實資料可用性
if not ONLY or 'U' in ONLY:
    for mon in ('2025-06', '2025-07'):
        rc, o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', mon, '--e50', E50_FROZEN, '--tracker', SCR / f'trk_real_{mon}.csv', '--dry'])
        rec(f'U01_{mon}', '可用性（HALT_CAP 真實停牌）', f'真實資料（凍結含息檔、真實 tsd、真實主／交叉日曆）測試模式 --month {mon}', 'rc0（2025-06-11～17 停牌 5 日照常通過）', f'rc{rc}', rc != 0,
            first_line(o, 'N1/N3'))
    t = []
    for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2026/2026-1[012].parquet'))):
        x = pd.read_parquet(f, columns=['date', 'code', 'close']); t.append(x[x['code'] == '0050'])
    t = pd.concat(t); t['date'] = pd.to_datetime(t['date'].astype(str).str[:10]); t = t.set_index('date').sort_index()
    fz = pd.read_csv(E50_FROZEN, parse_dates=['date']).set_index('date')['adj']
    lines = E50_FROZEN.read_text().splitlines()
    ext = [f"{d.date()},{repr(float(fz.iloc[-1] * t.loc[d, 'close'] / t.loc[fz.index[-1], 'close']))}" for d in t.index if d > fz.index[-1]]
    ER = SCR / 'e50_real_to1204.csv'; ER.write_text('\n'.join(lines + ext) + '\n')
    r_ratio = (fz / fz.shift(1)).loc['2026-10-23':]; t_ratio = (t['close'] / t['close'].shift(1)).reindex(r_ratio.index)
    maxd = float((r_ratio - t_ratio).abs().max())
    rc, o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-11', '--e50', ER, '--tracker', SCR / 'trk_u02.csv', '--dry'])
    rc_o, o_o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-11', '--e50', ER, '--dry'])
    _gh = subprocess.run(['/usr/bin/git', '-C', '/home/user/-', 'show', 'HEAD:research/tw_stock_selection/agents/mix05/forward/v7/fwdv7lib.py'], capture_output=True)
    _v7_head = _gh.returncode == 0 and _gh.stdout == (FWD / 'v7' / 'fwdv7lib.py').read_bytes()
    _code_head = subprocess.run(['/usr/bin/git', '-C', '/home/user/-', 'show', 'HEAD:research/tw_stock_selection/agents/mix05/forward/CODE_v7.sha256'], capture_output=True)
    _v7_head = _v7_head and _code_head.returncode == 0 and _code_head.stdout == (FWD / 'CODE_v7.sha256').read_bytes()
    # FWD-06：本 session 期間，他處的「進行中快照」commit 會把工作中的 v7 檔一併 commit；預期依 HEAD 狀態而定
    rec('U02o', '可用性（正式模式）', f'正式 tracker --dry（v7 與 CODE_v7 {"已" if _v7_head else "未"}＝git HEAD）',
        'HEAD＝工作目錄 → rc0 只印不寫；否則 rc5（未 commit → 拒；不寫檔）', f'rc{rc_o}',
        not ((rc_o == 0 and '判斷日' in o_o) if _v7_head else (rc_o == 5 and '未 commit' in o_o)), tail(o_o, 1)[:250])
    rec('U02', '可用性（D1 真實資料）', '測試模式 --dry（真實 tsd、真實主／交叉日曆、HEAD 凍結參考）：2026-11，含息檔＝凍結檔逐字＋tsd 0050 收盤比延伸到 12-04',
        'rc0、D1 逐日報酬相符', f'rc{rc}', not (rc == 0 and 'D1 2026-11-23～' in o), f"{first_line(o, 'N2')}｜{first_line(o, '判斷日')}｜佐證：凍結含息檔 10-23～11-20 逐日報酬與 tsd 0050 收盤比最大差 {maxd:.2e}（可作 N2 前推段核對）")
    fb = SCR / 'fakebin_log'; fb.mkdir(exist_ok=True); lg = SCR / 'git_calls.log'
    (fb / 'git').write_text(f'#!/bin/sh\necho "$@" >> {lg}\nexec /usr/bin/git "$@"\n'); os.chmod(fb / 'git', 0o755)
    rc, o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-11', '--e50', ER, '--dry'], env=dict(os.environ, PATH=f"{fb}:{os.environ['PATH']}"))
    rc2, o2 = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-11', '--e50', ER, '--tracker', SCR / 'trk_u03.csv', '--dry'], env=dict(os.environ, PATH=f"{fb}:{os.environ['PATH']}"))
    n = len(lg.read_text().splitlines()) if lg.exists() else 0
    rec('U03', 'git／環境（D9）', '同 U02（正式 --dry 與測試模式各一次），但 PATH 前面放「只記錄、照轉」的假 git', 'v7：假 git 被呼叫 0 次（寫死 /usr/bin/git）', f'rc{rc}/rc{rc2}；假 git 被呼叫 {n} 次', n > 0,
        '與 G03 合看：能改 PATH 的人可讓 check_records 看到假的 HEAD 內容（修法：/usr/bin/git 寫死，或核對 shutil.which("git") 的 realpath）')
    cp = SCR / 'long_base_v3_newfile_only'
    if cp.exists():
        shutil.rmtree(cp)
    cp.mkdir()
    (cp / 's140_new_study.py').write_text('print(1)\n')
    old = F.GUARD_DIRS; F.GUARD_DIRS = tuple(list(old[:5]) + [cp])
    try:
        F.import_guard(); st = 'OK'
    except F.Refused as ex:
        st = f'REFUSED {str(ex)[:200]}'
    (cp / 'pandas.py').write_text('raise SystemExit(9)\n')
    try:
        F.import_guard(); st2 = 'OK'
    except F.Refused as ex:
        st2 = f'REFUSED {str(ex)[:200]}'
    F.GUARD_DIRS = old
    rec('U04', '可用性（D14）', 'LONG 組在 long_base_v3/ 新增一支研究程式 s140_new_study.py（以副本模擬）；再加一個會遮蔽 pandas 的 pandas.py', 'v7：前者不擋（OK）、後者擋（REFUSED）',
        f'{st[:20]}／{st2[:60]}', not (st == 'OK' and st2.startswith('REFUSED')), st2)

FWD1 = snap()
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', '紀律', 'forward/ 頂層檔測前後 sha＋mtime', '無改動', f'{len(FWD1)} 檔；改動 {chg}', bool(chg), '')
tag = ('_' + ''.join(sorted(ONLY))) if ONLY else ''
with open(OUT / f'data_e2e_results_v7{tag}.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'group', 'attack', 'expect_v7', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
if PICKS:
    with open(OUT / f'data_e2e_picks_v7{tag}.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['case', 'rank', 'code', 'score']); w.writeheader(); w.writerows(PICKS)
print(f"缺陷 {sum(bool(r['defect']) for r in RES)}／{len(RES)}；{time.time() - T0:.0f}s")
