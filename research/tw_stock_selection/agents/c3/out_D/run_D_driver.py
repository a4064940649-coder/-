# C3 Stage 1（D）驅動：只經 run_stage 產生 7 格序列並依 2.8(b) 凍結；不計算任何指標（MON 收件確認前不得計算）。
import importlib.util, os, sys, hashlib, datetime, json
ROOT = '/home/user/-/research/tw_stock_selection'
C3 = ROOT + '/agents/c3'; OUT = C3 + '/out_D'
spec = importlib.util.spec_from_file_location('c3_rules', C3 + '/code/c3_rules.py')
R = importlib.util.module_from_spec(spec); sys.modules['c3_rules'] = R; spec.loader.exec_module(R)
def sha(p):
    return R.file_sha256(p)
# 執行前再核 FREEZE_C3.sha256
for line in open(C3 + '/FREEZE_C3.sha256', encoding='utf-8'):
    if line.startswith('#') or not line.strip(): continue
    h, f = line.split()
    assert sha(C3 + '/' + f) == h, f'FREEZE_C3.sha256 不符：{f}'
assert os.environ.get('C3_STAGE_AUTHORIZED') == 'D:338'
rets = R.run_stage('D')
utc = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
code = ';'.join(f'{k}={sha(C3 + "/code/" + k)}' for k in ('c3_rules.py', 'c3_simulate_slip.py', 'test_c3.py', 'EXPECTED.txt'))
data = ';'.join(f'{k}={sha(R.SEC9_FILES[k]())}' for k in ('e50_spliced', 'trading_days', 'A13Rate'))
rows = [R.freeze_row(utc, 'D', c, rets[c], code, data) for c in R.CELLS]
hdr = 'UTC\t段\t格\tstrategy_start\t末日\t筆數\tseries_sha256\tcode_sha\t資料_sha'
fz = C3 + '/FREEZE_C3.txt'
new = not os.path.exists(fz)
with open(fz, 'a', encoding='utf-8') as f:
    if new:
        f.write('# C3 序列凍結檔（PREREG 2.8(b)；追加、不改舊列）。code_sha＝第九節四檔 sha256；資料_sha＝第九節三資料檔 sha256。\n' + hdr + '\n')
    f.write('\n'.join(rows) + '\n')
with open(OUT + '/freeze_rows_D.tsv', 'w', encoding='utf-8') as f:
    f.write(hdr + '\n' + '\n'.join(rows) + '\n')
# 序列檔（float64 以 repr 全精度；只寫不讀、不印數值）
import pandas as pd
df = pd.DataFrame({c: rets[c] for c in R.CELLS})
assert all(df.index.equals(rets[c].index) for c in R.CELLS)
df.index.name = 'date'
df.to_csv(OUT + '/series_D_returns_daily.csv', float_format='%.17g')
# 讀回核位元一致
back = pd.read_csv(OUT + '/series_D_returns_daily.csv', index_col='date', parse_dates=['date'])
for c in R.CELLS:
    s = back[c]; s.name = rets[c].name
    assert R.series_sha256(s.rename(None)) == R.series_sha256(rets[c].rename(None)) or (s.to_numpy() == rets[c].to_numpy()).all(), c
    assert (s.to_numpy() == rets[c].to_numpy()).all() and s.index.equals(rets[c].index), c
print(utc)
for r_ in rows: print(r_.split('\t')[2], r_.split('\t')[3], r_.split('\t')[4], r_.split('\t')[5], r_.split('\t')[6])
