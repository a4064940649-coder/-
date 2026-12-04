#!/usr/bin/env python3
"""S117 事後診斷（驗證之後才寫，不影響判定）→ results_posthoc.json
1. 同曝險超額：每筆毛報酬 − 持有日數 × 同期 TX 平均日報酬（毛、不扣成本）。看「月初窗口」是否真的比平常日子好，
   而不只是牛市漂移（逐筆 t 對 0 檢定會把大盤上漲也算進去）。
2. 全期 2016-10～2026-10 凍結格描述。
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pandas as pd
import s117lib as L
import run_s117 as R


def main():
    near, allc, tw, ab = R.base()
    r0, _ = L.bh_daily(near, allc, slip=0.0)
    out = {'note': '驗證後才計算的描述，不參與判定。'}
    for per_name, per in {'train': L.TRAIN, 'valid': L.VALID, 'full': ('2016-10-01', '2026-10-31')}.items():
        mu = r0.loc[per[0]:per[1]].mean()
        blk = {'tx_avg_daily_bps': float(mu * 1e4)}
        for g, (a, b, f) in L.GRIDS.items():
            t, _ = L.tx_trades(near, allc, ab, a, b, f)
            t = R.in_period(t, per, per_name); t = t[t['ok']]
            ex = t['gross'] - t['days'] * mu
            blk[g] = {'n': int(len(t)), 'gross_mean_pct': float(t['gross'].mean() * 100),
                      'same_exposure_excess_mean_pct': float(ex.mean() * 100), 't_excess': L.tstat(ex),
                      'net_mean_pct': float(t['net'].mean() * 100), 't_net': L.tstat(t['net'])}
        out[per_name] = blk
    (HERE / 'results_posthoc.json').write_text(json.dumps(L.rnd(out), ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(L.rnd(out), ensure_ascii=False))


if __name__ == '__main__':
    main()
