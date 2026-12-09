#!/usr/bin/env python3
"""C4-D 定版前置：V_F10 正式產出（GOV＋資料組；D-077 ②；PREREG v1.2 9.3、15.1(1)；GOV_DATA_PREREQ 第二節）。

用法：cd agents/c4d/tools && python3 -I -B c4d_v_calc.py   → 輸出 agents/c4d/V_F10.txt（決定性；不含時間戳）

方法（與 GOV_DATA_PREREQ 2.1～2.6 相同，只是改成正式程式）：
- import governance/c3_v_calc_v11.py 與 governance/mix05_v_calc_v11.py 原檔（sha 核對凍結值，不修改），用其原函式：
  白名單判欄 classify_v11、成員 (i) 名稱規則 strategy_filter、run_readings（終點固定窗官方值）、
  mix05 的快速引擎 daily_engine／daily_stats／monthly_stats／var_from（滾動窗全部位置；先在終點固定窗與原函式逐讀法核對）。
- 範圍：帳本前 338 行（sha 錨點由 c3_v_calc_v11.registry_rows 核對）中家族 F10_DISPOSAL 有保存序列的兩列：
    序 74 O13 → o_disposal_d0_exec_close/navs.parquet（日頻）；序 11 FAM-o_disposal_rejudge → o5 family_excess／family_ret 中 folder＝o_disposal_rejudge。
  「F10登記」＝上述兩者；「F10寬」＝日頻同上＋o5 中 folder 含 disposal 的全部成員。兩者都算、取最大（D-045 取嚴）。
- 截斷：網格日曆、日頻序列一律截至 2026-08-07（含）；o5 視窗只留迄日 ≤ 2026-08-07 者。檔案整檔讀入，但截止日以後的觀測在任何計算前即丟棄。
- 窗長 490／735／980／1,225；終點固定窗終點 2026-08-07；滾動窗為截斷後網格日曆上全部位置。
  覆蓋 3 × 成員 2 × 頻率組 3（日／月／日＋月）× 口徑 4；逐位置條數 ≥30 才可估（D-047）；V_F10＝全部合格讀法最大值（年化）。
- 月頻超額（S78／S81／S85）不屬 F10：以一條全 NaN 佔位傳入原函式（原函式不接受空月頻輸入；全 NaN 欄任何覆蓋都不合格，不影響讀法）。
- 不讀 live_tracking、o_forward_infra_live、mix05/forward、NEW-06*、MIX-07、C3（原函式 guard 一併把關）；不產生 p 值；只寫 V_F10.txt。
"""
from __future__ import annotations
import hashlib, importlib.util, math, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent            # agents/c4d/tools
C4D = HERE.parent                                 # agents/c4d
ROOT = C4D.parent.parent                          # research/tw_stock_selection
GOV = ROOT / 'governance'
OUT = C4D / 'V_F10.txt'
C3_FILE, C3_SHA = GOV / 'c3_v_calc_v11.py', 'd0acab841a61137f0201a0a01a157f476f399e5e2d5cf372732357915a780ef9'
MX_FILE, MX_SHA = GOV / 'mix05_v_calc_v11.py', '2bc223f6bf2430786d2968dba5dec9ea287d800a8a711df20fd99514f947a0df'
CUTOFF = pd.Timestamp('2026-08-07')
LENS = [490, 735, 980, 1225]
THR = 30
SENS = [10, 30, 50, 100]
TOL = 1e-9
V_BASE = 3.48997654194804                         # PREREG 9.3：V_ann＝max(3.48997654194804, V_F10)
EXPECT = 1.217143919070124                        # GOV_DATA_PREREQ 2.5（暫存程式結果；本程式須重現）
DAILY_FILE = 'o_disposal_d0_exec_close/navs.parquet'
SEQ_DAILY, SEQ_O5 = ('74', 'O13'), ('11', 'FAM-o_disposal_rejudge')


def load_mod(name, path, sha):
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise SystemExit(f'拒絕：{path.name} sha 與凍結值不符')
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp); sys.modules[name] = m; sp.loader.exec_module(m)
    return m


V = load_mod('c3v11', C3_FILE, C3_SHA)
MX = load_mod('mix05v11', MX_FILE, MX_SHA)
COVS, MEMS, MEAS = V.COVS, V.MEMS, V.MEAS


def load():
    rows = V.registry_rows()                       # 前 338 行 sha 錨點核對
    f10 = [r for r in rows if r['家族'] == 'F10_DISPOSAL']
    with_series = [(r['序'], r['題目代號'], r['序列檔'].strip()) for r in f10 if r['序列檔'].strip()]
    want = {(SEQ_DAILY[0], SEQ_DAILY[1], DAILY_FILE), (SEQ_O5[0], SEQ_O5[1], 'o_main_spa_breaks/data/family_excess.parquet')}
    if set(with_series) != want:
        raise SystemExit(f'拒絕：帳本前 338 行 F10 有序列列與預期不符 {with_series}')
    no_series = [(r['序'], r['題目代號']) for r in f10 if not r['序列檔'].strip()]
    grid = pd.read_csv(V.GRID, parse_dates=['date']).set_index('date'); V.sha_file(V.GRID)
    grid_full_end = grid.index[-1]
    grid = grid[grid.index <= CUTOFF]
    gcols = [c for c in grid.columns if V.re.fullmatch(r'BVOL\d\d', c)]
    if grid[['rf', 'B0050'] + gcols].isna().any().any():
        raise SystemExit('拒絕：網格有缺值')
    levels = np.array([int(c[4:]) / 100 for c in gcols])
    cal = grid.index
    # 日頻：白名單判欄（原函式），截斷
    raw = V.read_raw(DAILY_FILE)
    nonret, wl_rows = [], []
    c11, k11 = V.classify_v11(DAILY_FILE, raw, nonret, wl_rows)
    daily, cls11 = {}, {}
    raw_last = raw.index.max()
    for c, s in c11.items():
        s = s[s.index <= CUTOFF]
        daily[f'{DAILY_FILE}::{c}'] = s; cls11[(DAILY_FILE, c)] = k11[c]
    names = {DAILY_FILE: list(c11)}
    last_obs = max(s.dropna().index.max() for s in daily.values())
    if last_obs > CUTOFF:
        raise SystemExit('拒絕：日頻有截止日以後觀測')
    # o5
    if hashlib.sha256((V.O5 / 'family_members.csv').read_bytes()).hexdigest() != V.O5_MEMBERS_SHA:
        raise SystemExit('拒絕：o5 族群檔 sha 不符凍結值')
    V.sha_file(V.O5 / 'family_members.csv')
    mem = pd.read_csv(V.O5 / 'family_members.csv')
    fe = pd.read_parquet(V.O5 / 'family_excess.parquet'); V.sha_file(V.O5 / 'family_excess.parquet')
    fr = pd.read_parquet(V.O5 / 'family_ret.parquet'); V.sha_file(V.O5 / 'family_ret.parquet')
    starts = list(fe.index)
    ends = [starts[i + 1] if i + 1 < len(starts) else pd.NaT for i in range(len(starts))]   # 末窗起日已晚於截止日，直接不用
    keep = [i for i in range(len(starts)) if not pd.isna(ends[i]) and ends[i] <= CUTOFF]
    fe, fr = fe.iloc[keep], fr.iloc[keep]
    o5_start = list(fe.index); o5_end = pd.DatetimeIndex([ends[i] for i in keep])
    scopes = {}
    for sc, sel in (('F10登記', mem.folder == 'o_disposal_rejudge'), ('F10寬', mem.folder.str.contains('disposal'))):
        ids = list(mem.member_id[sel])
        scopes[sc] = dict(fe=fe[[c for c in fe.columns if c in set(ids)]], fr=fr[[c for c in fr.columns if c in set(ids)]],
                          folders=mem.folder[sel].value_counts().to_dict(), n_ids=len(ids))
    pm = cal.to_period('M')
    mex = {'PLACEHOLDER_非F10月超額': pd.Series(np.nan, index=pd.PeriodIndex(sorted(set(pm)), freq='M'), dtype=float)}
    return dict(grid=grid, gcols=gcols, levels=levels, cal=cal, daily=daily, names=names, cls11=cls11, o5_start=o5_start,
                o5_end=o5_end, scopes=scopes, mexcess=mex, last_obs=last_obs, raw_last=raw_last, grid_full_end=grid_full_end,
                n_o5_all=len(starts), wl_rows=wl_rows, nonret=nonret, no_series=no_series)


def main():
    prog_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    X = load()
    cal, grid = X['cal'], X['grid']; Tg = len(cal)
    fix_e = len(cal) - 1
    if cal[fix_e] != CUTOFF:
        raise SystemExit('拒絕：截止日不是網格交易日')
    is_bench = lambda f, c: X['cls11'][(f, c)] != 'S'
    keep = V.strategy_filter(X['names'], is_bench)
    dkeys = list(X['daily'])
    smask = np.array([k in keep for k in dkeys])
    Rdf = pd.DataFrame({k: s.reindex(cal) for k, s in X['daily'].items()})
    E, nfix = MX.daily_engine(Rdf, grid, X['gcols'], X['levels'], LENS)
    V.WINS = {f'L{L}': (str(cal[fix_e - L + 1].date()), str(CUTOFF.date())) for L in LENS}
    rows_fixed, roll, checks = [], {}, []
    for sc, S in X['scopes'].items():
        XX = dict(cal=cal, grid=grid, gcols=X['gcols'], levels=X['levels'], o5_start=X['o5_start'], o5_end=X['o5_end'],
                  fe=S['fe'], fr=S['fr'])
        res, _lines, _ = V.run_readings(X['daily'], X['mexcess'], keep, XX)
        rows_fixed += [(sc,) + r for r in res]
        Xm = dict(XX, mexcess=X['mexcess'])
        mcache = {}
        for L in LENS:
            p = fix_e - L + 1
            ms = MX.monthly_stats(Xm, cal[p], cal[p + L - 1], L, keep, mcache)
            for cov in COVS:
                for mem in MEMS:
                    dst = MX.daily_stats(E[L], L, p, cov, smask if mem.startswith('(i)') else None, mem.startswith('(i)'))
                    for meas in MEAS:
                        ref = {r[3]: (r[5], r[6]) for r in res if r[0] == f'L{L}' and r[1] == cov and r[2] == mem and r[4] == meas}
                        n, S1, SS = dst[meas]; n2, S2, SS2 = ms[(cov, mem, meas)]
                        fast = {'日': (MX.var_from(n, S1, SS), n), '月': (MX.var_from(n2, S2, SS2), n2),
                                '日＋月': (MX.var_from(n + n2, S1 + S2, SS + SS2), n + n2)}
                        for fg, (vf, nf_) in fast.items():
                            vr, nr = ref[fg]
                            ok = (nf_ == nr) and ((not np.isfinite(vr) and not np.isfinite(vf)) or abs(vf - vr) <= TOL)
                            checks.append((sc, L, cov, mem, fg, meas, vr, vf, nr, nf_, ok))
        bad = [c for c in checks if c[0] == sc and not c[-1]]
        if bad:
            raise SystemExit(f'拒絕：快速引擎與 run_readings 不符 {len(bad)} 讀法，例 {bad[:3]}')
        for L in LENS:
            for p in range(Tg - L + 1):
                a_, b_ = cal[p], cal[p + L - 1]
                ms = MX.monthly_stats(Xm, a_, b_, L, keep, mcache)
                for cov in COVS:
                    for mem in MEMS:
                        dst = MX.daily_stats(E[L], L, p, cov, smask if mem.startswith('(i)') else None, mem.startswith('(i)'))
                        for meas in MEAS:
                            n, S1, SS = dst[meas]; n2, S2, SS2 = ms[(cov, mem, meas)]
                            vals = {'日': (MX.var_from(n, S1, SS), n), '月': (MX.var_from(n2, S2, SS2), n2),
                                    '日＋月': (MX.var_from(n + n2, S1 + S2, SS + SS2), n + n2)}
                            for fg, (v, nn) in vals.items():
                                k = (sc, L, cov, mem, fg, meas)
                                cur = roll.get(k)
                                if cur is None:
                                    cur = roll[k] = {'nfin': 0, **{t: [float('nan'), None, 0, 0] for t in SENS}}
                                if np.isfinite(v):
                                    cur['nfin'] += 1
                                    for t in SENS:
                                        if nn >= t:
                                            ct = cur[t]; ct[2] += 1
                                            if not (ct[0] >= v):
                                                ct[0], ct[1], ct[3] = v, (str(a_.date()), str(b_.date())), nn

    def cands_at(t, scope=None):
        cs = []
        for r in rows_fixed:
            if np.isfinite(r[6]) and r[7] >= t and (scope is None or r[0] == scope):
                cs.append((r[6], '終點固定', r[0], r[1], r[2], r[3], r[4], r[5], r[7], V.WINS.get(r[1])))
        for k, d in roll.items():
            v, win, npos, nn = d[t]
            if np.isfinite(v) and (scope is None or k[0] == scope):
                cs.append((v, '滾動', k[0], f'L{k[1]}', k[2], k[3], k[4], k[5], nn, win))
        cs.sort(key=lambda c: (-c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]))
        return cs
    sens = {t: cands_at(t) for t in SENS}
    top = sens[THR][0]
    VF = float(top[0])
    V_ann = max(V_BASE, VF)
    by_scope = {sc: cands_at(THR, sc)[0] for sc in X['scopes']}
    inputs_list = '\n'.join(f'{h}  {k}' for k, h in sorted(V.INPUTS.items()))
    inputs_sha = hashlib.sha256(inputs_list.encode()).hexdigest()
    maxd = max((abs(c[7] - c[6]) for c in checks if np.isfinite(c[6])), default=0.0)

    o = []; O = o.append
    O('C4-D 定版前置：V_F10 正式產出檔（GOV＋資料組；D-077 ②；PREREG v1.2 9.3、15.1(1)）')
    O('=' * 100)
    O('本檔由 agents/c4d/tools/c4d_v_calc.py 決定性產生（python3 -I -B；不含時間戳）。未改 governance/；未讀 live_tracking、o_forward_infra_live、')
    O('mix05/forward、NEW-06*、MIX-07、C3；輸入檔中 2026-08-07 以後的觀測與 o5 視窗在讀入後、任何計算前即截斷（不進入任何計算、不顯示）；不產生 p 值。')
    O('')
    O('一、結果')
    O(f'  V_F10（年化；逐位置條數 ≥{THR} 才可估；全部合格讀法取最大）＝{VF!r}　→ 每期（日）＝{VF / 252!r}')
    O(f'      來源：{top[1]}／範圍 {top[2]}／窗長 {top[3][1:]} 日（{top[9][0]}～{top[9][1]}）／覆蓋 {top[4]}／成員 {top[5]}／頻率組 {top[6]}／口徑 {top[7]}，{top[8]} 條')
    O(f'  與 GOV_DATA_PREREQ 2.5 的 {EXPECT!r} 比較：{"逐位元相同（重現）" if VF == EXPECT else f"不同（差 {VF - EXPECT!r}）"}')
    O(f'  PREREG 9.3：V_ann＝max({V_BASE!r}, V_F10)＝{V_ann!r}　→ 每期 {V_ann / 252!r}；'
      + ('V_F10 < 3.48997654194804，9.4 表的 V 不變。' if VF < V_BASE else 'V_F10 > 3.49，須改 9.4 表。'))
    O('  各範圍（≥30）最大：' + '；'.join(f'{sc} {c[0]!r}（{c[1]}／L{c[3][1:]}／{c[4]}／{c[5]}／{c[6]}／{c[7]}，{c[8]} 條，{c[9][0]}～{c[9][1]}）'
                                      for sc, c in by_scope.items()))
    O(f'  快速引擎核對：終點固定窗 {len(checks)} 讀法與 c3_v_calc_v11.run_readings 逐讀法相符（|Δ|≤{TOL:g}、條數相同）；最大 |Δ| {maxd:.3e}。')
    O('  快速引擎中數值條件差、改以原公式逐窗重算的 (位置, 欄) 數：' + '、'.join(f'L{L}/{ms} {n}' for (L, ms), n in sorted(nfix.items())))
    O(f'  程式 sha256（agents/c4d/tools/c4d_v_calc.py）＝{prog_sha}')
    O(f'  方法程式 sha256：governance/c3_v_calc_v11.py＝{C3_SHA}；governance/mix05_v_calc_v11.py＝{MX_SHA}（import 原檔，未修改）')
    O(f'  輸入清單 sha256（第五節各行以 \\n 連接）＝{inputs_sha}')
    O('')
    O('二、方法')
    O('  工具：c3_v_calc_v11 的 registry_rows、read_raw、classify_v11（白名單判欄）、strategy_filter（成員 (i) 名稱規則）、run_readings（終點固定窗官方值）；')
    O('        mix05_v_calc_v11 的 daily_engine、daily_stats、monthly_stats、var_from（滾動窗快速引擎；先在終點固定窗與原函式逐讀法核對，不符即拒絕）。')
    O('  讀法：窗長 4 × 覆蓋 {完整, ≥98%, min_obs24} × 成員 {(i) 策略報酬欄, (ii) 全部報酬類欄} × 頻率組 {日, 月, 日＋月} × 口徑 {V_abs, V_IR0050, V_IRBVOL_d, V_IRBVOL_dt}；')
    O('        日頻 SR ×√252、月頻 ×√12，V＝跨試驗 SR 變異數（年化）；日＋月為兩組年化 SR 合併後的變異數。')
    O(f'  門檻：D-047 逐位置條數 ≥{THR} 才可估（採用）；敏感度 ≥10／≥50／≥100 只報告。全部合格讀法（終點固定＋滾動）取最大。')
    O('  月頻超額（S78／S81／S85）不屬 F10：以一條全 NaN 佔位傳入原函式（任何覆蓋都不合格，不影響讀法）。')
    O('')
    O('三、範圍與截斷')
    O(f'  帳本前 338 行 F10_DISPOSAL 有保存序列的列：序 {SEQ_DAILY[0]} {SEQ_DAILY[1]}（{DAILY_FILE}）、序 {SEQ_O5[0]} {SEQ_O5[1]}（o5 family_excess／family_ret）。')
    O('  F10 其他列帳上無保存序列，無法納入：' + '、'.join(f'序 {s} {r}' for s, r in X['no_series']) + '。')
    ncls = {}
    for _f, _c, cls, _form, _w in X['wl_rows']:
        ncls[cls] = ncls.get(cls, 0) + 1
    O(f'  日頻：{DAILY_FILE} 白名單判欄 ' + '、'.join(f'{k} {v}' for k, v in sorted(ncls.items())) + f' 欄；成員 (i) 經名稱規則後 {len(keep)} 欄。'
      f'原檔最晚觀測 {X["raw_last"].date()}，截至 {CUTOFF.date()}（截斷後最晚觀測 {X["last_obs"].date()}）。')
    O(f'  網格日曆：benchmark/out/review/bvol_grid_daily.csv.gz（原末日 {X["grid_full_end"].date()}）截至 {CUTOFF.date()}：{cal[0].date()}～{cal[-1].date()}，{Tg} 日。')
    O(f'  o5 視窗：全部 {X["n_o5_all"]} 個中只留迄日 ≤ {CUTOFF.date()} 者 {len(X["o5_start"])} 個（最後迄日 {X["o5_end"].max().date()}）。')
    for sc, S in X['scopes'].items():
        O(f'  {sc}：o5 成員 {S["n_ids"]} 條（' + '、'.join(f'{k} {v}' for k, v in S['folders'].items()) +
          f'）；family_excess {S["fe"].shape[1]} 條、family_ret {S["fr"].shape[1]} 條；日頻同上。')
    O(f'  終點固定窗（終點 {CUTOFF.date()}）：' + '；'.join(f'{k[1:]} 日 {v[0]}～{v[1]}' for k, v in V.WINS.items()) + '。')
    O('  滾動窗：截斷後網格日曆全部位置（' + '／'.join(f'L{L} {Tg - L + 1}' for L in LENS) + ' 個位置）。')
    O('')
    O('四、敏感度表（只報告；採用 ≥30）')
    O('  | 門檻 | 最大 V 年化 | 來源 | 範圍 | 窗長 | 覆蓋 | 成員 | 頻率組 | 口徑 | 條數 | 位置（起～迄） |')
    for t in SENS:
        c = sens[t][0]
        O(f'  | ≥{t}{"（採用）" if t == THR else ""} | {c[0]!r} | {c[1]} | {c[2]} | {c[3][1:]} | {c[4]} | {c[5]} | {c[6]} | {c[7]} | {c[8]} | {c[9][0]}～{c[9][1]} |')
    O('')
    O('五、輸入檔 sha256')
    for line in inputs_list.splitlines():
        O('  ' + line)
    O('')
    O('六、終點固定窗全部讀法（官方值，c3_v_calc_v11.run_readings；年化；nan＝不可估）')
    O('  | 範圍 | 窗長 | 覆蓋 | 成員 | 頻率組 | 口徑 | V 年化 | 條數 | 合格 |')
    for r in rows_fixed:
        q = '是' if (np.isfinite(r[6]) and r[7] >= THR) else '否'
        O(f'  | {r[0]} | {r[1][1:]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]!r} | {r[7]} | {q} |')
    O('')
    O(f'七、滾動窗各讀法組：合格位置（條數 ≥{THR}）中的最大值')
    O('  | 範圍 | 窗長 | 覆蓋 | 成員 | 頻率組 | 口徑 | 合格最大 V 年化 | 該位置條數 | 位置（起～迄） | 合格位置數 | 值有限位置數 |')
    for k in sorted(roll, key=lambda k: (k[0], k[1], COVS.index(k[2]), k[3], k[4], MEAS.index(k[5]))):
        v, win, npos, nn = roll[k][THR]
        O(f'  | {k[0]} | {k[1]} | {k[2]} | {k[3]} | {k[4]} | {k[5]} | {v!r} | {nn if win else "—"} | {win[0] + "～" + win[1] if win else "—"} | {npos} | {roll[k]["nfin"]} |')
    OUT.write_text('\n'.join(o) + '\n', encoding='utf8')
    for t in SENS:
        c = sens[t][0]; print(f'[敏感度] ≥{t}: {c[0]!r} {c[1:9]} {c[9]}')
    print(f'V_F10 {VF!r}（{"重現" if VF == EXPECT else "不同"}）；V_ann {V_ann!r}；程式 {prog_sha}；輸入清單 {inputs_sha}')
    print('輸出', OUT, hashlib.sha256(OUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
