"""MON 複核 D-184：對 D-183 修正版（f1e37d55）做變異測試。鏡像目錄自動建立（符號連結到研究根目錄的資料與 18 個引擎目錄；
s158_monitor 目錄是複本），每個變異改壞鏡像裡的一個檔、跑完整測試（含重測試）。
用法：S158_CACHE_DIR=<已驗過的快取> python3 -I -B mutate_v2.py <暫存目錄> [變異代號前綴…]"""
import subprocess, sys, os, shutil, json
from pathlib import Path

RS = Path('/home/user/-/research/tw_stock_selection')
SRC = RS / 'agents' / 's158_monitor'
T = Path(sys.argv[1]); ONLY = sys.argv[2:]
MRR = T / 'mr'; MR = MRR / 'agents' / 's158_monitor'
ENGINE = ['o_ext_canslim_xs', 'r55_replicate_s55', 's10_exit_details', 's17_surge_definition_family', 's1_shortterm_leaderboard',
          's20_persistent_growth', 's2_surge_strict_details', 's3_winners_momentum', 's47_allocation_family', 's4_e3_purity', 's5_core_satellite',
          's6_satellite_sizing', 's71_ifrs_bridge_oos', 's75_continuous_2008_2026', 's7_locked_base', 's8_drawdown_cap', 's9_signal_timing',
          's156_revenue_momentum_eras', 's154_long_horizon', 'rep_s158']
COPY = ['s158_monitor.py', 'test_s158_monitor.py', 'build_cache.py', 'build_revenue.py', 'revenue_versions.tsv', 'GOLIVE_DATE', 'GOLIVE.txt',
        'monitor_log.csv', 'history_check.json', 'code.sha256']

if not MR.exists():
    (MRR / 'agents').mkdir(parents=True)
    for p in RS.iterdir():
        if p.name != 'agents':
            os.symlink(p, MRR / p.name)
    for e in ENGINE:
        os.symlink(RS / 'agents' / e, MRR / 'agents' / e)
    MR.mkdir()
    shutil.copytree(SRC / 'inputs', MR / 'inputs')

P = 's158_monitor.py'; BR = 'build_revenue.py'; BC = 'build_cache.py'
MUT = [
 ('M00 baseline（不改）', None, None, None),
 ('M01 視窗 36→35', P, "WINDOW = 36\n", "WINDOW = 35\n"),
 ('M02 黃線 M2 0.0366', P, "'M2': 0.0365708487380747", "'M2': 0.0366"),
 ('M03 紅線 M3 0.5→0.45', P, "RED = {'M1': 0.0, 'M2': 0.0, 'M3': 0.5}", "RED = {'M1': 0.0, 'M2': 0.0, 'M3': 0.45}"),
 ('M04 黃線 ≤→<', P, "if v <= YELLOW[name]:", "if v < YELLOW[name]:"),
 ('M05 紅線 ≤→<', P, "if v <= RED[name]:", "if v < RED[name]:"),
 ('M06 同值排名 ordinal', P, "return float(np.corrcoef(rankdata(a, method='average'), rankdata(b, method='average'))[0, 1])", "return float(np.corrcoef(rankdata(a, method='ordinal'), rankdata(b, method='ordinal'))[0, 1])"),
 ('M08 M1 ddof 0', P, "x.std(ddof=1)", "x.std(ddof=0)"),
 ('M09 M3 F1>0 改 ≥0', P, "float((f1 > 0).mean())", "float((f1 >= 0).mean())"),
 ('M11 視窗錯一格', P, "w = seq[-WINDOW:]", "w = seq[-WINDOW - 1:-1] if len(seq) > WINDOW else seq[-WINDOW:]"),
 ('M12 冪等失效', P, "if value_part(old) == value_part(new):\n            return 'identical'", "if False:\n            return 'identical'"),
 ('M13 允許跳月', P, "if pd.Period(m, 'M') != pd.Period(last, 'M') + 1:", "if pd.Period(m, 'M') <= pd.Period(last, 'M'):"),
 ('M16 營收到齊門檻 0.4', P, "REV_MIN_RATIO = 0.90", "REV_MIN_RATIO = 0.40"),
 ('M18 MIN_N 50→60（新寫法 enough_names）', P, "return n >= MIN_N", "return n >= 60"),
 ('M19 拿掉金控保險 15 日遮罩', P, "s = cslib.ins15_mask_row(P, m, k, zrow)", "s = zrow"),
 ('M20 kind：> 改 ≥（kind_for）', P, "return '前推' if pd.Timestamp(sig_date) > pd.Timestamp(golive) else '歷史'", "return '前推' if pd.Timestamp(sig_date) >= pd.Timestamp(golive) else '歷史'"),
 ('M22 資料不足舊列被資料不足新列追加', P, "if old['status'] == INSUFF and new['status'] != INSUFF:", "if old['status'] == INSUFF:"),
 ('M23 寫入後前段檢查拿掉（check_prefix）', P, "    if after[:len(before)] != before:\n        raise Refuse(", "    if False:\n        raise Refuse("),
 # ---- 新程式（D-183 修正）的變異
 ('N01 m-1 補算不核對當月值', P, "            and all(old[k] == new[k] for k in CORE_FIELDS))", "            and True)"),
 ('N02 m-1 待補清單永遠空', P, "            if new['M1'] not in ('', INSUFF):\n                out.append", "            if False:\n                out.append"),
 ('N03 B-3 正式路徑判定失效（永遠非正式）', P, "    return Path(log).resolve() == LOG.resolve()", "    return False"),
 ('N04 B-3 UNSET 當成很早的日期', P, "    if v == 'UNSET':\n        return None", "    if v == 'UNSET':\n        return pd.Timestamp('2000-01-01')"),
 ('N05 m-2 日K未到改回寫資料不足', P, "    if dl < he:                                                              # m-2", "    if False:                                                              # m-2"),
 ('N06 m-4 歷史月不比對直接 identical', P, "    if value_part(old) != value_part(new):\n        diff", "    if False:\n        diff"),
 ('N07 m-6 資料不足 report_line 空白', P, "        new['report_line'] = insuff_line(new['rev_month'], new['sig_date'], bad)", "        new['report_line'] = ''"),
 ('N08 m-7 check 輸出覆寫不同內容', P, "        if out.read_text(encoding='utf-8') != txt:", "        if False:"),
 ('N09 B-2 KY 只排 -KY 結尾', BR, "EXCLUDE_NAME = r'KY|-DR$'", "EXCLUDE_NAME = r'-KY$|-DR$'"),
 ('N10 B-2 不排 DR', BR, "EXCLUDE_NAME = r'KY|-DR$'", "EXCLUDE_NAME = r'KY'"),
 ('N11 B-2 差異只算缺漏不算改值', BR, "    same = (m['_merge'] == 'both').to_numpy() & ((va == vb) | (np.isnan(va) & np.isnan(vb)))", "    same = (m['_merge'] == 'both').to_numpy()"),
 ('N12 B-1 快取 sha 不符照樣重建覆寫', BC, "    if present and any(not ok for f, (g, ok) in v.items() if g is not None):", "    if False:"),
 ('N13 B-2 營收檔登記 sha 不符照用', BR, "    if got != r['sha256']:", "    if False:"),
]
res = []
for name, f, a, b in MUT:
    if ONLY and not any(name.startswith(o) for o in ONLY):
        continue
    for c in COPY:
        shutil.copy2(SRC / c, MR / c)
    if (T / 'mirror_log.csv').exists():          # 鏡像裡引擎程式庫的清單名稱不同（符號連結解析到真路徑），data_sha 會不同；
        shutil.copy2(T / 'mirror_log.csv', MR / 'monitor_log.csv')   # 用鏡像自己 --history 產的紀錄檔當「正式紀錄檔」（數值欄已核對與正式檔相同）
    if f is not None:
        s = (SRC / f).read_text(encoding='utf-8'); n = s.count(a)
        if n != 1:
            res.append(dict(mut=name, caught=None, note=f'錨點出現 {n} 次，沒跑')); print(name, 'ANCHOR', n, flush=True); continue
        (MR / f).write_text(s.replace(a, b), encoding='utf-8')
    env = dict(os.environ, TMPDIR=str(T / 'tmpd'), S158_WORK_DIR=str(T / 'tmpd' / 'work')); (T / 'tmpd').mkdir(exist_ok=True)
    p = subprocess.run([sys.executable, '-I', '-B', str(MR / 'test_s158_monitor.py'), '-v'], capture_output=True, text=True, env=env, cwd=str(T))
    fails = [l.split(' ')[0] for l in p.stderr.splitlines() if l.endswith('... FAIL') or l.endswith('... ERROR')]
    last = [l for l in p.stderr.splitlines() if l.startswith('Ran') or l.startswith('OK') or l.startswith('FAILED')]
    res.append(dict(mut=name, caught=p.returncode != 0, failed=fails, summary=last))
    print(name, 'CAUGHT' if p.returncode else 'SURVIVED', fails, last, flush=True)
json.dump(res, open(T / 'mut_results_v2.json', 'w'), ensure_ascii=False, indent=1)
