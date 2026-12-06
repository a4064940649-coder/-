#!/usr/bin/env python3
"""NEW-04 共用程式庫：事件型「現金減資」策略（董事會決議現金減資公告後買進、持有 H 個交易日）。一律 python3 -I -B。
複製自 agents/new03/uslib.py（sha256 5e9d89f8…；其引擎複製自 swing02/swinglib.py，監控組 MON-34 驗算過），於 new04/ 修改；new03/ 原檔未動
（new04/uslib_orig_copy.py 為原檔複本，dryrun_checks 用它比對引擎逐位相同）。
逐字複製（未改一字）：tick／etf_tick／limits／roll_*／shift、finish_prices／load_e50、_read_parquets／to_panel、load_lists／load_surge、synth_surge、
  simulate（引擎）、_bounds／win／bears／yearly／trade_stats／cell_report（成績單）。
NEW-04 改動：
  (1) 常數：訓練 2008-01～2019-03、驗證 2019-04～2026-10；10 檔；股池 60 日均成交值 ≥ 500 萬、日 K ≥ 60 根、不設價格下限。
  (2) 刪除美股與牽動訊號。
  (3) 新增：現金減資事件辨識 load_events()（重大訊息主旨，規則同 phase1_events.py）、首次條件、事件訊號 sig_ev()、
      減資參考價重建 rebuild_reduce()／apply_reduce_ref()（停止買賣期與恢復買賣日價格不連續的修正）、load_prices_ev()、合成資料 make_synth()（含合成減資停止買賣）、
      同日同池等權對照 pool_excess()（描述）。
只讀既有檔；不寫任何檔（寫檔由 run.py／dryrun_checks.py 決定）。不連網、不呼叫 git。規則全文在 PREREG.txt。"""
import sys, math, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
E50_SPLICED = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
SURGE_BASE = AG / 'long_base_v3/base_daily_v3.csv.gz'
NEWS = RAW / 'ext_events/news_subjects'
FHOLD = RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding'
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import cslib  # noqa: E402  只用 exright_fix_chg／reduce_fix_chg／load_twt49u／load_reduce／tick（純函式）
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

END = pd.Timestamp('2026-10-22')
LIM_CUT = pd.Timestamp('2015-06-01')          # 之前漲跌幅 7%，之後 10%
ODD_DATE = pd.Timestamp('2020-10-26')         # 盤中零股上路；之前只能整股
T_START = pd.Timestamp('2007-12-31')          # 帳戶起始日收盤＝本金；2008-01-02 開盤起第一次交易
TRAIN = ('2008-01', '2019-03'); VALID = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245
FEE, TAX, MINFEE, TAX_ETF, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
LIQ_MIN = 5e6        # 60 日均成交值（元，無成交日記 0）≥ 500 萬
PX_MIN = 0.0         # 不設價格下限
NBAR_MIN = 60
SLOTS = 10
CAP_PCT = 0.05       # 單筆不超過當日成交值 5%
CAPITAL = 1e7        # 主帳戶 1,000 萬

# ---- NEW-04 參數（PREREG，全部事前固定）
CASH_RE = '現金減資|退還股款|現金退還|返還股款|退還股東|現金返還|發還股款|退回股款'
BOARD_RE = '董事會'
ACT_RE = '決議|通過|擬'
EXCL_RE = ('彌補虧損|子公司|代.{0,12}公告|基準日|換股|換發|變更登記|債權人|調整|不繼續|撤銷|撤回|取消|終止|停止辦理|暫緩|延後|'
           '更正|補充|股東會|股東常會|股東臨時會|恢復買賣|停止買賣|庫藏|限制員工|註銷|投資公司|轉投資|被投資|孫公司|分公司|核准|生效|發放|計畫書|計劃書')
DEDUP_DAYS = 180     # 同公司 180 個日曆日內只取第一則
FIRST_DAYS = 1095    # 「首次」：過去 1,095 個日曆日內同公司沒有現金減資董事會決議（主旨史料 1998-12 起）
STOP_NONE = 1.0      # 不設停損
PAR = 10.0           # 面額（2019 前全部 10 元；重建只用在 2015-08 前）
REDUCE_OFFICIAL_FROM = pd.Timestamp('2015-08-24')
CELLS = {'ALL_H20': ('all', 20), 'ALL_H60': ('all', 60), 'ALL_H120': ('all', 120),
         'FIRST_H20': ('first', 20), 'FIRST_H60': ('first', 60), 'FIRST_H120': ('first', 120)}
MIN_TRAIN_TRADES = 40

#@@VERBATIM:tick,etf_tick,limits,roll_sum,roll_mean,roll_max,shift


# ================================================================ 價格面板（真實）＋減資參考價
def load_prices_ev(rebuilt=None):
    """同 uslib.load_prices（S75 連續面板快取、TWT49U 除權息修正、官方減資表修正），另在 finish_prices 之前套用 2015-08-24 前的重建減資參考價
    （apply_reduce_ref；rebuilt＝rebuild_reduce() 的表）。"""
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); keep = idx <= END
    D = dict(IDX=idx[keep], COLS=np.array(z['COLS']).astype(str))
    g = lambda k: z[k][keep]
    O, C, VOL, AMT, CHG, MK = g('O'), g('C'), g('VOL'), g('AMT'), g('CHG'), g('MK')
    CHG, info1 = cslib.exright_fix_chg(D['IDX'], D['COLS'], C, CHG, MK, cslib.load_twt49u())
    CHG, info2 = cslib.reduce_fix_chg(D['IDX'], D['COLS'], C, CHG, MK, cslib.load_reduce())
    info3 = None
    if rebuilt is not None:
        CHG, info3 = apply_reduce_ref(D['IDX'], D['COLS'], C, CHG, rebuilt)
    zi = np.load(CACHE / 'innov.npz', allow_pickle=False)
    assert zi['A'].shape == C.shape and np.array_equal(zi['COLS'].astype(str), D['COLS'])
    D.update(O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG, MK=MK, INNOV=zi['A'].astype(bool), info=dict(exright=info1, reduce=info2, reduce_rebuilt=info3))
    return finish_prices(D)


#@@VERBATIM:finish_prices,load_e50,_read_parquets,to_panel,load_lists,load_surge


# ================================================================ NEW-04：事件
def classify_subjects(s):
    """s：主旨（已去空白）Series → 布林：現金減資董事會決議。"""
    return s.str.contains(CASH_RE) & s.str.contains(BOARD_RE) & s.str.contains(ACT_RE) & ~s.str.contains(EXCL_RE)


def dedupe_first(ev):
    """ev：欄 stock_id、date（Timestamp）、time，已過濾為現金減資董事會決議。回傳 (去重後事件, 加 first 欄)。
    去重：同公司距上一個「保留事件」≤ DEDUP_DAYS 日曆日者丟掉。first：距同公司前一個保留事件 > FIRST_DAYS 日曆日（或沒有前例）。"""
    ev = ev.sort_values(['stock_id', 'date', 'time'], kind='mergesort')
    keep, first = [], []
    last = {}
    for i, c, d in zip(ev.index, ev['stock_id'], ev['date']):
        p = last.get(c)
        if p is None or (d - p).days > DEDUP_DAYS:
            keep.append(i); first.append(p is None or (d - p).days > FIRST_DAYS); last[c] = d
    out = ev.loc[keep].copy(); out['first'] = first
    return out


def load_events():
    """重大訊息主旨全歷史 → 現金減資董事會決議事件（4 碼代號；全部市場，是否上市由價格面板在訊號日判定）。欄：stock_id、date、time、subject、first。"""
    L = []
    for f in sorted(glob.glob(str(NEWS / 'news_*.csv.gz'))):
        d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'time', 'subject'])
        d = d[d['subject'].str.contains('減資', na=False)]
        L.append(d)
    d = pd.concat(L, ignore_index=True)
    d = d[d['stock_id'].str.fullmatch(r'\d{4}', na=False)].copy()
    d['s'] = d['subject'].str.replace(r'\s', '', regex=True)
    d = d[classify_subjects(d['s'])].copy()
    d['date'] = pd.to_datetime(d['date']); d['time'] = d['time'].fillna('')
    return dedupe_first(d)[['stock_id', 'date', 'time', 'subject', 'first']].reset_index(drop=True)


def sig_ev(D, U, ev, mode):
    """事件 → 訊號矩陣。進場日 e＝發布日之後第一個交易日（盤前、盤中、盤後公告一律等次日）；訊號日＝e−1（引擎在 t+1 開盤買）。
    訊號日須在股池 U；mode＝'first' 只用首次事件。排序值＝訊號日 60 日均成交值（大者先）。回傳 sig、rank、事件明細 DataFrame。"""
    IDX, ci = D['IDX'], D['ci']
    T, N = len(IDX), len(ci)
    sig = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    amt60 = roll_mean(D['AMT0'], 60)
    rows = []
    for c, d, f in zip(ev['stock_id'], ev['date'], ev['first']):
        if mode == 'first' and not f:
            continue
        if c not in ci:
            continue
        e = int(np.searchsorted(IDX.values, np.datetime64(d), side='right'))
        if e >= T or e < 1:
            continue
        assert IDX[e] > d, '前視：進場日不晚於公告日'
        j = ci[c]; t = e - 1
        inu = bool(U[t, j])
        rows.append((c, d, IDX[e], inu, bool(f)))
        if inu:
            sig[t, j] = True; rank[t, j] = amt60[t, j]
    det = pd.DataFrame(rows, columns=['code', 'pub_date', 'entry_date', 'in_universe', 'first'])
    return sig, rank, det


# ================================================================ NEW-04：減資停止買賣期與參考價
def find_halts(D, ev, horizon_days=500):
    """每個事件（上市欄）公告後 horizon_days 日曆日內，面板上第一段「連續 ≥ 2 個交易日沒有成交、前後都有成交」的缺口 → (code, gap_start, gap_end)。
    只用來修正價格（事後資料，不當進場條件）。"""
    IDX, ci, has = D['IDX'], D['ci'], D['has_raw'] if 'has_raw' in D else None
    out = []
    for c, d in zip(ev['stock_id'], ev['date']):
        if c not in ci:
            continue
        j = ci[c]
        h = has[:, j]
        k = int(np.searchsorted(IDX.values, np.datetime64(d), side='right'))
        k2 = int(np.searchsorted(IDX.values, np.datetime64(d + pd.Timedelta(days=horizon_days)), side='right'))
        t = max(k, 1)
        while t < min(k2, len(IDX)):
            if not h[t] and h[t - 1]:
                u = t
                while u < len(IDX) and not h[u]:
                    u += 1
                if u < len(IDX) and u - t >= 2:
                    out.append((c, IDX[t], IDX[u])); break
                t = u
            t += 1
    return pd.DataFrame(out, columns=['code', 'gap_start', 'gap_end']).drop_duplicates()


def rebuild_reduce(D0, halts, shares, official):
    """2015-08-24 前（官方表沒有）的恢復買賣日參考價重建。D0：未修正的面板 dict（IDX、ci、C、has_raw）；halts：find_halts()；
    shares：DataFrame(date, code, issued_shares) 月快照；official：官方減資表（date、code、ref_price；含 tail）。
    r＝1 − S(恢復日含後第一份)÷S(停止前最後一份)；ref＝(停止前收盤 − PAR×r)÷(1 − r)。
    合格：r ≥ 0.01、ref > 0、|恢復日收盤 ÷ ref − 1| ≤ 漲跌幅 + 0.005。回傳表（code、date＝恢復日、ref_price、r、ok、src）。"""
    IDX, ci, C = D0['IDX'], D0['ci'], D0['C']
    offk = dict(zip(zip(official['code'], official['date']), official['ref_price']))
    rows = []
    for c, gs, ge in zip(halts['code'], halts['gap_start'], halts['gap_end']):
        if ge >= REDUCE_OFFICIAL_FROM:
            continue                                       # 官方表（cslib.reduce_fix_chg）已處理
        if (c, ge) in offk:                                # 2015-08-24 前但有官方參考價（build_info tail：3040 2015-01-23）
            rows.append((c, ge, float(offk[(c, ge)]), np.nan, True, 'official_tail')); continue
        j = ci[c]
        s = shares[shares['code'] == c].sort_values('date')
        b = s[s['date'] < gs]; a = s[s['date'] >= ge]
        t0 = IDX.get_loc(gs); t = IDX.get_loc(ge)
        prev = C[t0 - 1, j]
        if not len(b) or not len(a):
            rows.append((c, ge, np.nan, np.nan, False, 'no_shares')); continue
        r = 1 - float(a['issued_shares'].iloc[0]) / float(b['issued_shares'].iloc[-1])
        ref = (prev - PAR * r) / (1 - r) if r < 1 else np.nan
        lim = 0.07 if ge < LIM_CUT else 0.10
        ok = bool(r >= 0.01 and np.isfinite(ref) and ref > 0 and abs(C[t, j] / ref - 1) <= lim + 0.005)
        rows.append((c, ge, ref, r, ok, 'rebuilt'))
    return pd.DataFrame(rows, columns=['code', 'date', 'ref_price', 'r', 'ok', 'src'])


def apply_reduce_ref(IDX, COLS, C, CHG, tab):
    """tab 中 ok＝True 的列：恢復日當天有成交 → CHG＝收盤 − 參考價（同 cslib.reduce_fix_chg 的做法）。
    不合格的列：CHG＝0（參考價視同當日收盤、當日報酬 0）。理由：cslib.exright_fix_chg 規則 (b) 會把「前一日無成交、漲跌 ≤ 10.5%」的恢復日
    改成 收盤 − 停止前收盤，等於把減資的機械跳升記成報酬；本題不合格時一律中性處理（只抹掉當天真實漲跌，誤差 ≤ 漲跌幅）。"""
    CHG = np.array(CHG, dtype=float, copy=True)
    di = {d: i for i, d in enumerate(pd.DatetimeIndex(IDX))}; ci = {c: j for j, c in enumerate(COLS)}
    n = nf = 0
    for c, d, ref, ok in zip(tab['code'], tab['date'], tab['ref_price'], tab['ok']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if np.isfinite(C[t, j]) and C[t, j] > 0:
                if ok:
                    CHG[t, j] = C[t, j] - ref; n += 1
                else:
                    CHG[t, j] = 0.0; nf += 1
    return CHG, dict(n_applied=n, n_failed_set_zero=nf)


def load_shares_snap():
    fs = sorted(glob.glob(str(FHOLD / 'foreign_holding_*.csv.gz')))
    d = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in fs], ignore_index=True)
    d = d[(d['market'] == 'twse') & (d['issued_shares'] > 0)].rename(columns={'stock_id': 'code'})
    d['date'] = pd.to_datetime(d['date'])
    return d[['date', 'code', 'issued_shares']]


def load_official_reduce():
    e = cslib.load_reduce()[['date', 'code', 'ref_price']].copy()
    tail = pd.DataFrame([(pd.Timestamp('2015-01-23'), '3040', 41.28)], columns=['date', 'code', 'ref_price'])   # build_info tail_only_dropped
    return pd.concat([e, tail], ignore_index=True)


def load_real():
    """NEW-04：事件、價格（含重建減資參考價）、0050、處置／全額交割。"""
    ev = load_events()
    # 第一次：未修正面板，只拿來找停止買賣缺口與停止前收盤
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); keep = idx <= END
    COLS = np.array(z['COLS']).astype(str)
    C0 = z['C'][keep]
    D0 = dict(IDX=idx[keep], ci={c: j for j, c in enumerate(COLS)}, C=C0, has_raw=np.isfinite(C0) & (C0 > 0))
    del z
    halts = find_halts(D0, ev)
    rebuilt = rebuild_reduce(D0, halts, load_shares_snap(), load_official_reduce())
    del D0, C0
    D = load_prices_ev(rebuilt)
    IDX, ci = D['IDX'], D['ci']
    D['E50C'], D['E50O'], D['E50O_raw'] = load_e50(IDX)
    D['DISP_X'], D['FD_X'], D['fd_first'] = load_lists(IDX, ci)
    codes = pd.Series(D['COLS'])
    D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    D['EV'] = ev; D['HALTS'] = halts; D['REBUILT'] = rebuilt
    return D


# ================================================================ 股池（PREREG 第三節）
def universe(D):
    """訊號日 t 的股池：上市 4 碼普通股（排除 91 開頭、創新板）、t 日有成交、60 日均成交值 ≥ 500 萬（無成交日記 0）、日 K ≥ 60 根、不在處置／隔日處置、t 或 t+1 非全額交割。"""
    amt60 = roll_mean(D['AMT0'], 60)
    U = (D['MK'] == 1) & D['common'][None, :] & ~D['INNOV'] & D['has'] & (D['C'] >= PX_MIN) & (amt60 >= LIQ_MIN) & (D['nbar'] >= NBAR_MIN)
    U &= ~D['DISP_X'] & ~D['FD_X']
    return np.nan_to_num(U, nan=0).astype(bool)


def pool_excess(D, U, lg):
    """描述：每筆交易（進場 e、出場 x）事件股收盤含息報酬 G[x−1]/G[e−1] 減「訊號日 e−1 股池全部股票」同期等權平均。回傳 DataFrame。"""
    G = D['G']; rows = []
    for j, e, x, dt in zip(lg['j'], lg['ent_t'], lg['exit_t'], lg['ent_date']):
        a, b = e - 1, max(x - 1, e)
        u = np.flatnonzero(U[a])
        if not len(u):
            continue
        ev = G[b, j] / G[a, j] - 1
        pl = float(np.nanmean(G[b, u] / G[a, u] - 1))
        rows.append((dt, ev, pl, ev - pl))
    return pd.DataFrame(rows, columns=['ent_date', 'ev_ret', 'pool_ret', 'excess'])


def clustered_t(x, dates):
    """按進場年月叢集的 t（平均÷叢集標準誤）。"""
    s = pd.Series(np.asarray(x, float), index=pd.DatetimeIndex(dates))
    g = s.groupby(s.index.to_period('M'))
    m = s.mean(); n = len(s); k = g.ngroups
    if k < 2:
        return float('nan')
    u = g.apply(lambda v: (v - m).sum()).to_numpy()
    se = math.sqrt((k / (k - 1)) * (u ** 2).sum()) / n
    return float(m / se) if se > 0 else float('nan')


#@@VERBATIM:synth_surge


# ================================================================ 合成資料（乾跑專用；結構同真實）
def make_synth(seed=7, N=60):
    """合成台股面板＋合成現金減資事件（含停止買賣 7 日、恢復日原始價格跳升、漲跌價差記 0 的舊資料型態）＋合成發行股數月快照＋合成官方減資表。
    乾跑只檢查程式與不變式，不代表真實。"""
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-01-02', END)
    T = len(IDX)
    COLS = np.array([str(1101 + k) for k in range(N - 2)] + ['0050', '9101'])
    mu = rng.normal(0.0002, 0.0003, N); sg = rng.uniform(0.01, 0.025, N)
    r = mu + rng.normal(0, 1, (T, N)) * sg
    C = np.round(30 * np.exp(np.cumsum(r, 0)) * rng.uniform(0.5, 3, N), 2)
    C = np.maximum(C, 1.0)
    MK = np.ones((T, N), np.int8)
    MK[:300, 5] = 0                                        # 晚上市
    MK[2500:, 7] = 0                                       # 下市
    halt = rng.random((T, N)) < 0.002
    # 合成事件：每年 3～5 月隨機 6 檔公告現金減資；公告後 80～140 個交易日停止買賣 7 日，恢復日原始價格依參考價公式跳升
    ev_rows, red_rows, sh_rows = [], [], []
    shares = np.full(N, 1e8)
    for y in range(2007, 2026):
        cand = rng.choice(np.arange(N - 2), 6, replace=False)
        for j in cand:
            d = pd.Timestamp(f'{y}-{rng.integers(3, 6):02d}-{rng.integers(1, 28):02d}')
            ev_rows.append((COLS[j], d, f'{rng.integers(9, 23):02d}:{rng.integers(0, 59):02d}:00', '公告本公司董事會決議辦理現金減資案'))
            k = int(np.searchsorted(IDX.values, np.datetime64(d), 'right'))
            gs = k + int(rng.integers(80, 140)); ge = gs + 7
            if ge + 5 >= T:
                continue
            rr = float(rng.choice([0.1, 0.2, 0.3, 0.5]))
            prev = C[gs - 1, j]
            if prev <= PAR * rr + 1:
                continue
            ref = (prev - PAR * rr) / (1 - rr)
            C[gs:ge, j] = np.nan                           # 停止買賣
            factor = ref * (1 + rng.uniform(-0.03, 0.03)) / C[ge, j]   # 恢復日收盤＝參考價×(1±3%)，之後路徑等比例平移
            C[ge:, j] = np.round(C[ge:, j] * factor, 2)       # 每次修改立即取到 0.01，使 prev_close 與最終面板一致
            red_rows.append((IDX[ge], COLS[j], prev, ref, rr, IDX[gs]))
            sh_rows.append((COLS[j], IDX[gs], IDX[ge], rr))
    C = np.round(C, 2)
    CF0 = pd.DataFrame(C).ffill().to_numpy()
    O = np.round(np.vstack([CF0[:1], CF0[:-1]]) * (1 + rng.normal(0, 0.005, (T, N))), 2)
    for d, c, ref in zip([x[0] for x in red_rows], [x[1] for x in red_rows], [x[3] for x in red_rows]):
        t = int(np.searchsorted(IDX.values, np.datetime64(d))); j = int(np.flatnonzero(COLS == c)[0])
        O[t, j] = np.round(ref * (1 + rng.normal(0, 0.005)), 2)   # 恢復日開盤在參考價附近
    O[~np.isfinite(C)] = np.nan
    C[halt] = np.nan; O[halt] = np.nan
    C[MK == 0] = np.nan; O[MK == 0] = np.nan
    CF = pd.DataFrame(C).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    CHG = C - prevC
    red = pd.DataFrame(red_rows, columns=['date', 'code', 'prev_close', 'ref_price', 'r', 'gap_start'])
    di = {d: i for i, d in enumerate(IDX)}; ci = {c: j for j, c in enumerate(COLS)}
    for d, c in zip(red['date'], red['code']):
        t, j = di[d], ci[c]
        if np.isfinite(C[t, j]):
            CHG[t, j] = 0.0                                # 舊資料型態：恢復日漲跌價差 0
    exd = rng.random((T, N)) < 0.002                       # 合成除息：參考價＝前收×0.95
    CHG[exd & np.isfinite(C)] = C[exd & np.isfinite(C)] - prevC[exd & np.isfinite(C)] * 0.95
    VOL = rng.uniform(2e5, 5e6, (T, N)); VOL[~np.isfinite(C)] = np.nan
    AMT = VOL * np.nan_to_num(C, nan=0.0); AMT[~np.isfinite(C)] = np.nan
    # 合成發行股數月快照（月底）：恢復日起股數 ×(1−r)
    me = pd.DatetimeIndex(sorted(set(IDX.to_period('M').to_timestamp(how='end').normalize())))
    me = pd.DatetimeIndex([IDX[IDX <= m][-1] for m in me if (IDX <= m).any()])
    S = np.full((len(me), N), 1e8)
    for c, gs, ge, rr in sh_rows:
        j = ci[c]
        S[me >= ge, j] *= (1 - rr)
    sh = pd.DataFrame([(me[i], COLS[j], S[i, j]) for i in range(len(me)) for j in range(N)], columns=['date', 'code', 'issued_shares'])
    ev = pd.DataFrame(ev_rows, columns=['stock_id', 'date', 'time', 'subject'])
    ev = dedupe_first(ev)[['stock_id', 'date', 'time', 'subject', 'first']].reset_index(drop=True)
    D0 = dict(IDX=IDX, ci=ci, C=C, has_raw=np.isfinite(C) & (C > 0))
    halts = find_halts(D0, ev)
    split = pd.Timestamp('2015-08-24')
    official = red.loc[red['date'] >= split, ['date', 'code', 'ref_price']]
    rebuilt = rebuild_reduce(D0, halts, sh, official)
    CHG2 = CHG.copy()
    CHG2, info2 = cslib.reduce_fix_chg(IDX, COLS, C, CHG2, MK, official)
    CHG2, info3 = apply_reduce_ref(IDX, COLS, C, CHG2, rebuilt)
    D = dict(IDX=IDX, COLS=COLS, O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG2, MK=MK, INNOV=np.zeros((T, N), bool), info=dict(reduce=info2, reduce_rebuilt=info3))
    D = finish_prices(D)
    e = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    D['E50C'] = e; D['E50O'] = np.r_[e[0], e[:-1]] * (1 + rng.normal(0, 0.003, T)); D['E50O_raw'] = D['E50O'] / 2
    D['DISP_X'] = rng.random((T, N)) < 0.001; D['FD_X'] = rng.random((T, N)) < 0.0005; D['fd_first'] = '2015-01-05'
    D['common'] = np.array([c[0] != '0' and not c.startswith('91') for c in COLS])
    D['EV'] = ev; D['HALTS'] = halts; D['REBUILT'] = rebuilt
    D['SYN'] = dict(red=red, shares=sh, CHG_raw=CHG, official=official)
    return D


#@@VERBATIM:simulate,_bounds,win,bears,yearly,trade_stats,cell_report
