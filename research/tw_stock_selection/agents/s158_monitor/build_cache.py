#!/usr/bin/env python3
"""S158 監測工具的延伸面板快取：決定性重建（D-183 B-1）。只讀主倉庫內的原始資料，不連網、不呼叫 git、不讀任何前推紀錄。

產物（＝S154 build_ext.py 的 cache_ext，S156／S158 歷史用的那一份；sha256 與 agents/s154_long_horizon/ext_panel_check.json、
GOLIVE.txt 第三節登記值相同才算成功）：
  panel_cs.npz        e631a671…   2005-01-03～2026-10-30，上市＋曾上市代號
  innov.npz           cbd2cf9b…   創新板旗標（到 2026-10-22）
  tw_revenue_ext.csv  7f6df7de…   月營收 2003-01～2026-09
  e50_ohlc.csv        81e8f981…   官方 0050 開高低收（2015-01-05 起）

重建鏈（逐段沿用原程式的邏輯，只把來源換成主倉庫內的封存、路徑改成參數）：
  第 1 段＝正式引擎面板（cslib.build_panel＋stlib.build_panel 的 0050 開高低收＋s4lib.innov_panel）：
        原本讀 raw/jb7k6295r7-bot_tw-stock-data 的 data/universe/daily（git blob）；這裡改讀同一份資料的 parquet 封存
        raw/tsd_extra/daily（各分檔 sha 對 _parts.tsv；只取 2026-10-30 以前；該段沒有任何改版，見 daily/_revisions.tsv）。
  第 2 段＝agents/s75_continuous_2008_2026/build_panel.py（2007～2015H1 用 raw/pre2015＋data_panel 補格，2015-01-05 起用第 1 段）。
  第 3 段＝agents/s154_long_horizon/build_ext.py（2005～2006 用 data_panel 補格；營收＝raw/tsd_extra/revenue_raw 的 2003～2004
        ＋策略用營收檔 raw/revenue_strategy/tw_revenue_ae3126d.csv.gz）。
中間產物也核對 sha（第 1 段＝scratchpad/s75/cache_is、第 2 段＝scratchpad/s75/cache_cont 當時的值），只記錄不擋；最終四檔不符就拒絕。

快取目錄：--cache-dir ＞ 環境變數 S158_CACHE_DIR ＞ 預設 <系統暫存區>/s158_cache/ext_v1（tempfile.gettempdir()）。
用法：python3 -I -B build_cache.py [--cache-dir DIR] [--verify-only] [--force]
  不存在就重建；已存在就只核對 sha。結束碼：0＝四檔 sha 都等於登記值；2＝不符或來源不符（不覆寫既有檔）。
峰值記憶體約 1.6GB；約 70 秒（2026-12-20 實測）。重建期間只寫 <快取目錄>/_build_<pid>，驗過才搬進快取目錄，失敗就整個刪掉。"""
import sys, os, io, gc, json, glob, re, shutil, hashlib, argparse, tempfile, time, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parent.parent                                   # research/tw_stock_selection
DAILY = RS / 'raw' / 'tsd_extra' / 'daily'
PRE2015 = RS / 'raw' / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz'
DATA_PANEL = RS / 'data_panel' / 'panel'
EARLY_REV = RS / 'raw' / 'tsd_extra' / 'revenue_raw' / 'first' / 'early' / 'revenue'
STRAT_REV = RS / 'raw' / 'revenue_strategy' / 'tw_revenue_ae3126d.csv.gz'

# ---- 登記值（不得改；改了就是另一份快取）
FINAL_SHA = {'panel_cs.npz': 'e631a6710c2b084089d0b40dce7bac6967e4002c5f42f0f3a0a41dcfa05e904e',
             'innov.npz': 'cbd2cf9b4af789d80c6c689364064547087a1d56ef7147065b373b2ae5753920',
             'tw_revenue_ext.csv': '7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6',
             'e50_ohlc.csv': '81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8'}
STAGE_SHA_FULL = {'is/panel_cs.npz': 'e88c2642758d21dbd4c8d32cedaad73dd3d3947249627fd1d5315a50c06fe1f5',   # 中間產物：只記錄，不擋
                  'is/innov.npz': '162d44bf9d19d4a3d5ae5504f5418c929adde2d3eda8910aee6ee8bc9d4a9a83',
                  'is/e50_ohlc.csv': '81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8',
                  'cont/panel_cs.npz': '77a6aeee7c54fcc5ea55667a51416be9a762d7b1336e3f35abdaf4dca0f37a5a',
                  'cont/innov.npz': '940ce4b1268077ca46acb8ac74ebaf5c8edde77c8050ecf2f623e3aeaa9771e0'}
SOURCE_SHA = {'raw/pre2015/asoul_twse_2007_2015H1.csv.gz': 'f41323f722f26b87069cc1871998f2f7e64134883b264c9f669eb4799d7c9534',
              'data_panel/panel/close_raw.parquet': 'f3b158eba86718466e8c5f1f9911212ea0f750f471859bbbc5f4bb7307406beb',
              'data_panel/panel/open.parquet': '9ff204fb1c5217329398a24a87247e7773540a87720f67c97c48ad011fbae2fc',
              'data_panel/panel/high.parquet': '92d8d7bcf8bad451d6affd303fb7aba3a058019446979a998420dde5892dc382',
              'data_panel/panel/value.parquet': 'd7280bb511d215ae783aa8cd1a654e9d6cc4736a686e8ab5e2f0a830585074b6',
              'data_panel/panel/ret.parquet': 'e32ffeba2c7ac16b6181dea146f087e088f5e666bf9567fe8aaa1f1664f24cf6',
              'raw/revenue_strategy/tw_revenue_ae3126d.csv.gz': 'dd86378273c140c7a6d98332fcd81a7bc12d82e9448487232306acec29dbbfab'}
STRAT_REV_CSV_SHA = '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'   # 解壓後＝ext_panel_check.json inputs_sha256.tw_revenue
EARLY_REV_DIGEST = '4c878ca9c0739f0f0b5b412bdfe20b9de7e9b335a04f2c796be37b78180e0ea2'      # 48 個 2003～2004 檔依檔名排序串接後的 sha256

OFFICIAL_LAST = pd.Timestamp('2026-10-30')               # 第 1 段（正式引擎面板）最後一天＝當時 D01 封存的最後一天
ENGINE_END = pd.Timestamp('2026-10-22')                  # cslib.END：創新板旗標只建到這一天
SEAM = pd.Timestamp('2015-01-05')
INNOV_PAT = re.compile(r'-(KY)?創$')                      # ＝s4lib.INNOV_PAT
KEYS = ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG')


class BuildError(Exception):
    code = 2


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def cache_dir(arg=None):
    if arg:
        return Path(arg)
    if os.environ.get('S158_CACHE_DIR'):
        return Path(os.environ['S158_CACHE_DIR'])
    return Path(tempfile.gettempdir()) / 's158_cache' / 'ext_v1'


def verify(d):
    """回傳 {檔名: (實際 sha 或 None, 是否相符)}。"""
    d = Path(d); out = {}
    for f, s in FINAL_SHA.items():
        got = sha_file(d / f) if (d / f).exists() else None
        out[f] = (got, got == s)
    return out


def _check_sources():
    bad = []
    for rel, s in SOURCE_SHA.items():
        p = RS / rel
        if not p.exists() or sha_file(p) != s:
            bad.append(rel)
    h = hashlib.sha256()
    files = sorted(glob.glob(str(EARLY_REV / '200[34]-*_*.csv.gz')))
    for f in files:
        h.update(Path(f).read_bytes())
    if len(files) != 48 or h.hexdigest() != EARLY_REV_DIGEST:
        bad.append('raw/tsd_extra/revenue_raw/first/early/revenue/200[34]-*（48 檔）')
    if bad:
        raise BuildError(f'原始資料不符或不存在：{bad}')


def _daily_parts(upto):
    """raw/tsd_extra/daily 中第一天 ≤ upto 的分檔（sha 對各年 _parts.tsv）。"""
    out = []
    for y in sorted(p for p in DAILY.iterdir() if p.is_dir() and p.name.isdigit()):
        t = pd.read_csv(y / '_parts.tsv', sep='\t', dtype=str)
        for r in t.itertuples(index=False):
            if pd.Timestamp(r[2]) <= upto:
                p = y / r[0]
                if sha_file(p) != r[4]:
                    raise BuildError(f'日 K 分檔 sha 不符：{p}')
                out.append(p)
    return out


# ---------------------------------------------------------------- 第 1 段：正式引擎面板（cslib.build_panel、stlib 的 0050、s4lib.innov_panel）
def stage_official(out):
    out.mkdir(parents=True, exist_ok=True)
    cols = ['date', 'code', 'name', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change']
    fr, etf, innov_rows = [], [], []
    for p in _daily_parts(OFFICIAL_LAST):
        d = pd.read_parquet(p, columns=cols)
        d['date'] = d['date'].astype(str).str[:10]
        d = d[d['date'] <= str(OFFICIAL_LAST.date())]
        # stlib.build_panel：每個日檔第一個 stock_id＝0050 的列 → 0050 開高低收
        z = d[d['code'] == '0050'].drop_duplicates('date', keep='first')
        etf.append(z[['date', 'open', 'high', 'low', 'close']].astype({'open': float, 'high': float, 'low': float, 'close': float}))
        # s4lib.innov_panel：日檔中 name 符合 -(KY)?創$ 的列（只到 cslib.END）
        nm = d['name'].astype(str).str.strip()
        hit = d[nm.str.contains('創', regex=False) & nm.map(lambda s: bool(INNOV_PAT.search(s))) & (d['date'] <= str(ENGINE_END.date()))]
        innov_rows.append(pd.DataFrame(dict(date=hit['date'], code=hit['code'], name=hit['name'].astype(str).str.strip())))
        # cslib.build_panel：四碼、非 0 開頭、上市／上櫃
        d = d[d['code'].str.fullmatch(r'[1-9]\d{3}') & d['market'].isin(['twse', 'tpex'])]
        fr.append(d.drop(columns=['name']))
    d = pd.concat(fr, ignore_index=True); del fr
    d['date'] = pd.to_datetime(d['date'])
    for c in ['open', 'high', 'low', 'close', 'volume', 'amount', 'change']:
        d[c] = pd.to_numeric(d[c], errors='coerce').astype(float)
    d = d.drop_duplicates(['date', 'code'], keep='last')
    d['mk'] = np.where(d['market'] == 'twse', 1.0, 2.0)
    piv = lambda c: d.pivot(index='date', columns='code', values=c).sort_index()
    C = piv('close'); IDX = C.index; COLS = C.columns
    if IDX[0] != SEAM or IDX[-1] != OFFICIAL_LAST:
        raise BuildError(f'第 1 段日期範圍不符：{IDX[0]}～{IDX[-1]}')
    arr = {k: piv(c).reindex(index=IDX, columns=COLS).to_numpy() for k, c in
           [('O', 'open'), ('H', 'high'), ('L', 'low'), ('VOL', 'volume'), ('AMT', 'amount'), ('CHG', 'change'), ('MK', 'mk')]}
    del d; gc.collect()
    np.savez_compressed(out / 'panel_cs.npz', IDX=IDX.values.astype('datetime64[ns]'), COLS=np.array(COLS, dtype=str), C=C.to_numpy(),
                        MK=np.nan_to_num(arr.pop('MK')).astype(np.int8), **arr)
    del arr, C; gc.collect()
    e = pd.concat(etf, ignore_index=True).sort_values('date', kind='stable')
    e.to_csv(out / 'e50_ohlc.csv', index=False)
    # innov：P.IDX＝面板截到 cslib.END、P.COLS＝面板欄
    pidx = IDX[IDX <= ENGINE_END]; di = {x.strftime('%Y-%m-%d'): i for i, x in enumerate(pidx)}
    ci = {c: j for j, c in enumerate(np.array(COLS, dtype=str))}
    A = np.zeros((len(pidx), len(ci)), bool); names = {}
    for r in pd.concat(innov_rows, ignore_index=True).itertuples(index=False):
        if r.code in ci and r.date in di:
            A[di[r.date], ci[r.code]] = True; names.setdefault(r.code, r.name)
    np.savez_compressed(out / 'innov.npz', A=A, IDX=np.asarray(pidx.values).astype('datetime64[ns]'), COLS=np.array(COLS, dtype=str),
                        codes=np.array(list(names.keys()), dtype=str), names=np.array(list(names.values()), dtype=str))
    return dict(T=int(len(IDX)), N=int(len(COLS)), e50_rows=int(len(e)), innov_cells=int(A.sum()))


# ---------------------------------------------------------------- 第 2 段：agents/s75_continuous_2008_2026/build_panel.py（逐行沿用）
def stage_s75(IS, OUT):
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(PRE2015, dtype={'code': str})
    d['date'] = pd.to_datetime(d['date'])
    traded = d['close'] > 0
    d.loc[traded & d['change'].isna(), 'change'] = 0.0
    IDX = pd.DatetimeIndex(sorted(d['date'].unique()))
    rd = lambda f: pd.read_parquet(DATA_PANEL / f).loc[IDX[0]:IDX[-1]]
    dc = rd('close_raw.parquet')
    if not dc.index.equals(IDX):
        raise BuildError('第 2 段：data_panel 日期與 pre2015 不一致')
    codes = sorted(set(d['code']) | set(dc.columns[dc.notna().any()]))
    ci = {c: j for j, c in enumerate(codes)}; di = {x: i for i, x in enumerate(IDX)}
    T, N = len(IDX), len(codes)
    A = {k: np.full((T, N), np.nan) for k in KEYS}
    ti = d['date'].map(di).to_numpy(); tj = d['code'].map(ci).to_numpy()
    for k, c in (('O', 'open'), ('H', 'high'), ('L', 'low'), ('C', 'close'), ('VOL', 'volume'), ('AMT', 'amount'), ('CHG', 'change')):
        A[k][ti, tj] = d[c].to_numpy(float)
    obs = np.zeros((T, N), bool); obs[ti, tj] = True
    del d
    dc = dc.reindex(columns=codes); do = rd('open.parquet').reindex(columns=codes); dh = rd('high.parquet').reindex(columns=codes)
    dv = rd('value.parquet').reindex(columns=codes); dr = rd('ret.parquet').reindex(columns=codes)
    fill = dc.notna().to_numpy() & ~obs
    C2 = dc.to_numpy(); r2 = dr.to_numpy()
    A['C'][fill] = C2[fill]; A['O'][fill] = do.to_numpy()[fill]; A['H'][fill] = dh.to_numpy()[fill]; A['AMT'][fill] = dv.to_numpy()[fill]
    with np.errstate(invalid='ignore', divide='ignore'):
        chg = C2 - C2 / (1 + r2)
    A['CHG'][fill] = np.where(np.isfinite(chg), np.round(chg, 4), np.nan)[fill]
    obs |= fill
    MKpre = obs.astype(np.int8)
    del dc, do, dh, dv, dr, C2, r2, chg, fill; gc.collect()
    z = np.load(IS / 'panel_cs.npz', allow_pickle=False)
    oidx = pd.DatetimeIndex(z['IDX']); ocols = np.array(z['COLS']); OMK = z['MK']
    npre = int((IDX < SEAM).sum())
    if not (oidx[0] == SEAM and IDX[npre] == SEAM and str(IDX[npre - 1].date()) == '2014-12-31' and str(IDX[-1].date()) == '2015-06-30'):
        raise BuildError('第 2 段：接縫日期不符')
    ever_tw = (OMK == 1).any(0)
    ALL = np.array(sorted(set(codes) | set(ocols[ever_tw])), dtype=str)
    ai = {c: j for j, c in enumerate(ALL)}
    TT = npre + len(oidx); NN = len(ALL)
    FIDX = IDX[:npre].append(oidx)
    if not (FIDX.is_monotonic_increasing and FIDX.is_unique):
        raise BuildError('第 2 段：日期不遞增或重複')
    jp = np.array([ai[c] for c in codes])
    osel = np.flatnonzero(np.array([c in ai for c in ocols])); jq = np.array([ai[ocols[j]] for j in osel])
    B = {}
    for k in KEYS:
        X = np.full((TT, NN), np.nan)
        X[:npre, jp] = A[k][:npre]
        X[npre:, jq] = z[k][:, osel]
        B[k] = X
        del A[k]
    MK = np.zeros((TT, NN), np.int8)
    MK[:npre, jp] = MKpre[:npre]; MK[npre:, jq] = OMK[:, osel]
    np.savez_compressed(OUT / 'panel_cs.npz', IDX=FIDX.values.astype('datetime64[ns]'), COLS=ALL, MK=MK, **B)
    del B, MK; gc.collect()
    shutil.copy2(IS / 'e50_ohlc.csv', OUT / 'e50_ohlc.csv')
    zi = np.load(IS / 'innov.npz', allow_pickle=False)
    nis = int((oidx <= ENGINE_END).sum())
    if not (zi['A'].shape == (nis, len(ocols)) and np.array_equal(zi['COLS'], ocols.astype(str)) and (pd.DatetimeIndex(zi['IDX']) == oidx[:nis]).all()):
        raise BuildError('第 2 段：創新板旗標與面板不一致')
    IN = np.zeros((npre + nis, NN), bool); IN[npre:, jq] = zi['A'][:, osel]
    np.savez_compressed(OUT / 'innov.npz', A=IN, IDX=FIDX[:npre + nis].values.astype('datetime64[ns]'), COLS=ALL, codes=zi['codes'], names=zi['names'])
    return dict(T=int(TT), N=int(NN))


# ---------------------------------------------------------------- 第 3 段：agents/s154_long_horizon/build_ext.py（逐行沿用）
def stage_s154(SRC, OUT):
    OUT.mkdir(parents=True, exist_ok=True)
    A0, A1 = '2005-01-03', '2006-12-29'
    z = np.load(SRC / 'panel_cs.npz', allow_pickle=False); idx = pd.DatetimeIndex(z['IDX']); cols = np.array(z['COLS']).astype(str)
    if str(idx[0].date()) != '2007-01-02':
        raise BuildError('第 3 段：第 2 段面板起日不是 2007-01-02')
    rd = lambda f: pd.read_parquet(DATA_PANEL / f).loc[A0:A1]
    dc = rd('close_raw.parquet'); keep = dc.columns[dc.notna().any()]
    dc = dc[keep]; do = rd('open.parquet')[keep]; dh = rd('high.parquet')[keep]; dv = rd('value.parquet')[keep]; dr = rd('ret.parquet')[keep]
    pidx = dc.index
    if not ((str(pidx[0].date()), str(pidx[-1].date())) == (A0, A1) and pidx[-1] < idx[0]):
        raise BuildError('第 3 段：data_panel 2005～2006 日期不符')
    ALL = np.array(sorted(set(cols) | set(keep)), dtype=str); ai = {c: j for j, c in enumerate(ALL)}
    jo = np.array([ai[c] for c in cols]); jp = np.array([ai[c] for c in keep]); n0 = len(pidx); TT = n0 + len(idx); NN = len(ALL)
    C2 = dc.to_numpy(float); r2 = dr.to_numpy(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        chg = C2 - C2 / (1 + r2)
    pre = dict(C=C2, O=do.to_numpy(float), H=dh.to_numpy(float), AMT=dv.to_numpy(float), CHG=np.where(np.isfinite(chg), np.round(chg, 4), np.nan))
    B = {}
    for k in KEYS:
        X = np.full((TT, NN), np.nan)
        if k in pre:
            X[:n0, jp] = np.where(np.isfinite(C2), pre[k], np.nan)
        X[n0:, jo] = z[k]; B[k] = X
    MK = np.zeros((TT, NN), np.int8); MK[:n0, jp] = np.isfinite(C2).astype(np.int8); MK[n0:, jo] = z['MK']
    FIDX = pidx.append(idx)
    if not (FIDX.is_monotonic_increasing and FIDX.is_unique):
        raise BuildError('第 3 段：日期不遞增或重複')
    np.savez_compressed(OUT / 'panel_cs.npz', IDX=FIDX.values.astype('datetime64[ns]'), COLS=ALL, MK=MK, **B)
    del B, MK, z; gc.collect()
    shutil.copy2(SRC / 'e50_ohlc.csv', OUT / 'e50_ohlc.csv')
    zi = np.load(SRC / 'innov.npz', allow_pickle=False)
    if not np.array_equal(zi['COLS'].astype(str), cols):
        raise BuildError('第 3 段：創新板旗標欄位不符')
    IN = np.zeros((n0 + zi['A'].shape[0], NN), bool); IN[n0:, jo] = zi['A']
    np.savez_compressed(OUT / 'innov.npz', A=IN, IDX=np.r_[pidx.values.astype('datetime64[ns]'), zi['IDX']], COLS=ALL, codes=zi['codes'], names=zi['names'])
    # ---- 營收合併檔
    r = pd.read_csv(STRAT_REV, dtype=str)
    if r['month'].min() != '2005-01-01':
        raise BuildError('策略用營收檔起月不是 2005-01')
    fr = []
    for f in sorted(glob.glob(str(EARLY_REV / '200[34]-*_*.csv.gz'))):
        d = pd.read_csv(f, dtype=str); mk0 = Path(f).name.split('_')[1].split('.')[0]; mk = {'twse': 'sii', 'tpex': 'otc'}[mk0]
        if not (d['market'] == mk0).all():
            raise BuildError(f'早期營收檔市場欄不符：{f}')
        fr.append(pd.DataFrame(dict(month=d['period'] + '-01', market=mk, code=d['stock_id'], name=d['name'], revenue_k_twd=d['當月營收'])))
    ea = pd.concat(fr, ignore_index=True)
    if not (ea['month'].min() == '2003-01-01' and ea['month'].max() == '2004-12-01') or ea.duplicated(['month', 'market', 'code']).any():
        raise BuildError('早期營收檔範圍不符或有重複')
    m = pd.concat([ea, r], ignore_index=True)[list(r.columns)]; m.to_csv(OUT / 'tw_revenue_ext.csv', index=False)
    return dict(T=int(TT), N=int(NN), rev_rows=int(len(m)))


def _strategy_rev_ok():
    import gzip
    h = hashlib.sha256()
    with gzip.open(STRAT_REV, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest() == STRAT_REV_CSV_SHA


def build(dest, keep_intermediate=False):
    """重建到 dest。成功（四檔 sha 都等於登記值）才搬進 dest；否則刪掉暫存並 raise BuildError。回傳報告 dict。"""
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    _check_sources()
    if not _strategy_rev_ok():
        raise BuildError('策略用營收檔解壓後 sha 不符')
    tmp = dest / f'_build_{os.getpid()}'
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        info = {}
        info['stage1'] = stage_official(tmp / 'is'); gc.collect()
        info['stage2'] = stage_s75(tmp / 'is', tmp / 'cont'); gc.collect()
        info['stage3'] = stage_s154(tmp / 'cont', tmp / 'ext'); gc.collect()
        info['stage_sha'] = {k: dict(got=sha_file(tmp / k), registered=v, same=sha_file(tmp / k) == v) for k, v in STAGE_SHA_FULL.items()}
        got = verify(tmp / 'ext')
        info['final_sha'] = {f: dict(got=g, registered=FINAL_SHA[f], same=ok) for f, (g, ok) in got.items()}
        if not all(ok for _, ok in got.values()):
            raise BuildError(f'重建結果與登記的 sha 不符：{[f for f, (g, ok) in got.items() if not ok]}；{json.dumps(info, ensure_ascii=False)}')
        for f in FINAL_SHA:
            os.replace(tmp / 'ext' / f, dest / f)
        info.update(dest=str(dest), runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
        return info
    finally:
        if not keep_intermediate and tmp.exists():
            shutil.rmtree(tmp)


def ensure(dest=None):
    """快取不存在（任一檔缺）→ 重建；存在但 sha 不符 → BuildError（不覆寫）。回傳 (目錄, 是否重建了, 報告)。"""
    dest = cache_dir(dest)
    v = verify(dest)
    present = [f for f, (g, ok) in v.items() if g is not None]
    if all(ok for _, ok in v.values()):
        return dest, False, None
    if present and any(not ok for f, (g, ok) in v.items() if g is not None):
        raise BuildError(f'快取 {dest} 的檔案 sha 不符：{[f for f, (g, ok) in v.items() if g is not None and not ok]}（不覆寫；請人查原因或換空目錄重建）')
    return dest, True, build(dest)


def main(argv=None):
    ap = argparse.ArgumentParser(description='S158 延伸面板快取：決定性重建與 sha 核對')
    ap.add_argument('--cache-dir', default=None); ap.add_argument('--verify-only', action='store_true')
    ap.add_argument('--force', action='store_true', help='一律重建到 <快取目錄>（既有檔若 sha 相符會被同內容覆蓋；不符則拒絕）')
    ap.add_argument('--keep-intermediate', action='store_true')
    a = ap.parse_args(argv)
    d = cache_dir(a.cache_dir)
    try:
        if a.verify_only:
            v = verify(d); ok = all(x for _, x in v.values())
            print(json.dumps(dict(cache_dir=str(d), files={f: dict(got=g, same=x) for f, (g, x) in v.items()}, all_same=ok), ensure_ascii=False, indent=1))
            return 0 if ok else 2
        if a.force:
            v = verify(d)
            if any(g is not None and not ok for g, ok in v.values()):
                raise BuildError(f'快取 {d} 有 sha 不符的檔；不覆寫')
            res = dict(rebuilt=True, report=build(d, a.keep_intermediate))
        else:
            dd, rebuilt, rep = ensure(d)
            res = dict(rebuilt=rebuilt, report=rep, cache_dir=str(dd))
    except BuildError as e:
        print(json.dumps(dict(result='refused', reason=str(e)), ensure_ascii=False))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main())
