#!/usr/bin/env python3
"""GOV07c 確認題　σ*、h₀、h_V 正式值計算（登記文件草稿 v0.4f 4.2 (a)～(e)；D-234 ⑦）。治理組，2026-12-22。

用法（於 research/tw_stock_selection/governance/）：
  python3 -I -B GOV07c_params_calc.py            只計算並印出，不寫檔
  python3 -I -B GOV07c_params_calc.py --write    另寫凍結檔 GOV07c_PARAMS.json（已存在且內容不同即拒絕；相同則不動）
讀檔（只有這些）：
  agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz 的 V_MASK 欄（登記版本的歷史回測淨值，止於 2026-10-22）；
  benchmark/benchlib.py 及其寫死的基準資料（0050 含息、交易日曆、臺銀利率）。
  不讀任何前推、實盤或網站淨值（agents/live_tracking、o_forward_infra_live、mix05/forward、c4a/forward、NEW-06*、MIX-07 forward、xq_scripts/site/state 皆未讀）。
算法（唯一）：
  r＝V_MASK 日簡單報酬；訓練段 (2008-01-02, 2026-10-22]。
  σ*＝benchlib.sigma_star_from_returns(r, ts, te)。
  B-0050＝benchlib.b_0050(Data(2008-01-02))['ret'].iloc[1:]；B-VOL(σ*)＝benchlib.b_vol(同上, σ*)['ret'].iloc[1:]。
  h₀、h_V＝benchlib._h_value（judge() 的訓練段算法；訓練段起點＝基期 → same_benchmark 路徑）；另以 vol_ratio_h 與 GOV07a 可達性程式的寫法交叉核對，三者須逐位相同。
不算任何策略績效或超額；不產生判定量（本題評估窗在 2027-02-01 以後，本程式不讀其任何資料）。
"""
import hashlib, json, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parent
sys.path.insert(0, str(RS / 'benchmark'))
import benchlib as B  # noqa: E402

NAV = RS / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
TS, TE = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
OUT = HERE / 'GOV07c_PARAMS.json'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    nv = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
    assert nv.index[0] == TS and nv.index[-1] == TE, (nv.index[0], nv.index[-1])
    nav = nv['V_MASK']
    assert np.isfinite(nav.to_numpy()).all() and (nav > 0).all()
    r = nav.pct_change().iloc[1:]
    sig, n = B.sigma_star_from_returns(r, TS, TE)
    assert n == len(r) and n >= 504
    Dfull = B.Data(B.START)                                  # judge() 的 D（只用來取市場日曆）
    cal = Dfull.IDX
    seg = cal[(cal >= TS) & (cal <= TE)]
    assert seg.equals(nv.index), 'V_MASK 日期與 benchlib 市場日曆不一致'
    i0 = int(np.searchsorted(cal.values, np.datetime64(r.index[0]), 'left'))
    base = cal[i0 - 1]
    assert base == TS                                        # judge()：基期＝策略首日前一個市場日
    Db = B.Data(base)
    b0 = B.b_0050(Db)['ret'].iloc[1:]
    bv = B.b_vol(Db, sig)['ret'].iloc[1:]
    h0, s0 = B._h_value(sig, lambda E: (B.b_0050(E)['ret'].iloc[1:] if E is not None else b0), base, TS, TE, Dfull)
    hv, sv = B._h_value(sig, lambda E, sg=sig: (B.b_vol(E, sg)['ret'].iloc[1:] if E is not None else bv), base, TS, TE, Dfull)
    assert s0 == sv == 'same_benchmark', (s0, sv)
    # 交叉核對 1：vol_ratio_h（MULTIPLE_TESTING_SPEC 1.6 所列函式）
    assert B.vol_ratio_h(sig, b0, TS, TE) == h0 and B.vol_ratio_h(sig, bv, TS, TE) == hv
    # 交叉核對 2：GOV07a_reachability.py build() 的寫法（Data(start=首日)、reindex 到 V_MASK 報酬日期）
    D2 = B.Data(start=TS)
    s = nav.pct_change().dropna()
    assert B.log_vol(s) == sig
    assert sig / B.log_vol(B.b_0050(D2)['ret'].reindex(s.index)) == h0
    assert sig / B.log_vol(B.b_vol(D2, sig)['ret'].reindex(s.index)) == hv
    vals = {'sigma_star': float(sig), 'h0': float(h0), 'h_V': float(hv)}
    assert all(np.isfinite(v) and v > 0 for v in vals.values())
    text = json.dumps(vals) + '\n'
    rec = dict(values=vals, hex={k: float(v).hex() for k, v in vals.items()}, repr={k: repr(v) for k, v in vals.items()},
               n_train_days=n, train=(str(TS.date()), str(TE.date())), base=str(base.date()), h_source=s0,
               file_text=text, file_sha256=hashlib.sha256(text.encode()).hexdigest(),
               inputs_sha256={'nav_2008_2026_v3.csv.gz': sha(NAV), 'benchlib.py': sha(RS / 'benchmark/benchlib.py'),
                              'e50_spliced.csv': sha(B.E50_FILE), 'trading_days.txt': sha(B.TD_FILE), 'A13Rate.csv.gz': sha(B.RATE_FILE),
                              'GOV07c_params_calc.py': sha(__file__)},
               env={'python': sys.version.split()[0], 'numpy': np.__version__, 'pandas': pd.__version__})
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    if '--write' in sys.argv[1:]:
        if OUT.exists():
            if OUT.read_text(encoding='utf-8') != text:
                raise SystemExit('拒絕：GOV07c_PARAMS.json 已存在且內容不同（凍結檔不得覆寫）')
            print('GOV07c_PARAMS.json 已存在且相同，不動')
        else:
            OUT.write_text(text, encoding='utf-8')
            print('wrote', OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
