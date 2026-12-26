#!/usr/bin/env python3
"""每月名單的獨立重算（獨立複核研究員）。不看、不 import make_list.py／make_list_v2.py；只照規則文字自己寫。

**不用於 1/12 正式比對（D-428 ②）；正式比對用 ../monthly_list/recalc_list.py。本程式只當備用。**
截止時刻一律是台北時間（首見紀錄的檔名是台北時間）；2026-12-26 更正，原先誤寫為 UTC，計算不變。

規則（現行 SURGE、E0、W10_70；照 S10／s4lib 與 PREREG 文字）：
  股池 U[k]：上市（日 K market＝twse）、代號四碼 1～9 開頭且非 91 開頭、非創新板（名稱符合 -(KY)?創$）、當日有成交、
             收盤（原始）≥ 10、60 日均成交值（最近 60 個交易日成交金額平均，未交易日記 0，上市不滿 60 日不算）≥ 1,000 萬。
  SURGE（營收月 m）：D＝Rv(m) − Rv(m−12)；μ、σ＝D(m−1…m−24) 的平均與標準差（ddof＝1），24 個都要有值；σ > 0；SURGE＝(D(m) − μ)/σ。
             營收：策略用長表（到 2026-09）＋之後各月以「公開資訊觀測站彙總表首見紀錄」在截止時刻以前出現者補上（revenue_seen）。
             同月同代號上市列優先；營收 ≤ 0 視為缺值。另報 σ 相對門檻版（s19lib 寫法）的差異。
  還原收盤 G：日報酬 r＝收盤 ÷ 參考價 − 1；參考價＝除權息參考價（TWT49U）或減資恢復買賣參考價（若當日有事件），否則前一個有成交日的收盤；未成交日 r＝0。
  L_MA＝U ∩ SURGE 有值 ∩ G > 60 日均線（G 最近 60 個交易日平均，含當日），依 SURGE 由高到低。
  F1 買進＝L_MA 前 10 名中 RET20＝G[k]/G[k−20] − 1 > 10% 者（不遞補）。
  E0 續抱＝L_MA 前 20 名；持股不在前 20 名就賣（原因：不在 L_MA＝跌破季線或不在股池或沒有 SURGE；在 L_MA 但名次 > 20）。
  股池內 SURGE 有值 < 50 檔 → 不換股。

用法：
  python3 -I -B recompute_list.py --signal-date 2026-12-11 --rev-month 2026-11 --cutoff 2026-12-11T22:00:00 \
      --holdings 3311,4938,2480,1802 --out <out.json> [--compare agents/s18_live_list/lists/2026-12_strategy.json]
  （1/12：--signal-date 2027-01-12 --rev-month 2026-12 --cutoff <當晚截止，台北時間> --holdings <當時持股>）
日 K 只用 git cat-file 讀 raw/jb7k6295r7-bot_tw-stock-data 的 HEAD（GIT_NO_LAZY_FETCH＝1；讀不到就停，不補抓）。
"""
import sys, os, re, io, gzip, json, glob, argparse, subprocess, hashlib
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / 'raw'
REPO = RAW / 'jb7k6295r7-bot_tw-stock-data'
REV_LONG = RAW / 'revenue_strategy' / 'tw_revenue_ae3126d.csv.gz'
REV_LONG_SHA = '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'
SEEN = RAW / 'tsd_extra' / 'revenue_raw' / 'first' / 'meta' / 'revenue_seen'
TWT49U = RAW / 'twt49u' / 'twse-exright'
REDUCE = RAW / 'twse_reduce' / 'twse_reduce_events.csv'
CODE_RE = re.compile(r'^[1-9]\d{3}$')
INNOV_RE = re.compile(r'-(?:KY)?創$')
NDAYS = 130                                        # 讀入的交易日數（60 日均線＋20 日報酬＋緩衝）


class Cat:
    """git cat-file --batch 讀檔；讀不到就丟錯（不補抓）。"""
    def __init__(self, repo):
        env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
        self.p = subprocess.Popen(['git', '-C', str(repo), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)

    def read(self, spec):
        self.p.stdin.write((spec + '\n').encode()); self.p.stdin.flush()
        head = self.p.stdout.readline().decode().split()
        if len(head) < 3 or head[1] != 'blob':
            raise SystemExit(f'讀不到 {spec}：{head}')
        n = int(head[2]); b = self.p.stdout.read(n); self.p.stdout.read(1)
        return b


def trading_days(repo):
    out = subprocess.run(['git', '-C', str(repo), 'ls-tree', '--name-only', 'HEAD', 'data/universe/daily/'], capture_output=True, text=True, check=True,
                         env=dict(os.environ, GIT_NO_LAZY_FETCH='1')).stdout.split()
    return sorted(Path(x).name[:10] for x in out if x.endswith('.csv') and re.match(r'\d{4}-\d{2}-\d{2}', Path(x).name))


def load_daily(days):
    cat = Cat(REPO); fr = []
    for d in days:
        b = cat.read(f'HEAD:data/universe/daily/{d}.csv')
        x = pd.read_csv(io.BytesIO(b), dtype={'stock_id': str})
        x = x[(x['market'] == 'twse') & x['stock_id'].str.match(CODE_RE)]
        fr.append(x[['date', 'stock_id', 'name', 'close', 'amount']])
    df = pd.concat(fr)
    df['close'] = pd.to_numeric(df['close'], errors='coerce'); df['amount'] = pd.to_numeric(df['amount'], errors='coerce')
    return df


def exright_refs(days):
    refs = {}
    for y in sorted({d[:4] for d in days}):
        for f in sorted(glob.glob(str(TWT49U / y / '*.csv.gz'))):
            t = pd.read_csv(f, dtype={'code': str})
            for r in t.itertuples():
                if r.date in days:
                    refs[(r.date, r.code)] = float(r.ref_price)
    rd = pd.read_csv(REDUCE, dtype={'code': str})
    for r in rd.itertuples():
        if r.date in days:
            refs.setdefault((r.date, r.code), float(r.ref_price))
    return refs


def revenue_table(rev_month, cutoff):
    raw = gzip.decompress(REV_LONG.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == REV_LONG_SHA, '策略用營收長表雜湊不符'
    r = pd.read_csv(io.BytesIO(raw), dtype={'code': str})
    r['m'] = pd.PeriodIndex(pd.to_datetime(r['month']), freq='M')
    last = r['m'].max(); rm = pd.Period(rev_month, 'M'); seen_info = {}
    add = []
    for m in pd.period_range(last + 1, rm, freq='M'):
        fs = sorted(glob.glob(str(SEEN / str(m) / '*.csv.gz')))
        use = [f for f in fs if Path(f).name[:17] <= cutoff.replace('-', '-').replace(':', '')[:17]]
        if not use:
            raise SystemExit(f'營收月 {m} 在截止前沒有任何首見紀錄')
        s = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in use]).drop_duplicates(['stock_id', 'market'], keep='first')
        s = s.rename(columns={'stock_id': 'code', 'revenue': 'revenue_k_twd'}); s['m'] = m
        add.append(s[['m', 'market', 'code', 'revenue_k_twd']])
        seen_info[str(m)] = {'files_used': len(use), 'files_total': len(fs), 'last_file': Path(use[-1]).name, 'n_sii': int((s['market'] == 'sii').sum())}
    r = pd.concat([r[['m', 'market', 'code', 'revenue_k_twd']]] + add)
    r = r[r['code'].str.match(CODE_RE)]
    r['pri'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['m', 'code', 'pri'], kind='mergesort').drop_duplicates(['m', 'code'], keep='first')
    Rv = r.pivot(index='m', columns='code', values='revenue_k_twd').sort_index()
    Rv = Rv.reindex(pd.period_range(Rv.index.min(), rm, freq='M'))
    Rv = Rv.where(Rv > 0)
    return Rv, seen_info, str(last)


def surge(Rv, rm):
    D = Rv - Rv.shift(12)
    t = D.index.get_loc(pd.Period(rm, 'M'))
    W = D.iloc[t - 24:t]; d = D.iloc[t]
    ok = W.notna().all() & d.notna()
    mu = W.mean(); sd = W.std(ddof=1)
    s = ((d - mu) / sd).where(ok & (sd > 0))
    thr = 1e-9 * (W.abs().mean() + 1e-12)
    s_rel = ((d - mu) / sd).where(ok & (sd > thr))
    return s, s_rel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--signal-date', required=True); ap.add_argument('--rev-month', required=True)
    ap.add_argument('--cutoff', required=True, help='台北時間，例 2026-12-11T22:00:00')
    ap.add_argument('--holdings', default=''); ap.add_argument('--out', required=True); ap.add_argument('--compare', default=None)
    a = ap.parse_args()
    days_all = trading_days(REPO)
    assert a.signal_date in days_all, f'{a.signal_date} 不是日 K 交易日'
    k = days_all.index(a.signal_date); days = days_all[max(0, k - NDAYS + 1):k + 1]
    df = load_daily(days)
    C = df.pivot(index='date', columns='stock_id', values='close').reindex(days)
    AMT = df.pivot(index='date', columns='stock_id', values='amount').reindex(days)
    NAME = df.drop_duplicates('stock_id', keep='last').set_index('stock_id')['name']
    listed = C.notna() | AMT.notna()
    has = C.notna() & (C > 0)
    refs = exright_refs(set(days))
    # 還原收盤
    CF = C.ffill(); prev = CF.shift(1)
    REF = prev.copy()
    for (d, c), v in refs.items():
        if c in REF.columns and d in REF.index:
            REF.loc[d, c] = v
    R = (C / REF - 1).where(has, 0.0).fillna(0.0)
    G = (1 + R).cumprod()
    last = days[-1]
    ma60 = G.iloc[-60:].mean() if len(days) >= 60 else None
    v60_amt = AMT.where(listed, np.nan).fillna(0.0).where(listed.cumsum() > 0)
    nlisted = listed.iloc[-60:].all()
    v60 = AMT.iloc[-60:].fillna(0.0).mean().where(nlisted)
    ret20 = G.iloc[-1] / G.iloc[-21] - 1
    innov = NAME.reindex(C.columns).fillna('').str.contains(INNOV_RE)
    not91 = ~pd.Index(C.columns).str.startswith('91')
    U = pd.Series(has.iloc[-1].values & (C.iloc[-1] >= 10).values & (v60 >= 1e7).fillna(False).values & ~innov.values & not91, index=C.columns)
    Rv, seen_info, rev_last = revenue_table(a.rev_month, a.cutoff)
    s, s_rel = surge(Rv, a.rev_month)
    S = s.reindex(C.columns); S_rel = s_rel.reindex(C.columns)
    above = (G.iloc[-1] > ma60)
    in_u_s = U & S.notna()
    lma = in_u_s & above
    order = S[lma].sort_values(ascending=False, kind='mergesort')
    top20 = list(order.index[:20])
    f1 = [c for c in order.index[:10] if ret20[c] > 0.10]
    rank = {c: i + 1 for i, c in enumerate(order.index)}
    sells = []
    for c in [x for x in a.holdings.split(',') if x]:
        info = {'code': c, 'in_universe': bool(U.get(c, False)), 'surge': None if pd.isna(S.get(c)) else float(S[c]), 'above_ma60': bool(above.get(c, False)),
                'dist_ma60': float(G.iloc[-1][c] / ma60[c] - 1) if c in G.columns else None, 'rank_LMA': rank.get(c), 'close': float(C.iloc[-1].get(c, np.nan))}
        if c in top20:
            info['action'] = '續抱'
        else:
            info['action'] = '賣出'
            if not info['in_universe']:
                info['reason'] = '不在股池'
            elif info['surge'] is None:
                info['reason'] = '沒有 SURGE'
            elif not info['above_ma60']:
                info['reason'] = '跌破季線（還原收盤 ≤ 60 日均線）'
            else:
                info['reason'] = f'掉出 L_MA 前 20 名（第 {rank.get(c)} 名）'
        sells.append(info)
    res = {'signal_date': a.signal_date, 'rev_month': a.rev_month, 'cutoff_utc': a.cutoff, 'rev_long_last_month': rev_last, 'revenue_seen': seen_info,
           'n_universe': int(U.sum()), 'n_universe_surge': int(in_u_s.sum()), 'n_LMA': int(lma.sum()), 'rebalance': bool(in_u_s.sum() >= 50),
           'top20': [{'rank': i + 1, 'code': c, 'name': NAME.get(c, ''), 'surge': float(S[c]), 'ret20': float(ret20[c]), 'dist_ma60': float(G.iloc[-1][c] / ma60[c] - 1),
                      'v60': float(v60[c]), 'close': float(C.iloc[-1][c]), 'F1': c in f1} for i, c in enumerate(top20)],
           'F1': f1, 'holdings': sells,
           'surge_rel_threshold_diff_codes': sorted(set(S.dropna().index) ^ set(S_rel.dropna().index)),
           'daily_head': subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
           'program_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    if a.compare:
        P = json.load(open(a.compare))
        pub = [(int(x.get('rank_ma') or x.get('rank') or i + 1), str(x['code'])) for i, x in enumerate(P['top20'])]
        res['compare'] = {'top20_codes_equal': [c for _, c in pub] == top20, 'published_top20': [c for _, c in pub],
                          'n_univ': (P.get('n_univ'), res['n_universe']), 'n_univ_surge': (P.get('n_univ_surge'), res['n_universe_surge']), 'n_ma': (P.get('n_ma'), res['n_LMA']),
                          'f1': ([str(x['code']) for x in P.get('f1', [])], f1),
                          'sells': [(str(x['code']), x.get('reason')) for x in P['plan'].get('sells', [])]}
        diffs = []
        pm = {str(x['code']): x for x in P['top20']}
        for x in res['top20']:
            p = pm.get(x['code'])
            if p is None:
                continue
            for mk, pk in (('surge', 'surge'), ('ret20', 'ret20'), ('dist_ma60', 'dist_ma60'), ('v60', 'v60'), ('close', 'close')):
                if pk in p and p[pk] is not None:
                    diffs.append([x['code'], mk, x[mk], float(p[pk]), abs(x[mk] - float(p[pk]))])
        res['compare']['field_diffs_max'] = {mk: max((d[4] for d in diffs if d[1] == mk), default=None) for mk in ('surge', 'ret20', 'dist_ma60', 'v60', 'close')}
        res['compare']['field_diffs_top'] = sorted(diffs, key=lambda d: -d[4])[:15]
    json.dump(res, open(a.out, 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in res.items() if k in ('n_universe', 'n_universe_surge', 'n_LMA', 'F1', 'rebalance')}, ensure_ascii=False))
    print('top20', top20)
    for x in sells:
        print(x)
    if 'compare' in res:
        print(json.dumps(res['compare'], ensure_ascii=False, default=str)[:2500])


if __name__ == '__main__':
    main()
