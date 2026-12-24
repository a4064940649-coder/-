#!/usr/bin/env python3
"""資料組 D-385 ③、D-397 ①：KY 股示警（不影響選股；只讀、不連網、不寫網站與名單資料夾）。設計：agents/data_ops/KY_ALERT_DESIGN.md。
稽核部裁示（D-397 ①）：可算分數的家數只看上市（上櫃另列參考、不示警）；名單示警看 top20＋f1；營收「有值」＝大於 0；
任何輸入讀不到一律報「檢查失敗」（結束碼 1），不可當成無示警。

檢查：
  (a) 當月名單（lists/<月>.json 的 top20 與 f1）出現 KY 代號 → 示警。
  (b) 照名單程式 make_list.py 的營收合併方式（基底 tw_revenue.csv ＋ 上游倉庫 data/mops/revenue_hist/<月>_twse.csv 補基底沒有的月份，
      只取四碼代號、營收 > 0），逐行照 make_list.Data.surge_table 的分數公式算「最新營收月 SURGE 有值」的 KY 上市家數；> 0 → 示警。
      上櫃（只有基底檔有上櫃列）另算一個參考數，不示警。
  (b′) 離分數有值最近的 KY 上市 5 家（最新營收月往回連續 > 0 的月數），只報不示警。
  (c) make_list.py 或基底營收檔的 sha256 與登記值不同 → 示警「請重核本檢查／請跑 ky_rev_census 並登記」。
KY 判定（同 build_rev_union.py、DATAVER-REV-U1 第 6 條 (6)）：任一名稱含「KY」，或以「F-」「F*」開頭。名稱來源：基底營收檔、補充月檔、
  官方終止上市清單、名單 json。
用法：python3 -I -B ky_alert_check.py <今天 YYYY-MM-DD> <名單 json> <輸出 json> [--repo 上游倉庫 ...] [--rev-csv 基底營收檔] [--log log.csv]
結束碼：0 無示警；10 有示警；1 檢查失敗（讀不到檔、git 失敗、格式不符）。
"""
import sys, os, re, io, json, csv, hashlib, subprocess, argparse
RS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MAKE_LIST = os.path.join(RS, 'agents', 's18_live_list', 'live_surge', 'make_list.py')
MAKE_LIST_SHA = 'f92d7503a86e64502ea680f2b09ed0b3136635745b6cc2b514b3d4fd94720d88'
REV_DEFAULT = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
REV_N0_SHA = '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'   # DATAVER-REV-N0（帳本序 390）
DELIST = os.path.join(RS, 'raw', 'official', 'twse_openapi_delist', '20261223', 'suspendListing.json')
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')

class CheckFailed(Exception):
    pass

def fsha(p):
    try:
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
        return h.hexdigest()
    except OSError as e:
        raise CheckFailed(f'讀不到 {p}：{e}')

def is_ky_name(s):
    s = str(s or '').strip().upper()
    return ('KY' in s) or s.startswith('F-') or s.startswith('F*')

def git(repo, *a):
    r = subprocess.run(['git', '--no-optional-locks', '-C', repo, *a], capture_output=True, env=ENV)
    if r.returncode != 0:
        raise CheckFailed(f'git {" ".join(a[:2])} 失敗（{repo}）：' + r.stderr.decode('utf-8', 'replace')[:200].replace('\n', ' ').strip())
    return r.stdout

def supplements(repos, base_max):
    """同 make_list.surge_table：各倉庫 data/mops/revenue_hist/<YYYY-MM>_twse.csv，月份 > 基底最後月；同月份後面的倉庫覆蓋前面的。"""
    sup = {}
    for rp in repos:
        out = git(rp, 'ls-tree', 'HEAD', 'data/mops/revenue_hist/').decode('utf-8')
        for line in out.splitlines():
            meta, path = line.split('\t', 1); sha = meta.split()[2]
            m = re.match(r'^(\d{4}-\d{2})_twse\.csv$', path.split('/')[-1])
            if m and m.group(1) > base_max:
                sup[m.group(1)] = (rp, sha, path)
    return sup

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('today'); ap.add_argument('list_json'); ap.add_argument('out')
    ap.add_argument('--repo', action='append', default=[]); ap.add_argument('--rev-csv', default=REV_DEFAULT)
    ap.add_argument('--log', default=os.path.join(RS, 'agents', 'data_ops', 'ky_alert_log.csv'))
    o = ap.parse_args(argv)
    res = dict(today=o.today, list_json=o.list_json, alerts=[], result=None)
    try:
        import numpy as np, pandas as pd
        # (c) 雜湊
        res['make_list_sha256'] = fsha(MAKE_LIST); res['rev_csv'] = o.rev_csv; res['rev_csv_sha256'] = fsha(o.rev_csv)
        if res['make_list_sha256'] != MAKE_LIST_SHA: res['alerts'].append('名單程式 make_list.py 已變（雜湊不同），請重核本檢查')
        if res['rev_csv_sha256'] != REV_N0_SHA: res['alerts'].append('基底營收檔已變（不是 DATAVER-REV-N0），請跑 ky_rev_census.py 並登記含不含 KY')
        # 名稱 → KY 代號
        try:
            r = pd.read_csv(o.rev_csv, dtype={'code': str}, parse_dates=['month'])
        except Exception as e:
            raise CheckFailed(f'讀不到基底營收檔：{e}')
        for c in ('month', 'market', 'code', 'name', 'revenue_k_twd'):
            if c not in r.columns: raise CheckFailed(f'基底營收檔缺欄位 {c}')
        names = {}
        def add_name(c, n):
            names.setdefault(str(c).strip(), set()).add(str(n or ''))
        for c, n in zip(r['code'], r['name']): add_name(c, n)
        try:
            for x in json.load(open(DELIST, encoding='utf-8')): add_name(x['Code'], x['Company'])
        except Exception as e:
            raise CheckFailed(f'讀不到官方終止上市清單：{e}')
        try:
            L = json.load(open(o.list_json, encoding='utf-8'))
        except Exception as e:
            raise CheckFailed(f'讀不到名單 json：{e}')
        for k in ('top20', 'f1'):
            if k not in L: raise CheckFailed(f'名單 json 缺 {k}')
        for row in L['top20'] + L['f1']: add_name(row.get('code'), row.get('name'))
        base_max = r['month'].max().strftime('%Y-%m')
        res['rev_csv_last_month'] = base_max
        # 補充月份（同 make_list）
        if not o.repo: raise CheckFailed('沒有給 --repo（名單程式補新月份用的上游倉庫），無法照名單程式的營收來源檢查')
        sup = supplements(o.repo, base_max); res['supplement_months'] = sorted(sup)
        parts = [r]
        for mon in sorted(sup):
            rp, sha, path = sup[mon]
            b = git(rp, 'cat-file', 'blob', sha)
            s = pd.read_csv(io.BytesIO(b), dtype={'stock_id': str})
            if 'stock_id' not in s.columns or '當月營收' not in s.columns: raise CheckFailed(f'補充月檔格式不符：{path}')
            s = s[s['stock_id'].str.fullmatch(r'[1-9]\d{3}')]
            for c, n in zip(s['stock_id'], s.get('name', [''] * len(s))): add_name(c, n)
            parts.append(pd.DataFrame(dict(month=pd.Timestamp(mon + '-01'), market='sii', code=s['stock_id'].to_numpy(),
                                           name=s.get('name', pd.Series([''] * len(s))).to_numpy(), revenue_k_twd=pd.to_numeric(s['當月營收'], errors='coerce').to_numpy())))
        R = pd.concat(parts, ignore_index=True)
        KY = {c for c, ns in names.items() if any(is_ky_name(n) for n in ns)}
        res['ky_codes_known'] = len(KY)
        # (a) 名單
        hits = [dict(block=k, rank=row.get('rank') or row.get('名次'), code=str(row.get('code')), name=row.get('name')) for k in ('top20', 'f1')
                for row in L[k] if str(row.get('code')) in KY or is_ky_name(row.get('name'))]
        res['a_list_hits'] = hits
        if hits: res['alerts'].append(f'名單（top20＋f1）出現 KY：{len(hits)} 筆')
        # (b) 分數公式（逐行同 make_list.surge_table／s2lib.rev_tables；營收 > 0 才算有值）
        R['pri'] = (R['market'] != 'sii').astype(int)
        R = R.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
        P0, P1 = pd.Period(R["month"].min(), "M"), pd.Period(R["month"].max(), "M")      # 全檔的月份範圍（同 make_list：最新月＝全檔最新月）
        def score_last(df):
            Rv = df.pivot(index="month", columns="code", values="revenue_k_twd").sort_index()
            Rv.index = pd.PeriodIndex(Rv.index, freq="M")
            Rv = Rv.reindex(pd.period_range(P0, P1, freq="M"))
            Rv = Rv.where(Rv > 0)
            D = Rv - Rv.shift(12)
            D[(D.index.year == 2013)] = np.nan
            mu = D.shift(1).rolling(24, min_periods=24).mean(); sd = D.shift(1).rolling(24, min_periods=24).std(ddof=1)
            S = ((D - mu) / sd.where(sd > 0)).replace([np.inf, -np.inf], np.nan)
            return Rv, S
        Rv, S = score_last(R[R['code'].isin(KY)]) if len(R[R['code'].isin(KY)]) else (None, None)
        last = str(R['month'].max().strftime('%Y-%m')); res['latest_rev_month'] = last
        sii_last = set(R.loc[(R['month'] == R['month'].max()) & (R['market'] == 'sii'), 'code'])
        if S is not None and len(S):
            srow = S.iloc[-1]; ok = [c for c in srow.index if np.isfinite(srow[c])]
            mk_of = R[R['code'].isin(KY)].sort_values('month').groupby('code')['market'].last().to_dict()
            b_sii = sorted(c for c in ok if mk_of.get(c) == 'sii'); b_otc = sorted(c for c in ok if mk_of.get(c) != 'sii')
            # (b′) 連續 > 0 的月數（從最新月往回）
            run = {}
            for c in Rv.columns:
                v = Rv[c].to_numpy()[::-1]; n = 0
                for x in v:
                    if np.isfinite(x): n += 1
                    else: break
                run[c] = n
            nxt = sorted(((37 - run[c], c) for c in Rv.columns if c not in ok and mk_of.get(c) == 'sii'))[:5]
        else:
            b_sii, b_otc, nxt = [], [], []
        res['b_score_ky_sii'] = b_sii; res['b_score_ky_otc_reference'] = b_otc
        res['b_next5_sii_months_short'] = [dict(code=c, months_short=max(n, 0)) for n, c in nxt]
        if b_sii: res['alerts'].append(f'可算分數的 KY 上市股 {len(b_sii)} 家（營收月 {last}）')
        res['result'] = 'ALERT' if res['alerts'] else 'OK'
        rc = 10 if res['alerts'] else 0
    except CheckFailed as e:
        res['result'] = '檢查失敗'; res['error'] = str(e); rc = 1
    except Exception as e:
        res['result'] = '檢查失敗'; res['error'] = f'{type(e).__name__}: {e}'[:400]; rc = 1
    json.dump(res, open(o.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    try:
        new = not os.path.exists(o.log)
        with open(o.log, 'a', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            if new: w.writerow(['today', 'list_json', 'a_hits', 'b_sii', 'b_otc_ref', 'latest_rev_month', 'result', 'alerts_or_error'])
            w.writerow([o.today, os.path.basename(o.list_json), len(res.get('a_list_hits', [])), len(res.get('b_score_ky_sii', [])),
                        len(res.get('b_score_ky_otc_reference', [])), res.get('latest_rev_month', ''), res['result'],
                        '；'.join(res['alerts']) if res['result'] != '檢查失敗' else res.get('error', '')])
    except OSError as e:
        print(f'紀錄檔寫不進去：{e}'); rc = 1
    print(f"KY 示警：{res['result']}　" + ('；'.join(res['alerts']) if res['alerts'] else res.get('error', '無')))
    return rc

if __name__ == '__main__':
    sys.exit(main())
