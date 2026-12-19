import subprocess, sys, os, shutil, json
T = sys.argv[1]; MR = T + '/mr/agents/s158_monitor'
SRC = open(T + '/s158_monitor.py', encoding='utf-8').read()
MUT = [
 ('M00 baseline（不改）', None, None),
 ('M01 視窗 36→35', "WINDOW = 36\n", "WINDOW = 35\n"),
 ('M02 黃線 M2 改為四捨五入 0.0366', "'M2': 0.0365708487380747", "'M2': 0.0366"),
 ('M03 紅線 M3 0.5→0.45', "RED = {'M1': 0.0, 'M2': 0.0, 'M3': 0.5}", "RED = {'M1': 0.0, 'M2': 0.0, 'M3': 0.45}"),
 ('M04 黃線比較 ≤→<', "if v <= YELLOW[name]:", "if v < YELLOW[name]:"),
 ('M05 紅線比較 ≤→<', "if v <= RED[name]:", "if v < RED[name]:"),
 ('M06 同值排名 average→ordinal', "return float(np.corrcoef(rankdata(a, method='average'), rankdata(b, method='average'))[0, 1])", "return float(np.corrcoef(rankdata(a, method='ordinal'), rankdata(b, method='ordinal'))[0, 1])"),
 ('M07 同值排名 average→min', "return float(np.corrcoef(rankdata(a, method='average'), rankdata(b, method='average'))[0, 1])", "return float(np.corrcoef(rankdata(a, method='min'), rankdata(b, method='min'))[0, 1])"),
 ('M08 M1 標準差 ddof 1→0', "x.std(ddof=1)", "x.std(ddof=0)"),
 ('M09 M3 F1>0 改 ≥0', "float((f1 > 0).mean())", "float((f1 >= 0).mean())"),
 ('M10 F1 分位 20%→25%', "np.quantile(s, 0.2), np.quantile(s, 0.8)", "np.quantile(s, 0.25), np.quantile(s, 0.75)"),
 ('M11 視窗錯一格（不含當月）', "w = seq[-WINDOW:]", "w = seq[-WINDOW - 1:-1] if len(seq) > WINDOW else seq[-WINDOW:]"),
 ('M12 冪等失效（同月相同也追加）', "if value_part(old) == value_part(new):\n            return 'identical'", "if False:\n            return 'identical'"),
 ('M13 允許跳月', "if pd.Period(m, 'M') != pd.Period(last, 'M') + 1:", "if pd.Period(m, 'M') <= pd.Period(last, 'M'):"),
 ('M14 報告句加行動字', "觸及{v}' for k, v", "觸及{v}，宜減碼' for k, v"),
 ('M15 資料不足月改為跳過（視窗不標資料不足）', "seq = [r for r in rows_upto if r['status'] != '非有效月'] + ([new] if new['status'] != '非有效月' else [])", "seq = [r for r in rows_upto if r['status'] == '正常'] + ([new] if new['status'] == '正常' else [])"),
 ('M16 營收到齊門檻 0.9→0.4', "REV_MIN_RATIO = 0.90", "REV_MIN_RATIO = 0.40"),
 ('M17 訊號日 searchsorted left→right', "i = int(np.searchsorted(days.values, np.datetime64(d10), side='left'))", "i = int(np.searchsorted(days.values, np.datetime64(d10), side='right'))"),
 ('M18 有效月門檻 MIN_N 50→60', "MIN_N = 50;", "MIN_N = 60;"),
 ('M19 拿掉金控保險 15 日遮罩', "s = cslib.ins15_mask_row(P, m, k, zrow)", "s = zrow"),
 ('M20 前推 kind：> 改 ≥', "('前推' if sd > pd.Timestamp(golive) else '歷史')", "('前推' if sd >= pd.Timestamp(golive) else '歷史')"),
 ('M21 黃線 M1 小改 2.1433638898848706→2.15', "'M1': 2.1433638898848706", "'M1': 2.15"),
 ('M22 資料不足舊列可被「資料不足」新列覆蓋追加', "if old['status'] == INSUFF and new['status'] != INSUFF:", "if old['status'] == INSUFF:"),
 ('M23 寫入前段位元組檢查拿掉', "assert path.read_bytes()[:len(before)] == before", "pass"),
 ('M24 黃線 M3 0.75→0.76', "YELLOW = {'M1': 2.1433638898848706, 'M2': 0.0365708487380747, 'M3': 0.75}", "YELLOW = {'M1': 2.1433638898848706, 'M2': 0.0365708487380747, 'M3': 0.76}"),
]
res = []
for name, a, b in MUT:
    s = SRC
    if a is not None:
        n = s.count(a); assert n == 1, (name, n); s = s.replace(a, b)
    open(MR + '/s158_monitor.py', 'w', encoding='utf-8').write(s)
    shutil.copy(T + '/test_s158_monitor.py', MR + '/test_s158_monitor.py')
    env = dict(os.environ, TMPDIR=T + '/tmpd'); os.makedirs(T + '/tmpd', exist_ok=True)
    p = subprocess.run([sys.executable, '-I', '-B', MR + '/test_s158_monitor.py'], capture_output=True, text=True, env=env, cwd=T)
    fails = [l.split(' ')[0] for l in p.stderr.splitlines() if l.endswith('... FAIL') or l.endswith('... ERROR')]
    last = [l for l in p.stderr.splitlines() if l.startswith('Ran') or l.startswith('OK') or l.startswith('FAILED')]
    res.append(dict(mut=name, caught=p.returncode != 0, failed=fails, summary=last))
    print(name, 'CAUGHT' if p.returncode else 'SURVIVED', fails, last, flush=True)
json.dump(res, open(T + '/mut_results.json', 'w'), ensure_ascii=False, indent=1)
