# NEW-08 第一階段：重複性查核＋燈號資料 PIT 檢查（不算任何策略報酬、不讀任何價格）
# 執行：python3 -I -B phase1_dupcheck.py <research/tw_stock_selection 絕對路徑> | tee -a run_log.txt
import sys, os, re, json, gzip, csv, hashlib, datetime
root = sys.argv[1]
ag = os.path.join(root, 'agents')
pat = re.compile(r'lowvol|low_vol|低波動|低波|minvar|min_var|最小變異|betting_against_beta|低\s?β|low.?beta|防禦|defensive|TVOL60|IVOL', re.I)
hits = {}
for d in sorted(os.listdir(ag)):
    if d in ('new07', 'new08'):
        continue  # NEW-07 進行中不碰；本題自身不計
    p = os.path.join(ag, d)
    if not os.path.isdir(p):
        continue
    n = 0; files = []
    for dp, dn, fn in os.walk(p):
        for f in fn:
            if not f.endswith(('.txt', '.md', '.py', '.json')):
                continue
            fp = os.path.join(dp, f)
            try:
                if os.path.getsize(fp) > 5_000_000:
                    continue
                s = open(fp, encoding='utf-8', errors='ignore').read()
            except Exception:
                continue
            k = len(pat.findall(s))
            if k:
                n += k; files.append(os.path.relpath(fp, ag))
    if n:
        hits[d] = {'n_matches': n, 'files': files[:6]}
print('關鍵字命中資料夾數', len(hits))
for d, v in sorted(hits.items(), key=lambda x: -x[1]['n_matches'])[:30]:
    print(f'  {d}: {v["n_matches"]}')
# 燈號資料
nd = os.path.join(root, 'raw/ext_macro/ndc/6099_景氣指標及燈號/ndc6099_signal_indexes.csv.gz')
rows = list(csv.DictReader(gzip.open(nd, 'rt', encoding='utf-8')))
vint = sorted(set(r['vintage'] for r in rows))
sig = [r for r in rows if r['景氣對策信號'] not in ('-', '')]
pr = os.path.join(root, 'raw/ext_macro/ndc/27543_最新景氣概況新聞稿/download.csv.gz')
prow = list(csv.reader(gzip.open(pr, 'rt', encoding='utf-8')))[1:]
pdates = sorted(r[2] for r in prow)
score_in_title = sum(1 for r in prow if re.search(r'\d+\s*分|紅燈|綠燈|藍燈|黃', r[3]))
ndc = {
    'file': nd, 'sha256': hashlib.sha256(open(nd, 'rb').read()).hexdigest(),
    'rows': len(rows), 'vintages': vint, 'signal_first': sig[0]['Date'], 'signal_last': sig[-1]['Date'], 'signal_n': len(sig),
    'press_release_n': len(prow), 'press_release_first': pdates[0], 'press_release_last': pdates[-1],
    'press_titles_with_score_or_color': score_in_title,
}
print(json.dumps(ndc, ensure_ascii=False, indent=1))
out = {'run_utc': datetime.datetime.utcnow().isoformat(timespec='seconds'), 'keyword_hits': hits, 'ndc': ndc}
json.dump(out, open(os.path.join(ag, 'new08', 'phase1_dupcheck.json'), 'w'), ensure_ascii=False, indent=1)
print('寫出 phase1_dupcheck.json')
