#!/usr/bin/env python3
"""R2008 選股名單出口（D-332；供獨立複核 K8 名單比對）。只產名單：不跑引擎、不算任何報酬。
  python3 -I -B lists.py U1|N0
輸出：scratchpad/r2008/lists/lists_<U1|N0>_B2.csv.gz 與同名 .sha256。範圍：營收月 2008-01～2018-11（開發窗；面板截斷到 PERIODS DEV_END），位移 0～3，
  A（A1／A2／A3）× B（B1／B2）× C（C3／C2／C1）；D 不影響名單。欄位（對照 agents/indep_verify/r2008_k8/README.md ②）：
  month, shift, k（訊號列）, sig_date, A, B, C, valid（1＝換股；0＝該 A 分數股池內有值 < 50 檔、不換股）, n_buy, buy（買進名單，依名次，空白分隔）, hold20（E0 續抱＝季線上前 20 名）。
  名單由 dev.py 同一個選股器（r2008lib.make_selector）經 longtool._signal 產生，與回測用的名單逐筆相同。
注意：longtool._signal 只在「現行 A1（STD）分數股池內有值 ≥ 50 檔」的月份產生訊號列（引擎原樣），所以 A2、A3 在 STD 不足 50 檔的月份沒有列（本檔照實不列）。
門禁：K9、PREREG、資料版本雜湊、DEPS；載入後核除權息修正格數（D5）。"""
import sys, json, gzip
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

DIV = sys.argv[1] if len(sys.argv) > 1 else ''
assert DIV in ('U1', 'N0'), __doc__
PER = R.read_periods(); R.check_prereg(); R.check_data()
R.set_div(DIV)
T = R.engine()
R.check_deps()
P0, U0 = T.panel()
P, U = R.truncate(P0, U0, PER.DEV_END)
Z, _F = R.scores(P0, 'B2'); del _F
RT = T.surge_rt('B2')
M0, M1 = pd.Period('2008-01', 'M'), pd.Period('2018-11', 'M')
rows = []
for a in R.A_LEVELS:
    for b in R.B_LEVELS:
        for c in R.C_LEVELS:
            for sh in R.SHIFTS:
                sel = R.make_selector(Z[a], P, U, b, c)

                def rec(ctx, sel=sel):
                    out = sel(ctx)
                    m = pd.Period(ctx.month, 'M')
                    if M0 <= m <= M1:
                        valid = int(not (len(out['targets']) == 0 and len(out['keep']) == P.N))
                        rows.append(dict(month=str(m), shift=int(ctx.shift), k=int(ctx.k), sig_date=str(ctx.date.date()), A=a, B=b, C=c, valid=valid,
                                         n_buy=len(out['targets']) if valid else 0,
                                         buy=' '.join(str(P.COLS[j]) for j in out['targets']) if valid else '',
                                         hold20=' '.join(str(P.COLS[j]) for j in out['keep']) if valid else ''))
                    return out
                T._signal(P, U, RT, sh, rec)
df = pd.DataFrame(rows).sort_values(['month', 'shift', 'A', 'B', 'C'], key=lambda s: s.map({'C3': 0, 'C2': 1, 'C1': 2}) if s.name == 'C' else s, kind='stable')
od = R.WORK / 'lists'; od.mkdir(parents=True, exist_ok=True)
f = od / f'lists_{DIV}_B2.csv.gz'
with gzip.GzipFile(f, 'wb', mtime=0) as g:
    g.write(df.to_csv(index=False).encode('utf-8'))
h = R.sha(f)
(od / f'lists_{DIV}_B2.csv.gz.sha256').write_text(f'{h}  {f.name}\n')
print(json.dumps(dict(div=DIV, file=str(f), sha256=h, rows=len(df), months=[df['month'].min(), df['month'].max()], exright_info=R._LOADED.get('exright_info'),
                      CODE_sha256=R.provenance()['CODE_sha256'], DEPS_sha256=R.provenance()['DEPS_sha256']), ensure_ascii=False))
