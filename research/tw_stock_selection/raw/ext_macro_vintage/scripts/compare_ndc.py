# 國發會燈號：月刊初值 vs 本機 ndc6099（2026-11-26 版）修正值。用法：python3 -I -B scripts/compare_ndc.py <research/tw_stock_selection>
import sys, os, csv, gzip, json
R = sys.argv[1]; V = os.path.join(R, 'raw/ext_macro_vintage')
rev = {}
with gzip.open(os.path.join(R, 'raw/ext_macro/ndc/6099_景氣指標及燈號/ndc6099_signal_indexes.csv.gz'), 'rt', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        try: rev['%s-%s' % (r['Date'][:4], r['Date'][4:6])] = (int(r['景氣對策信號綜合分數']), r['景氣對策信號'])
        except ValueError: pass
out = []
for r in csv.DictReader(open(os.path.join(V, 'ndc_signal_vintage.csv'), encoding='utf-8')):
    dm = r['data_month']; s0 = int(r['score']); s1, l1 = rev.get(dm, (None, ''))
    out.append(dict(data_month=dm, release_date=r['release_date'], score_init=s0, light_init=r['light'], score_rev=s1, light_rev=l1,
                    d_score=None if s1 is None else s0 - s1, light_changed=None if s1 is None else int(r['light'].replace('燈', '') != l1)))
with open(os.path.join(V, 'ndc_init_vs_revised.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
d = [o['d_score'] for o in out if o['d_score'] is not None]
S = dict(n=len(d), n_diff=sum(x != 0 for x in d), mean=sum(d) / len(d), min=min(d), max=max(d),
         light_changes=[(o['data_month'], o['light_init'], o['light_rev']) for o in out if o['light_changed']],
         diffs=[(o['data_month'], o['score_init'], o['score_rev']) for o in out if o['d_score']])
json.dump(S, open(os.path.join(V, 'compare_ndc_out.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(S, ensure_ascii=False))
