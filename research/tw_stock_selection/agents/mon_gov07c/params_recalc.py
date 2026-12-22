#!/usr/bin/env python3
"""MON 獨立重算 σ*、h₀、h_V（PREREG v0.4f 4.2 (a)～(e)）。依條文自行撰寫；撰寫與執行時沒有讀 governance/GOV07c_params_calc.py。
只讀：V_MASK 歷史正式淨值（4.2 (a) 指定檔）與 benchlib v1.4 既有基準資料。不讀任何前推淨值。
兩條算法路徑並列：
  路徑一（條文字面）：benchlib.sigma_star_from_returns、Data(基期 2008-01-02)、b_0050、b_vol、log_vol。
  路徑二（judge() 的訓練段算法）：benchlib._h_value（judge() 內算 h 的那個函式），builder 與 judge() L905～907 相同寫法。
  另以本部自己的算式（math.log1p、math.fsum，不經 numpy 的標準差）重算三個對數波動，當作第三個對照。
先把本部結果寫進 <輸出 json>，**之後**才打開治理組的 GOV07c_PARAMS.json 比對。
用法：python3 -I -B params_recalc.py <輸出 json>"""
import sys, json, math, hashlib
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'benchmark'))
sys.dont_write_bytecode = True
import numpy as np, pandas as pd
import benchlib_v14 as bl
assert hashlib.sha256((R / 'benchmark/benchlib_v14.py').read_bytes()).hexdigest().startswith('9a2ff4711210')
NAV = R / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
TS, TE = '2008-01-02', '2026-10-22'
df = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
nav = df['V_MASK'].astype(float); r = (nav / nav.shift(1) - 1).iloc[1:]
ts, te = pd.Timestamp(TS), pd.Timestamp(TE)
Db = bl.Data(TS)
cal = Db.IDX[(Db.IDX > ts) & (Db.IDX <= te)]
seg = r[(r.index > ts) & (r.index <= te)]
assert nav.index[0] == ts and seg.index.equals(cal), 'V_MASK 的日期與 benchlib 市場日曆在訓練段不逐日相同'


def my_log_vol(x):
    L = [math.log1p(float(v)) for v in x]; n = len(L); m = math.fsum(L) / n
    return math.sqrt(math.fsum((v - m) ** 2 for v in L) / (n - 1)) * math.sqrt(252)


# 路徑一
sig, n_train = bl.sigma_star_from_returns(r, TS, TE)
b0 = bl.b_0050(Db)['ret'].iloc[1:]; bv = bl.b_vol(Db, sig)['ret'].iloc[1:]
win = lambda s: s[(s.index > ts) & (s.index <= te)]
assert win(b0).index.equals(cal) and win(bv).index.equals(cal)
h0_1 = sig / bl.log_vol(win(b0)); hV_1 = sig / bl.log_vol(win(bv))
# 路徑二：judge() 的 _h_value（訓練段起點＝基期 → same_benchmark）
base = Db.IDX[Db.t0]
h0_2, src0 = bl._h_value(sig, lambda E: (bl.b_0050(E)['ret'].iloc[1:] if E is not None else b0), base, ts, te, Db)
hV_2, srcV = bl._h_value(sig, lambda E, sg=sig: (bl.b_vol(E, sg)['ret'].iloc[1:] if E is not None else bv), base, ts, te, Db)
# 第三個對照：本部算式
sig_3 = my_log_vol(seg); h0_3 = sig_3 / my_log_vol(win(b0)); hV_3 = sig_3 / my_log_vol(win(bv))
mine = dict(sigma_star=float(sig), h0=float(h0_1), h_V=float(hV_1))
res = dict(inputs=dict(nav_sha256=hashlib.sha256(NAV.read_bytes()).hexdigest(), benchlib_sha256=hashlib.sha256((R / 'benchmark/benchlib_v14.py').read_bytes()).hexdigest(),
                       e50_sha256=bl.file_sha256(bl.E50_FILE), td_sha256=bl.file_sha256(bl.TD_FILE), rate_sha256=bl.file_sha256(bl.RATE_FILE)),
           train=dict(start_exclusive=TS, end_inclusive=TE, n_days=int(n_train), first=str(seg.index[0].date()), last=str(seg.index[-1].date())),
           mon=dict(values=mine, hex={k: v.hex() for k, v in mine.items()}),
           path2_judge_h_value=dict(h0=float(h0_2), h_V=float(hV_2), src=(src0, srcV), same_as_path1=(float(h0_2).hex() == float(h0_1).hex() and float(hV_2).hex() == float(hV_1).hex())),
           path3_own_math=dict(sigma_star=sig_3, h0=h0_3, h_V=hV_3, rel_diff_vs_path1={k: abs(a / b - 1) for k, a, b in (('sigma_star', sig_3, sig), ('h0', h0_3, h0_1), ('h_V', hV_3, hV_1))}))
out = Path(sys.argv[1]); out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps(res, ensure_ascii=False, indent=1))
# ---- 到這裡本部的數字已寫檔；現在才打開治理組的凍結檔比對
pf = R / 'governance/GOV07c_PARAMS.json'; pb = pf.read_bytes(); gov = json.loads(pb)
cmp = dict(params_sha256=hashlib.sha256(pb).hexdigest(), keys=sorted(gov), keys_exact=sorted(gov) == ['h0', 'h_V', 'sigma_star'],
           per_key={k: dict(gov=gov.get(k), mon=mine[k], hex_identical=(isinstance(gov.get(k), float) and float(gov[k]).hex() == mine[k].hex()),
                            rel_diff=(abs(gov[k] / mine[k] - 1) if isinstance(gov.get(k), (int, float)) else None)) for k in mine})
cmp['all_hex_identical'] = all(v['hex_identical'] for v in cmp['per_key'].values())
res['compare_with_gov'] = cmp; out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps(cmp, ensure_ascii=False, indent=1))
