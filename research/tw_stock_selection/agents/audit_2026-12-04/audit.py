#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AUD-1204 稽核／複製席（2026-12-04）：只讀重算，不 import 網站程式（build_site_data.py、live_tr.py）也不 import make_list.py。
用法：python3 -I -B audit.py   →  同資料夾寫 results.json
任務 A：兩來源 2026-10 月營收不一致的 7 檔，SURGE／名次／門檻敏感度。
任務 B：網站模擬帳戶數字（status／holdings／live）與 preview 試算名單的獨立重算。
"""
import csv, gzip, io, json, os, re, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path('/home/user/-')
RS = ROOT / 'research/tw_stock_selection'
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
REV_BASE = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
OFF = RS / 'raw/official_snapshots/derived/revenue_hist'
SITE = ROOT / 'xq_scripts/site'
HERE = Path(__file__).resolve().parent
RAW = str(RS / 'raw/jb7k6295r7-bot_tw-stock-data')     # 同一個倉庫的另一份（HEAD 相同）；tsd 那份缺的 blob 從這裡讀
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_ALTERNATE_OBJECT_DIRECTORIES=RAW + '/.git/objects')   # 不向遠端補抓


def git(*a):
    return subprocess.run(['git', '-C', TSD, *a], capture_output=True, check=True, env=ENV).stdout


def ls(sub):
    out = {}
    for line in git('ls-tree', 'HEAD', sub.rstrip('/') + '/').decode().splitlines():
        meta, path = line.split('\t', 1)
        out[path.split('/')[-1]] = meta.split()[2]
    return out


def blobs(shas):
    """sha → bytes；本機兩份倉庫都沒有的 blob 回 None（不向遠端補抓）。"""
    res = {}
    if not shas:
        return res
    chk = subprocess.run(['git', '-C', TSD, 'cat-file', '--batch-check'], input=('\n'.join(shas) + '\n').encode(), capture_output=True, env=ENV).stdout.decode().splitlines()
    okset = {l.split()[0] for l in chk if len(l.split()) >= 3 and l.split()[1] == 'blob'}
    if len(chk) < len(shas):                      # 遇到缺的 blob 時 git 會中途停掉：改成逐個確認
        okset = {s for s in shas if subprocess.run(['git', '-C', TSD, 'cat-file', '-e', s], capture_output=True, env=ENV).returncode == 0}
    have = [s for s in shas if s in okset]
    out = subprocess.run(['git', '-C', TSD, 'cat-file', '--batch'], input=('\n'.join(have) + '\n').encode(), capture_output=True, env=ENV).stdout if have else b''
    pos = 0
    for s in have:
        nl = out.index(b'\n', pos); hdr = out[pos:nl].decode().split(); pos = nl + 1
        n = int(hdr[2]); res[s] = out[pos:pos + n]; pos += n + 1
    for s in shas:
        res.setdefault(s, None)
    return res


def show(path):
    return git('show', 'HEAD:' + path)


# ------------------------------------------------------------------ 日 K 面板（自己組）
def load_panel(n_days=320):
    files = {k[:10]: v for k, v in ls('data/universe/daily').items() if re.fullmatch(r'\d{4}-\d{2}-\d{2}\.csv', k)}
    dates = sorted(files)[-n_days:]
    got = blobs([files[d] for d in dates])
    fr = []; etf = {}
    for d in dates:
        b = got[files[d]]
        if b is None:
            raise SystemExit(f'日 K {d} 本機沒有 blob')
        x = pd.read_csv(io.BytesIO(b), dtype={'stock_id': str}, usecols=['date', 'stock_id', 'name', 'market', 'open', 'close', 'amount', 'change'])
        e = x[x['stock_id'] == '0050']
        etf[d] = dict(open=float(e['open'].iloc[0]), close=float(e['close'].iloc[0])) if len(e) else None
        x = x[x['stock_id'].str.fullmatch(r'[1-9]\d{3}') & x['market'].isin(['twse', 'tpex'])].drop_duplicates('stock_id', keep='last')
        x['date'] = d
        fr.append(x)
    df = pd.concat(fr, ignore_index=True)
    for c in ('open', 'close', 'amount', 'change'):
        df[c] = pd.to_numeric(df[c], errors='coerce')
    P = {c: df.pivot(index='date', columns='stock_id', values=c) for c in ('open', 'close', 'amount', 'change', 'market', 'name')}
    return dates, P, etf


def exright_events(dates):
    """倉庫 data/universe/exright/<日>.csv（上市除權息），回傳 DataFrame(date, code, pre_close, ref_price, value, kind)。"""
    files = ls('data/universe/exright')
    want = [d for d in dates if d + '.csv' in files]
    got = blobs([files[d + '.csv'] for d in want])
    fr = []; unread = []
    for d in want:
        b = got[files[d + '.csv']]
        if b is None:
            unread.append(d); continue
        fr.append(pd.read_csv(io.BytesIO(b), dtype={'stock_id': str}))
    ev = pd.concat(fr, ignore_index=True) if fr else pd.DataFrame(columns=['date', 'stock_id', 'pre_close', 'ref_price', 'value', 'kind'])
    return ev, unread, sorted(k[:10] for k in files if k.endswith('.csv'))[-1]


def other_events(sub, after=''):
    files = {k: v for k, v in ls('data/universe/' + sub).items() if k.endswith('.csv') and k[:10] > after}
    got = blobs(list(files.values()))
    fr = [pd.read_csv(io.BytesIO(got[s]), dtype={'stock_id': str}) for s in files.values() if got[s] is not None]
    return (pd.concat(fr, ignore_index=True) if fr else pd.DataFrame(columns=['date', 'stock_id'])), [k for k, s in files.items() if got[s] is None]


def adj_growth(dates, P, ev_ex, ev_red):
    """還原累積報酬 G（含息日報酬連乘）。規則照 make_list.py 檔頭的文字說明自己寫：
    漲跌價差修正：(a) 上市、當天有成交、原漲跌價差＝0、當天在除權息事件 → 參考價＝事件參考價（收盤÷參考價不在 0.899～1.101 改用前收）；
                 (b) 上市、漲跌價差＝0、收盤和前一成交收盤不同、不在事件、前一日無成交、|漲跌| ≤ 10.5% → 用前一成交收盤；
                 (c) 上市、當天有成交、當天在減資／面額變更事件 → 參考價＝事件參考價。
    日報酬＝收盤÷(收盤−漲跌價差)−1；|報酬|>50% 或算不出 → 有成交用 收盤÷前一成交收盤−1，否則 0。"""
    C = P['close'].astype(float); CH = P['change'].astype(float).copy()
    tw = (P['market'] == 'twse')
    has = C.notna() & (C > 0)
    CF = C.where(has).ffill(); prevC = CF.shift(1)
    zero = CH.fillna(0) == 0
    REFX = pd.DataFrame(np.nan, index=C.index, columns=C.columns)
    for d, c, r in zip(ev_ex['date'], ev_ex['stock_id'], pd.to_numeric(ev_ex['ref_price'], errors='coerce')):
        if d in REFX.index and c in REFX.columns:
            REFX.at[d, c] = r
    inx = REFX.notna() & tw
    m = has & inx & zero
    rr = C / REFX
    oob = m & ~((rr >= 0.899) & (rr <= 1.101))
    REFX = REFX.mask(oob, prevC)
    CH = CH.mask(m, C - REFX)
    z = has & prevC.notna() & zero & ((C - prevC).abs() > 1e-9)
    prev_tr = has.shift(1, fill_value=False)
    m3 = z & ~inx & ~prev_tr & tw & ((C / prevC - 1).abs() <= 0.105)
    CH = CH.mask(m3, C - prevC)
    n_red = 0
    for d, c, r in zip(ev_red['date'], ev_red['code'], ev_red['ref_price']):
        if d in C.index and c in C.columns and tw.at[d, c] and has.at[d, c] and r > 0:
            CH.at[d, c] = C.at[d, c] - r; n_red += 1
    ref = C - CH
    ref = ref.where(ref > 0)
    R = C / ref - 1
    R = R.where(R.abs() <= 0.5)
    alt = (C / prevC - 1).where(has, 0.0)
    R = R.where(R.notna(), alt).fillna(0.0)
    R = R.replace([np.inf, -np.inf], 0.0)
    G = (1 + R).cumprod()
    suspicious = z & ~inx          # 漲跌價差＝0、收盤有變、不在事件
    return G, CF, has, dict(n_exright=int(m.sum().sum()), n_oob=int(oob.sum().sum()), n_prev_untraded=int(m3.sum().sum()), n_reduce=n_red), suspicious


# ------------------------------------------------------------------ 營收與 SURGE
def rev_table(overrides=None, sep_from_repo=False):
    """月 × 代號 的營收（千元）。基底 tw_revenue.csv（到 2026-09），2026-10 用倉庫 revenue_hist 的上市彙總表。
    overrides：{(月份字串, 代號): 營收}；sep_from_repo：2026-09 也改用倉庫彙總表（看基底檔沒吃到更正的影響）。"""
    r = pd.read_csv(REV_BASE, dtype={'code': str}, parse_dates=['month'])
    r['pri'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
    Rv = r.pivot(index='month', columns='code', values='revenue_k_twd')
    Rv.index = pd.PeriodIndex(Rv.index, freq='M')
    base_last = Rv.index.max()
    o = pd.read_csv(io.BytesIO(show('data/mops/revenue_hist/2026-10_twse.csv')), dtype={'stock_id': str})
    o = o[o['stock_id'].str.fullmatch(r'[1-9]\d{3}')]
    s = pd.Series(pd.to_numeric(o['當月營收'], errors='coerce').to_numpy(), index=o['stock_id'])
    Rv = Rv.reindex(pd.period_range(Rv.index.min(), pd.Period('2026-10', 'M'), freq='M'))
    Rv = Rv.reindex(columns=sorted(set(Rv.columns) | set(s.index)))
    Rv.loc[pd.Period('2026-10', 'M'), s.index] = s.to_numpy()      # 上市彙總表優先（同 sii 優先）
    if sep_from_repo:
        o9 = pd.read_csv(io.BytesIO(show('data/mops/revenue_hist/2026-09_twse.csv')), dtype={'stock_id': str})
        o9 = o9[o9['stock_id'].isin(Rv.columns)]
        Rv.loc[pd.Period('2026-09', 'M'), o9['stock_id']] = pd.to_numeric(o9['當月營收'], errors='coerce').to_numpy()
    for (mon, code), v in (overrides or {}).items():
        Rv.at[pd.Period(mon, 'M'), code] = v
    return Rv.where(Rv > 0), str(base_last)


def surge(Rv):
    D = Rv - Rv.shift(12)
    D[D.index.year == 2013] = np.nan
    mu = D.shift(1).rolling(24, min_periods=24).mean()
    sd = D.shift(1).rolling(24, min_periods=24).std(ddof=1)
    S = ((D - mu) / sd.where(sd > 0)).replace([np.inf, -np.inf], np.nan)
    return S, D, mu, sd


# ------------------------------------------------------------------ 排名
def rank_day(day, dates, P, G, CF, has, S_row):
    k = dates.index(day)
    assert k >= 60
    codes = P['close'].columns
    mk = P['market'].loc[day]; nm = P['name'].loc[day].fillna('').astype(str).str.strip()
    listed = P['market'].notna()
    amt = P['amount'].fillna(0.0).where(listed)
    v60 = amt.iloc[k - 59:k + 1].mean(skipna=False)
    c = P['close'].loc[day]
    innov = nm.str.contains(r'-(?:KY)?創$', regex=True)
    not91 = ~pd.Series(codes.str.startswith('91'), index=codes)
    univ = (v60 >= 1e7) & (c >= 10) & has.loc[day] & not91 & (mk == 'twse') & ~innov
    g = G.iloc[:k + 1]
    ma60 = g.iloc[-60:].mean(skipna=False)
    dist = g.iloc[-1] / ma60 - 1
    ret20 = g.iloc[-1] / g.iloc[-21] - 1
    s = S_row.reindex(codes)
    fin = univ & s.notna()
    ok = fin & (g.iloc[-1] > ma60)
    t = pd.DataFrame(dict(code=codes, name=nm.values, surge=s.values, ret20=ret20.values, dist=dist.values, close=CF.loc[day].values,
                          univ=univ.values, ok=ok.values, v60=v60.values, mk=mk.values, traded=has.loc[day].values)).set_index('code')
    lma = t[t['ok']].sort_values('surge', ascending=False, kind='stable')     # 同分依代號（索引本來就照代號排）
    lma['rank'] = range(1, len(lma) + 1)
    t['rank'] = lma['rank'].reindex(t.index)
    return t, lma, dict(n_univ=int(univ.sum()), n_univ_surge=int(fin.sum()), n_ma=int(ok.sum()))


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def cmp(name, mine, site, tol):
    d = None if (mine is None or site is None) else float(mine) - float(site)
    ok = (mine == site) if d is None else abs(d) <= tol + 1e-9
    return dict(item=name, mine=mine, site=site, diff=None if d is None else round(d, 4), tol=tol, ok=bool(ok))


def main():
    out = {}
    dates, P, etf = load_panel(320)
    last = dates[-1]
    ev_ex, unread_ex, ex_last = exright_events(dates)
    red = pd.read_csv(RS / 'raw/twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    red['ref_price'] = pd.to_numeric(red['ref_price'], errors='coerce')
    red = red.drop_duplicates(['date', 'code'], keep='last'); red = red[red['ref_price'] > 0]
    G, CF, has, fixinfo, susp = adj_growth(dates, P, ev_ex, red)
    raw_head = subprocess.run(['git', '-C', RAW, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    out['data'] = dict(raw_head=raw_head, tsd_head=git('rev-parse', 'HEAD').decode().strip(), tsd_head_time=git('log', '-1', '--format=%ci').decode().strip(),
                       last_day=last, window=f'{dates[0]}～{last}', exright_last_file=ex_last, exright_unreadable=unread_ex, fix=fixinfo,
                       reduce_archive_last=str(red['date'].max()))

    # ================================================================= 任務 B-1：帳戶
    seg = [r for r in csv.DictReader(open(SITE / 'state/segments.csv', encoding='utf-8'))]
    assert len(seg) == 1, '段落表不只一段，這支程式只處理單段'
    start = seg[0]['生效日']; base_sh = float(seg[0]['底倉股數'])
    hold = {r['代號']: float(r['股數']) for r in csv.DictReader(open(SITE / 'state' / seg[0]['持股檔'], encoding='utf-8'))}
    cash0 = float([l for l in open(SITE / 'state' / seg[0]['現金檔'], encoding='utf-8').read().split('\n') if l.strip() and not l.startswith('#')][0])
    seg_days = [d for d in dates if d >= start]
    assert seg_days[0] == start

    def px(code, d, f):
        if code == '0050':
            return etf[d][f]
        return float(P[f].at[d, code])
    # 期間事件（起始日之後～最新收盤日）：上市除權息、ETF 分割、減資、面額變更、上櫃除權息
    evs = []
    held = set(hold)
    for sub in ('exright', 'etfsplit', 'reduce', 'parvalue', 'otcexright', 'otcreduce', 'otcparvalue'):
        e, unread = other_events(sub, start) if sub != 'exright' else (ev_ex, unread_ex)
        if len(e):
            e = e[(e['date'] > start) & (e['date'] <= last) & e['stock_id'].isin(held)]
            for _, r in e.iterrows():
                evs.append(dict(src=sub, **{k: (None if pd.isna(v) else v) for k, v in r.items()}))
        if unread:
            out.setdefault('event_files_unreadable', {})[sub] = unread[-5:]
    out['B_events_in_period'] = evs
    open_tot = sum(sh * px(c, start, 'open') for c, sh in hold.items()) + cash0
    scale = 1e6 / open_tot
    nav = []
    b_sh = 1e6 / px('0050', start, 'open')
    for d in seg_days:
        v = sum(sh * px(c, d, 'close') for c, sh in hold.items()) + cash0
        nav.append(dict(date=d, strat=v * scale, b50=b_sh * px('0050', d, 'close')))
    if evs:
        out['B_warning'] = '期間有持股／0050 事件，這支重算沒有做股利與股數調整，下面的比對不能直接用'
    st = json.load(open(SITE / 'data/status.json', encoding='utf-8'))['rows'][0]
    hj = json.load(open(SITE / 'data/holdings.json', encoding='utf-8'))['rows']
    lv = json.load(open(SITE / 'data/live.json', encoding='utf-8'))['rows']
    hrow = {r['代號']: r for r in hj}
    cmpB = []
    tot = nav[-1]['strat']; b50 = nav[-1]['b50']
    stock_mv = 0.0
    for c, sh in hold.items():
        o, cl = px(c, start, 'open'), px(c, last, 'close')
        mv = sh * scale * cl; cost = sh * scale * o; pct = (cl / o - 1) * 100
        if c != '0050':
            stock_mv += mv
        r = hrow[c]
        cmpB += [cmp(f'{c} 最新收盤', cl, r['最新收盤'], 0.0), cmp(f'{c} 起始價(11/12 開盤)', o, r['起始價'], 0.0), cmp(f'{c} 持股檔股數', sh, r['股數'], 0.0),
                 cmp(f'{c} 帳戶股數', round(sh * scale), r['帳戶股數'], 0.0), cmp(f'{c} 成本金額', round(cost), r['成本金額'], 1.0),
                 cmp(f'{c} 最新市值', round(mv), r['最新市值'], 1.0), cmp(f'{c} 損益金額', round(mv - cost), r['損益金額'], 1.0),
                 cmp(f'{c} 損益%', round(pct, 2), r['損益%'], 0.01), cmp(f'{c} 占總資產%', round(mv / tot * 100, 2), r['占總資產%'], 0.01)]
    cash = cash0 * scale
    cmpB += [cmp('現金（holdings 現金列市值）', round(cash), hrow['現金']['最新市值'], 1.0), cmp('現金（status）', round(cash), st['現金'], 1.0),
             cmp('0050 市值（status）', round(hold['0050'] * scale * px('0050', last, 'close')), st['0050市值'], 1.0),
             cmp('個股市值合計（status）', round(stock_mv), st['個股市值合計'], 1.0),
             cmp('總資產（status）', round(tot), st['目前總資產'], 1.0), cmp('總資產（holdings 合計列）', round(tot), hrow['合計']['最新市值'], 1.0),
             cmp('總資產（live 最後一筆 策略）', round(tot), lv[-1]['策略'], 1.0),
             cmp('累計損益金額', round(tot - 1e6), st['累計損益金額'], 1.0), cmp('累計損益%', round((tot / 1e6 - 1) * 100, 2), st['累計損益%'], 0.01),
             cmp('合計列損益%', round((tot / 1e6 - 1) * 100, 2), hrow['合計']['損益%'], 0.01),
             cmp('同期只買0050總資產（status）', round(b50), st['同期只買0050總資產'], 1.0), cmp('同期只買0050（live 最後一筆）', round(b50), lv[-1]['0050'], 1.0),
             cmp('同期只買0050損益%', round((b50 / 1e6 - 1) * 100, 2), st['同期只買0050損益%'], 0.01),
             cmp('領先0050_個百分點', round((tot - b50) / 1e6 * 100, 2), st['領先0050_個百分點'], 0.01),
             cmp('帳戶換算倍數', round(scale, 6), st['帳戶換算倍數'], 1e-6), cmp('持股檔起始日開盤總值', round(open_tot, 1), st['持股檔起始日開盤總值'], 0.1),
             cmp('0050最新收盤', px('0050', last, 'close'), st['0050最新收盤'], 0.0), cmp('個股檔數', len(hold) - 1, st['個股檔數'], 0)]
    cmpB.append(dict(item='資料最後一天', mine=last, site=st['資料最後一天'], diff=None, tol=None, ok=last == st['資料最後一天']))
    cmpB.append(dict(item='live 最後一筆日期', mine=last, site=lv[-1]['日期'], diff=None, tol=None, ok=last == lv[-1]['日期']))
    cmpB.append(dict(item='live 筆數', mine=len(nav), site=len(lv), diff=len(nav) - len(lv), tol=0, ok=len(nav) == len(lv)))
    # 各列加總
    parts = sum(hrow[c]['最新市值'] for c in list(hold) + ['現金'])
    cmpB.append(cmp('holdings 各列市值加總＝合計列', parts, hrow['合計']['最新市值'], 0.0))
    cmpB.append(cmp('holdings 各列損益加總＝合計列', sum(hrow[c]['損益金額'] for c in list(hold) + ['現金']), hrow['合計']['損益金額'], 0.0))
    cmpB.append(cmp('status 個股＋0050＋現金＝總資產', st['個股市值合計'] + st['0050市值'] + st['現金'], st['目前總資產'], 0.0))
    live_diff = []
    for a, b in zip(nav, lv):
        live_diff.append(dict(date=a['date'], site_date=b['日期'], strat_mine=round(a['strat']), strat_site=b['策略'], b50_mine=round(a['b50']), b50_site=b['0050'],
                              d_strat=round(a['strat']) - b['策略'], d_b50=round(a['b50']) - b['0050']))
    out['B_account'] = dict(start=start, cash_file=cash0, scale=scale, open_total=open_tot, compare=cmpB, n_fail=sum(not x['ok'] for x in cmpB),
                            live_daily=live_diff, live_daily_max_abs=max(max(abs(x['d_strat']), abs(x['d_b50'])) for x in live_diff),
                            live_dates_same=all(x['date'] == x['site_date'] for x in live_diff))

    # ================================================================= SURGE 表（網站口徑：基底檔＋倉庫 2026-10）
    Rv, base_last = rev_table()
    S, D, MU, SD = surge(Rv)
    M10 = pd.Period('2026-10', 'M')
    t, lma, cnt = rank_day(last, dates, P, G, CF, has, S.loc[M10])
    top20 = lma.head(20); pool = lma.head(10); f1 = pool[pool['ret20'] > 0.10]

    # ================================================================= 任務 B-2：preview
    pv = json.load(open(SITE / 'data/preview.json', encoding='utf-8'))
    pm = {m['label']: m['value'] for m in pv['meta']}
    prow = pv['rows']
    mine_top20 = '、'.join(f"{int(r['rank'])}.{c}{r['name']}" for c, r in top20.iterrows())
    stock_hold = {c: sh for c, sh in hold.items() if c != '0050'}
    keeps = [c for c in stock_hold if c in top20.index]; sells = [c for c in stock_hold if c not in top20.index]
    buys = [c for c in f1.index if c not in keeps]
    site_set = lambda a: [r['代號'] for r in prow if r['動作'] == a]
    cmpP = [dict(item='試算基準日', mine=last, site=pm['試算基準日'], ok=last == pm['試算基準日']),
            dict(item='股池檔數', mine=cnt['n_univ'], site=pm['股池檔數'], ok=cnt['n_univ'] == pm['股池檔數']),
            dict(item='季線上且有分數的檔數', mine=cnt['n_ma'], site=pm['季線上且有分數的檔數'], ok=cnt['n_ma'] == pm['季線上且有分數的檔數']),
            dict(item='前20名（代號順序＋名稱）', mine=mine_top20, site=pm['前20名'], ok=mine_top20 == pm['前20名']),
            dict(item='試算賣出', mine=sells, site=site_set('試算賣出'), ok=sells == site_set('試算賣出')),
            dict(item='試算續抱', mine=keeps, site=site_set('試算續抱'), ok=keeps == site_set('試算續抱')),
            dict(item='試算買進（前10名且前20日漲幅>10%，扣掉已持有）', mine=buys, site=site_set('試算買進'), ok=buys == site_set('試算買進'))]
    # 逐列欄位
    for r in prow:
        c = r['代號']
        if c == '0050':
            continue
        x = t.loc[c]
        rk = None if pd.isna(x['rank']) else int(x['rank'])
        cmpP += [dict(item=f'{c} 名次', mine=rk, site=r['名次'], ok=rk == r['名次']),
                 cmp(f'{c} SURGE', round(float(x['surge']), 2), r['SURGE'], 0.0), cmp(f'{c} 前20日漲幅%', round(float(x['ret20']) * 100, 1), r['前20日漲幅%'], 0.0),
                 cmp(f'{c} 距季線%', round(float(x['dist']) * 100, 1), r['距季線%'], 0.0), cmp(f'{c} 收盤', float(x['close']), r['收盤'], 0.0)]
    # 金額（照 make_list.py plan() 的文字規則自己算；價格＝基準日收盤）
    FEE, TAX, MINFEE, XS = 0.001425 * 0.28, 0.003, 20.0, 0.003
    p50 = etf[last]['close']
    mv = sum(sh * float(t.at[c, 'close']) for c, sh in stock_hold.items())
    total_in = mv + hold['0050'] * p50 + cash0
    proceeds = 0.0
    for c in sells:
        p = float(t.at[c, 'close']); g = stock_hold[c] * p * (1 - 0.5 * tick(p) / p - XS)
        proceeds += g - max(MINFEE, g * FEE) - g * TAX
    eq = cash0 + proceeds + sum(stock_hold[c] * float(t.at[c, 'close']) for c in keeps) + hold['0050'] * p50
    sv = eq - base_sh * p50
    sat_frac = sv / eq
    unit = sv / 10
    cmpP += [cmp('試算總資產', round(total_in), pm['試算總資產'], 0.0), cmp('每檔目標金額', round(unit), pm['每檔目標金額'], 0.0)]
    pr = {r['代號']: r for r in prow}
    for c in buys:
        p = float(t.at[c, 'close']); bpx = p * (1 + 0.5 * tick(p) / p + XS)
        sh = int(unit / (bpx * (1 + FEE)))
        cmpP += [cmp(f'{c} 試算買進股數', sh, pr[c]['股數'], 0.0), cmp(f'{c} 試算買進金額(股數×收盤)', round(sh * p), pr[c]['金額'], 1.0)]
    out['B_preview'] = dict(counts=cnt, satellite_frac=sat_frac, band_ok=bool(abs(sat_frac - 0.7) <= 0.1), compare=cmpP, n_fail=sum(not x['ok'] for x in cmpP),
                            my_top20=[dict(rank=int(r['rank']), code=c, name=r['name'], surge=round(float(r['surge']), 4), ret20=round(float(r['ret20']), 4),
                                           dist_ma60=round(float(r['dist']), 4), close=float(r['close'])) for c, r in top20.iterrows()],
                            f1=list(f1.index), thr20=float(top20['surge'].iloc[-1]), thr10=float(pool['surge'].iloc[-1]),
                            rank21_25=[dict(rank=int(r['rank']), code=c, surge=round(float(r['surge']), 4)) for c, r in lma.iloc[20:25].iterrows()])
    # 前 20 名＋持股：近 60 日可疑格子（漲跌價差＝0、收盤有變、不在倉庫除權息事件）
    chk = sorted(set(top20.index) | set(stock_hold))
    k = dates.index(last)
    sus = susp.iloc[k - 59:k + 1][chk]
    out['B_preview']['suspicious_cells_top20_holdings'] = [dict(date=d, code=c, close=float(P['close'].at[d, c])) for c in chk for d in sus.index[sus[c]]]
    # 另用研究中心 TWT49U 封存交叉比對除權息事件（視窗內、四碼）
    arch = []
    for f in sorted((RS / 'raw/twt49u/twse-exright').glob('*/*.csv.gz')):
        arch.append(pd.read_csv(f, dtype={'code': str}))
    arch = pd.concat(arch, ignore_index=True); arch = arch[arch['code'].str.fullmatch(r'[1-9]\d{3}') & (arch['date'] >= dates[0]) & (arch['date'] <= last)]
    a = {(d, c): float(r) for d, c, r in zip(arch['date'], arch['code'], arch['ref_price'])}
    e4 = ev_ex[ev_ex['stock_id'].str.fullmatch(r'[1-9]\d{3}')]
    b = {(d, c): float(r) for d, c, r in zip(e4['date'], e4['stock_id'], pd.to_numeric(e4['ref_price'], errors='coerce'))}
    arch_last = arch['date'].max()
    out['exright_repo_vs_archive'] = dict(archive_last=arch_last, n_archive=len(a), n_repo_same_period=sum(1 for kk in b if kk[0] <= arch_last),
                                          only_archive=sorted(map(list, set(a) - set(b)))[:20], only_repo_within_archive_period=sorted(list(kk) for kk in set(b) - set(a) if kk[0] <= arch_last)[:20],
                                          ref_diff=[[*kk, a[kk], b[kk]] for kk in sorted(set(a) & set(b)) if abs(a[kk] - b[kk]) > 1e-6][:20],
                                          repo_events_after_archive_top20_holdings=sorted(list(kk) for kk in b if kk[0] > arch_last and kk[1] in chk))

    # ================================================================= 任務 A
    gh = {}; of = {}
    for mk in ('twse', 'tpex'):
        x = pd.read_csv(io.BytesIO(show(f'data/mops/revenue_hist/2026-10_{mk}.csv')), dtype={'stock_id': str}).set_index('stock_id')
        y = pd.read_csv(OFF / f'2026-10_{mk}.csv', dtype={'stock_id': str}).set_index('stock_id')
        gh[mk] = x; of[mk] = y
    sep = {mk: pd.read_csv(io.BytesIO(show(f'data/mops/revenue_hist/2026-09_{mk}.csv')), dtype={'stock_id': str}).set_index('stock_id') for mk in ('twse', 'tpex')}
    # 全面比一次（自己比，不靠紀錄檔）
    allcmp = {}
    for mk in ('twse', 'tpex'):
        x, y = gh[mk], of[mk]
        both = sorted(set(x.index) & set(y.index))
        allcmp[mk] = dict(n_repo=len(x), n_official=len(y), only_repo=sorted(set(x.index) - set(y.index)), only_official=sorted(set(y.index) - set(x.index)),
                          diff=[[c, float(x.at[c, '當月營收']), float(y.at[c, '當月營收'])] for c in both if float(x.at[c, '當月營收']) != float(y.at[c, '當月營收'])])
    # revenue_seen 首次看到的數字
    seen = {}
    sf = {k: v for k, v in sorted(ls('data/meta/revenue_seen/2026-10').items())}
    got = blobs(list(sf.values()))
    for kname, sha in sf.items():
        if got[sha] is None:
            continue
        for row in csv.DictReader(io.StringIO(got[sha].decode())):
            seen.setdefault(row['stock_id'], []).append([kname[:17], row['revenue']])
    # 紀錄檔：每檔第一次出現在不一致清單的日期
    first_log = {}
    for r in csv.DictReader(open(RS / 'agents/audit_daily/source_check_log.csv', encoding='utf-8')):
        for c in re.findall(r"'(\d{4})'", r['note']):
            first_log.setdefault(c, r['date'] + '（查核 ' + r['checked_utc'] + '）')
    official_report_dates = sorted({r['report_date'] for r in csv.DictReader(open(RS / 'agents/audit_daily/source_check_log.csv', encoding='utf-8'))})
    thr20 = float(top20['surge'].iloc[-1]); thr10 = float(pool['surge'].iloc[-1])
    # 11/11 訊號日（已出的名單）門檻
    S_alt = {}
    A = []
    for mk, codes in (('twse', ['3593', '6472']), ('tpex', ['3272', '7782', '8092', '7869', '7889'])):
        for c in codes:
            g_ = gh[mk].loc[c] if c in gh[mk].index else None; o_ = of[mk].loc[c] if c in of[mk].index else None
            row = dict(code=c, market=mk, name=(g_ if g_ is not None else o_)['name'],
                       github_oct=None if g_ is None else float(g_['當月營收']), official_oct=None if o_ is None else float(o_['當月營收']),
                       github_prev_month_col=None if g_ is None else float(g_['上月營收']), official_prev_month_col=None if o_ is None else float(o_['上月營收']),
                       github_cum=None if g_ is None else float(g_['當月累計營收']), official_cum=None if o_ is None else float(o_['當月累計營收']),
                       repo_sep_file_rev=float(sep[mk].at[c, '當月營收']) if c in sep[mk].index else None,
                       repo_sep_file_cum=float(sep[mk].at[c, '當月累計營收']) if c in sep[mk].index else None,
                       first_seen=seen.get(c), first_in_mismatch_log=first_log.get(c), in_daily_k_market=(None if c not in t.index else t.at[c, 'mk']))
            if row['repo_sep_file_cum'] is not None:
                if g_ is not None:
                    row['github_cum_minus_oct_vs_sep_cum'] = row['github_cum'] - row['github_oct'] - row['repo_sep_file_cum']
                if o_ is not None:
                    row['official_cum_minus_oct_vs_sep_cum'] = row['official_cum'] - row['official_oct'] - row['repo_sep_file_cum']
            if mk == 'twse':
                var = {}
                for tag, ov, s9 in (('GitHub（網站現用）', {}, False), ('官方快照', {('2026-10', c): row['official_oct']}, False),
                                    ('GitHub＋9月也用倉庫彙總表', {}, True), ('官方10月＋9月用倉庫彙總表', {('2026-10', c): row['official_oct']}, True)):
                    Rv2, _ = rev_table(ov, s9)
                    S2, D2, MU2, SD2 = surge(Rv2[[c]])
                    s_ = float(S2.at[M10, c])
                    # 12/11（用 11 月營收）：歷史 24 個月＝2024-11～2026-10 的 D
                    M11 = pd.Period('2026-11', 'M')
                    Dh = D2[c].loc[pd.Period('2024-11', 'M'):M10]
                    mu11, sd11 = float(Dh.mean()), float(Dh.std(ddof=1))
                    ly = float(Rv2.at[pd.Period('2025-11', 'M'), c])
                    var[tag] = dict(oct_rev=float(Rv2.at[M10, c]), sep_rev=float(Rv2.at[pd.Period('2026-09', 'M'), c]), D=float(D2.at[M10, c]),
                                    mu24=float(MU2.at[M10, c]), sd24=float(SD2.at[M10, c]), surge=s_,
                                    hypothetical_rank_if_above_ma=int((lma['surge'] > s_).sum()) + 1,
                                    gap_to_20th=s_ - thr20, gap_to_10th=s_ - thr10,
                                    dec11=dict(n_hist=int(Dh.notna().sum()), mu=mu11, sd=sd11, rev_2025_11=ly,
                                               nov_rev_needed_for_surge_eq_thr20_proxy=ly + mu11 + thr20 * sd11,
                                               surge_if_nov_equals_oct_github=(row['github_oct'] - ly - mu11) / sd11))
                x = t.loc[c]
                row.update(variants=var, in_universe=bool(x['univ']), close=float(x['close']), v60=float(x['v60']), dist_ma60=float(x['dist']),
                           above_ma60=bool(x['dist'] > 0), ret20=float(x['ret20']), rank_now=None if pd.isna(x['rank']) else int(x['rank']),
                           base_csv_sep_rev=float(Rv.at[pd.Period('2026-09', 'M'), c]),
                           last13_rev={str(m): float(Rv.at[m, c]) for m in Rv.index[-13:]})
            else:
                row['note'] = '上櫃：股池只收上市，SURGE 表也只補上市彙總表，不影響名單'
            A.append(row)
    # 名單整體：把 3593、6472 換成官方數字後，前 20 名與買進名單會不會變
    Rv3, _ = rev_table({('2026-10', '3593'): float(of['twse'].at['3593', '當月營收']), ('2026-10', '6472'): float(of['twse'].at['6472', '當月營收'])})
    S3 = surge(Rv3)[0]
    t3, lma3, _ = rank_day(last, dates, P, G, CF, has, S3.loc[M10])
    same_top20 = list(lma3.head(20).index) == list(top20.index)
    p3 = lma3.head(10); f13 = p3[p3['ret20'] > 0.10]
    # 2026-11-11 訊號日也算一次（那天名單已出；首次看到的數字＝官方數字）
    sig = '2026-11-11'
    tg, lg, cg = rank_day(sig, dates, P, G, CF, has, S.loc[M10])
    to, lo, co = rank_day(sig, dates, P, G, CF, has, S3.loc[M10])
    sig_info = dict(day=sig, top20_github=list(lg.head(20).index), top20_official=list(lo.head(20).index), same=list(lg.head(20).index) == list(lo.head(20).index),
                    thr20=float(lg['surge'].iloc[19]),
                    stocks={c: dict(in_universe=bool(tg.at[c, 'univ']), dist_ma60=float(tg.at[c, 'dist']), surge_github=float(tg.at[c, 'surge']), surge_official=float(to.at[c, 'surge']),
                                    rank_github=None if pd.isna(tg.at[c, 'rank']) else int(tg.at[c, 'rank'])) for c in ('3593', '6472')})
    # 基底營收檔 2026-09 和倉庫 2026-09 彙總表的差異（基底檔沒吃到的事後更正）
    b9 = Rv.loc[pd.Period('2026-09', 'M')]
    s9 = pd.to_numeric(sep['twse']['當月營收'], errors='coerce')
    cm = sorted(set(b9.dropna().index) & set(s9.index))
    d9 = [[c, float(b9[c]), float(s9[c])] for c in cm if float(b9[c]) != float(s9[c])]
    Rv4, _ = rev_table(sep_from_repo=True)
    S4 = surge(Rv4)[0]
    t4, lma4, _ = rank_day(last, dates, P, G, CF, has, S4.loc[M10])
    out['A'] = dict(full_compare=allcmp, official_snapshot='raw/official_snapshots/derived/revenue_hist/2026-10_{twse,tpex}.csv（2026-11-21 抓，之後每天內容未變）',
                    official_report_dates_in_log=official_report_dates, rows=A, thr20_asof_last=thr20, thr10_asof_last=thr10,
                    swap_to_official=dict(top20_same=same_top20, f1_same=list(f13.index) == list(f1.index)),
                    signal_day_2026_11_11=sig_info,
                    base_csv_vs_repo_2026_09_twse=dict(n_common=len(cm), n_diff=len(d9), diff=d9,
                                                      top20_same_if_sep_from_repo=list(lma4.head(20).index) == list(top20.index),
                                                      top20_if_sep_from_repo=list(lma4.head(20).index),
                                                      diff_codes_in_top20=[x[0] for x in d9 if x[0] in top20.index],
                                                      diff_codes_rank=[dict(code=x[0], rank_now=None if pd.isna(t.at[x[0], 'rank']) else int(t.at[x[0], 'rank']),
                                                                            surge_now=None if pd.isna(t.at[x[0], 'surge']) else round(float(t.at[x[0], 'surge']), 3),
                                                                            surge_sep_repo=None if pd.isna(t4.at[x[0], 'surge']) else round(float(t4.at[x[0], 'surge']), 3),
                                                                            rank_sep_repo=None if pd.isna(t4.at[x[0], 'rank']) else int(t4.at[x[0], 'rank']))
                                                                       for x in d9 if x[0] in t.index]),
                    nov_file=dict(n_twse_rows=len(show('data/mops/revenue_hist/2026-11_twse.csv').decode().strip().split('\n')) - 1))
    (HERE / 'results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print('B 帳戶不一致項：', out['B_account']['n_fail'], '／', len(cmpB), '；live 逐日最大差', out['B_account']['live_daily_max_abs'])
    print('B preview 不一致項：', out['B_preview']['n_fail'], '／', len(cmpP))
    for x in cmpB + cmpP:
        if not x['ok']:
            print('  不一致', x)


if __name__ == '__main__':
    main()
