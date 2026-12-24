#!/usr/bin/env python3
"""N07b F-CAP 資金掃描（PREREG.txt 第十節）。不算、不輸出任何報酬、股票代號、名單或 off 起訖日；只輸出比例、次數與 C*。

用法：
  python3 -I -B fcap.py --dry [--seed 268]   合成資料、固定種子、獨立暫存目錄 scratchpad/n07b/dry/fcap；不讀任何真實資料。
  python3 -I -B fcap.py                      正式執行（須 CODE.sha256 相符、結果檔不存在、門禁全過）；結果寫本目錄
                                             FCAP_RESULT.json 與 CSTAR.txt；中間檔（面板快取）只放 scratchpad/n07b/fcap，結束後由執行者刪除。
門禁（正式）：PREREG.txt sha256＝PREREG.sha256＝登記值；資料檔 sha256 照 DATA_SOURCES_CHECK.md（營收 REV-N0、除權息 DIV-N0 逐檔、其餘逐檔）；
  封存 clone HEAD；CODE.sha256；FCAP_RESULT.json／CSTAR.txt 已存在即拒跑；K8；台北 08:00～08:50、18:15～19:10 拒跑；
  執行中實體記憶體 > 3GB 或進入上述時段即中止。每次執行（含拒跑、乾跑）追加一行 RUN_LOG.txt。
全帳 N、N_upper 讀 governance/trial_registry.csv 帳尾（只讀），寫進結果 meta，不寫死。"""
import sys, os, json, time, hashlib, argparse, threading, subprocess, csv, gc, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(HERE))
import fcaplib as F                                          # noqa: E402

SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/n07b')
PREREG_SHA = '1550f2195ff195846401d2e0d365e16163d9e7bb9c8c124afac6f8a6e357e3d4'
CLONE_HEAD = '3223a615bf5856b66ba644fc6707369cd642e836'
DATA_SHA = {                                                  # DATA_SOURCES_CHECK.md 第一節、第四節
    'REV-N0 營收（stlib.REV_CSV）': ('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'),
    'DIV-N0 除權息 SHA256SUMS': (str(ROOT / 'raw/twt49u/SHA256SUMS'), 'c767c566e892b64754a2f51dd775e64176222fb703a176df65d96fc0ff09392f'),
    '0050 官方含息': (str(ROOT / 'raw/e50_tr_official/etf_0050_tr.csv'), 'ecfdd7538becb4c2cbcc80626dd4e9e8e7a8426e92c5c9c1a85ab3a942f21e7c'),
    '減資事件': (str(ROOT / 'raw/twse_reduce/twse_reduce_events.csv'), '9044fa822fdcefa610232b08a79a1ed51a843f5e7d4e891af54f6b23ca2edd45'),
    '加權指數': (str(AG / 'integrate_o6/data/taiex_twii.csv'), '648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20'),
    '加權指數（cslib 路徑）': ('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv', '648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20'),
    '營收期限例外': (str(ROOT / 'raw/rev_deadline_exceptions/deadline_exceptions.csv'), 'c537ad07524d1f0f26de82a6a4d90589081497d1f0653e33aeb9698257520e33'),
    'INS15 名單': (str(ROOT / 'raw/rev_deadline_exceptions/ins15_list.csv'), 'deca13fcfee6c5206c6c96cc2ff0d72034cc46e0e52213a0b89936edbae9dc16'),
    '股票清單（產業、創新板）': ('/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv', '6edf1116538ee9d811710fe9f46a01009e5c948fcc7b77b170481afdb8046489'),
}
DISP_CSV = AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'universe_announce.csv'   # (iv) 處置名單；全額交割名單本機無 →「未排除」
LT_RES = AG / 'long_timing' / 'results.json'                  # K4：只取 main.D_MA200B.events 的日期與方向
LEDGER = ROOT / 'governance' / 'trial_registry.csv'
CODE_FILES = ('fcaplib.py', 'fcap.py', 'test_fcap.py')
OUT_JSON, OUT_CSTAR, RUN_LOG = 'FCAP_RESULT.json', 'CSTAR.txt', 'RUN_LOG.txt'
RSS_MAX_KB = 3_000_000
TPE = dt.timezone(dt.timedelta(hours=8))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def now_tpe():
    return dt.datetime.now(TPE)


def blocked_time(t=None):
    """台北 08:00～08:50、18:15～19:10 不跑重程式（PREREG 第十二節；09:30 之後的解讀見 FCAP_QUESTIONS.md Q6）。"""
    t = t or now_tpe(); m = t.hour * 60 + t.minute
    return (480 <= m < 530) or (1095 <= m < 1150)


def log_line(msg):
    with open(HERE / RUN_LOG, 'a', encoding='utf-8') as f:
        f.write(f'{now_tpe().strftime("%Y-%m-%d %H:%M:%S")} 台北｜{msg}\n')


def watchdog():
    def run():
        while True:
            try:
                rss = int([l for l in open('/proc/self/status') if l.startswith('VmRSS')][0].split()[1])
            except Exception:
                rss = 0
            if rss > RSS_MAX_KB or blocked_time():
                log_line(f'中止：RSS {rss} KB 或進入禁跑時段')
                os._exit(3)
            time.sleep(2)
    threading.Thread(target=run, daemon=True).start()


def k8():
    texts = {n: (HERE / n).read_text(encoding='utf-8') for n in CODE_FILES}
    hit = F.k8_scan(texts)
    assert not hit, f'K8 不過：{hit}'
    return True


def code_ok():
    want = {}
    for l in (HERE / 'CODE.sha256').read_text().split('\n'):
        if l.strip():
            h, n = l.split(None, 1); want[n.strip()] = h
    got = {n: sha(HERE / n) for n in CODE_FILES}
    return want == got, got


# ------------------------------------------------------------------ 核心：給定容量輸入，算全部資金格（真實與合成共用）
def scan(D):
    """D：EX（執行日）、seg、C、LIMUP、AMT、HAS（T×N）、elig[e]、score[cell][e]、order、e0[(c, s)]＝{w50, nav, held}、disp[e]（集合或 None）。"""
    res, med, med_cum, med_strict = {}, {}, {}, {}
    nsmall = {}
    for (c, s), E in sorted(D['e0'].items()):
        key = f'{c // 10000}萬|+{s}'
        res[key] = {}
        for cell in F.CELLS:
            bm, bc, bs, n_small, dhit = [], [], [], 0, 0
            for e in D['EX']:
                ok = D['elig'][e].copy()
                for j in E['held'][e]:
                    ok[j] = False
                if int(ok.sum()) < F.POOL_MIN:
                    n_small += 1; continue
                cand = F.pick(D['score'][cell][e], ok, D['order'])
                tgt_main = c * E['w50'][e] * F.HALF
                tgt_cum = E['nav'][e] * E['w50'][e] * F.HALF
                args = (D['C'][e], D['LIMUP'][e], D['AMT'][e], D['HAS'][e], cand)
                b = F.fill_basket(*args, tgt_main); b['seg'] = D['seg'][e]; bm.append(b)
                b2 = F.fill_basket(*args, tgt_cum); b2['seg'] = D['seg'][e]; bc.append(b2)
                b3 = F.fill_basket(*args, tgt_main, strict=True); b3['seg'] = D['seg'][e]; bs.append(b3)
                if D['disp'] is not None:
                    dhit += sum(1 for j in b['bought_idx'] if j in D['disp'][e])
            sm = F.summarize(bm, seg_of=True)
            sm['n_skipped_pool_lt20'] = n_small
            sm['disposal_hits_in_basket'] = dhit if D['disp'] is not None else '未排除'
            res[key][cell] = dict(main=sm, cumulative_nav=F.summarize(bc), strict=F.summarize(bs, seg_of=True))
            med[(c, s, cell)] = sm['median']; med_cum[(c, s, cell)] = res[key][cell]['cumulative_nav']['median']
            med_strict[(c, s, cell)] = res[key][cell]['strict']['median']
    cs = F.cstar(med)
    cs_cell = {x: F.cstar(med, cells=(x,)) for x in F.CELLS}
    cs_strict = F.cstar(med_strict)
    cs_cum = F.cstar(med_cum)
    sens = (cs_strict is None) or (cs is not None and abs(cs_strict - cs) > 500_000) or (cs is None)
    summary = dict(
        cstar=cs, cstar_per_cell=cs_cell, cstar_strict=cs_strict, cstar_cumulative_nav=cs_cum,
        sensitivity_flag=('容量對收盤成交量假設敏感' if (cs is not None and sens) else None),
        found=cs is not None,
        rule='最小 c 使 c、c+10、c+20、c+30 萬 × 位移 0～3 × 兩格的中位數都 ≥ 60%（32 個中位數）；c+30 萬 ≤ 500 萬',
        n_exec_days_train=len(D['EX']), n_off_segments_train=len(set(D['seg'].values())))
    return dict(summary=summary, grid=res)


# ------------------------------------------------------------------ 真實資料組裝
def taiex_state(path):
    t = pd.read_csv(path, parse_dates=['date']).sort_values('date')
    t = t[t.date != '2026-09-20'].reset_index(drop=True)                       # 與 N04／N07 實作逐行相同
    c = t.close.to_numpy(float)
    ma = pd.Series(c).rolling(200).mean().to_numpy()
    st = np.zeros(len(c), dtype=bool); first = int(np.argmax(~np.isnan(ma)))
    s = bool(c[first] >= ma[first])
    for i in range(first, len(c)):
        if s and c[i] < ma[i] * 0.98:
            s = False
        elif (not s) and c[i] > ma[i] * 1.02:
            s = True
        st[i] = s
    return pd.DatetimeIndex(t.date), st


def target_on(IDX, tdates, tstate):
    pos = np.searchsorted(tdates.values, pd.DatetimeIndex(IDX).values, side='left') - 1
    return np.where(pos >= 0, tstate[np.clip(pos, 0, None)], False).astype(bool)


def k4(tdates, tstate):
    ev_lt = [(e['date'], e['dir']) for e in json.loads(LT_RES.read_text())['main']['D_MA200B']['events']]
    ds = tdates.strftime('%Y-%m-%d').values
    tgt = np.r_[False, tstate[:-1]]
    i0 = int(np.searchsorted(ds, '2008-01-02'))
    ev = [(ds[i], 'entry' if tgt[i] else 'exit') for i in range(i0 + 1, len(ds)) if tgt[i] != tgt[i - 1]]
    return dict(n_ours=len(ev), n_long_timing=len(ev_lt), identical=bool(ev == ev_lt))


def gates_real():
    g = {}
    assert sha(HERE / 'PREREG.txt') == PREREG_SHA, 'PREREG sha256 不符'
    assert (HERE / 'PREREG.sha256').read_text().split()[0] == PREREG_SHA, 'PREREG.sha256 不符'
    g['prereg_sha256'] = PREREG_SHA
    for k, (p, h) in DATA_SHA.items():
        got = sha(p); assert got == h, f'資料雜湊不符：{k}'
        g[k] = got
    base = ROOT / 'raw/twt49u'
    n = 0
    for l in (base / 'SHA256SUMS').read_text().split('\n'):
        if l.strip():
            h, f = l.split(None, 1); assert sha(base / f.strip()) == h, f'DIV-N0 月檔不符：{f}'; n += 1
    g['DIV-N0 月檔逐檔相符'] = n
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    head = subprocess.run(['git', '-C', str(ROOT / 'raw/jb7k6295r7-bot_tw-stock-data'), 'cat-file', '--batch-check'], input='HEAD\n',
                          capture_output=True, text=True, env=env, check=True).stdout.split()[0]
    assert head == CLONE_HEAD, '封存 clone HEAD 不符'
    g['clone_head'] = head
    return g


def build_real():
    sys.path.insert(0, str(AG / 's140_sbl_signal'))
    import s140lib as B
    from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib
    tmp = SCR / 'fcap' / 'cache'; tmp.mkdir(parents=True, exist_ok=True)
    for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                      (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
        setattr(mod, attr, tmp)                                # 快取只放 scratchpad/n07b/fcap
    assert sha(stlib.REV_CSV) == DATA_SHA['REV-N0 營收（stlib.REV_CSV）'][1], 'stlib.REV_CSV 不是 REV-N0'
    assert Path(cslib.TWT49U_DIR) == ROOT / 'raw/twt49u/twse-exright'
    P, UA, UT, RT = B.load()                                   # 內含 P0 斷言
    meta = dict(P0=f'T{P.T}|N{P.N}|{P.IDX[-1].date()}', panel_cs_npz_sha256=sha(tmp / 'panel_cs.npz'))
    idx = pd.DatetimeIndex(P.IDX)
    lastb = lambda d: int(np.flatnonzero(idx < pd.Timestamp(d))[-1])
    TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
    tdates, tstate = taiex_state(DATA_SHA['加權指數'][0])
    meta['k4'] = k4(tdates, tstate); assert meta['k4']['identical'], 'K4 不符'
    ON = target_on(P.IDX, tdates, tstate)
    ym = idx.to_period('M'); month_end = np.r_[ym[1:] != ym[:-1], True]
    EX = F.exec_days(ON, month_end, TA, TB)
    seg = F.off_segment_ids(ON, EX)
    C, G = P.C, P.G
    HAS = np.isfinite(C) & (C > 0)
    nbar = np.cumsum(P.MK > 0, axis=0)
    elig, score = {}, {x: {} for x in F.CELLS}
    for e in EX:
        t = e - 1
        assert t - 252 >= 0
        elig[e] = F.eligible(UA[t], P.V60s[t], nbar[t], G[t], G[t - 21], G[t - 252])
        sc = F.scores(G[t], G[t - 21], G[t - 252])
        for x in F.CELLS:
            score[x][e] = sc[x]
    i2016 = lastb('2016-01-30') + 0
    meta['k6_n_eligible_2016_01_29_ge_50'] = bool(int(F.eligible(UA[i2016], P.V60s[i2016], nbar[i2016], G[i2016], G[i2016 - 21], G[i2016 - 252]).sum()) >= 50)
    order = np.argsort(np.array([str(c) for c in P.COLS]), kind='stable')
    # (iv) 處置名單：執行日 e 在處置期間內的欄序集合
    disp = None
    if DISP_CSV.exists():
        d = pd.read_csv(DISP_CSV, dtype={'code': str}, parse_dates=['start', 'end'])
        ci = {str(c): j for j, c in enumerate(P.COLS)}
        disp = {}
        for e in EX:
            de = idx[e]
            m = d[(d['start'] <= de) & (d['end'] >= de)]
            disp[e] = set(ci[c] for c in m['code'] if c in ci)
        meta['disposal_list'] = dict(file=str(DISP_CSV.relative_to(ROOT)), sha256=sha(DISP_CSV), start_min=str(d['start'].min().date()),
                                     start_max=str(d['start'].max().date()), full_delivery='未排除（本機無全額交割歷史名單）')
    # E0：每個資金格 × 位移
    e0 = {}
    for s in F.SHIFTS:
        S0 = s10lib.make_signal_s10(P, UT, RT, shift=s)
        for c in F.GRID:
            nav, lg, st = B.sim(P, S0, UT, cap=float(c))
            navf = nav.reindex(idx).to_numpy(); sf = st['stockfrac'].reindex(idx).to_numpy()
            if c == 1_000_000 and s == 0:
                D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]; T_ = B.TARGET
                okk = bool(abs(stlib.cagr(nav, D19, DE) - T_['since2019']) < 1e-9 and abs(stlib.cagr(nav, D0, DE) - T_['full']) < 1e-9
                           and abs(stlib.maxdd(nav, D0, DE) - T_['maxdd']) < 1e-9 and int((lg['why'] != 'open_end').sum()) == T_['n_closed']
                           and int(len(lg)) == T_['n_all'])
                meta['e0_100w_shift0_matches_official'] = okk
                assert okk, 'E0@100 萬與正式數字不符（K1 型）'
            ent, ext, jj, why = lg['ent_t'].to_numpy(), lg['exit_t'].to_numpy(), lg['j'].to_numpy(), lg['why'].to_numpy()
            held = {e: set(int(x) for x in jj[(ent <= e - 1) & ((ext > e - 1) | (why == 'open_end'))]) for e in EX}
            w50 = {e: float(1.0 - sf[e]) for e in EX}; navd = {e: float(navf[e]) for e in EX}
            assert all(np.isfinite(v) and 0 <= v <= 1 + 1e-9 for v in w50.values()), 'w50 異常'
            e0[(c, s)] = dict(w50=w50, nav=navd, held=held)
            del nav, lg, st
        del S0; gc.collect()
    D = dict(EX=EX, seg=seg, C=C, LIMUP=P.LIMUP, AMT=P.AMT, HAS=HAS, elig=elig, score=score, order=order, e0=e0, disp=disp)
    return D, meta, [str(c) for c in P.COLS]


# ------------------------------------------------------------------ 合成資料（--dry；不讀任何真實資料）
def build_dry(seed):
    rng = np.random.default_rng(seed)
    T, N = 420, 80
    codes = [f'S{j:03d}' for j in range(N)]
    ON = np.ones(T, bool); ON[300:330] = False; ON[360:400] = False
    month_end = np.zeros(T, bool); month_end[20::21] = True
    TA, TB = 280, 410
    EX = F.exec_days(ON, month_end, TA, TB); seg = F.off_segment_ids(ON, EX)
    C = np.exp(rng.normal(np.log(60), 0.8, size=(T, N)))
    HAS = rng.random((T, N)) > 0.03
    C[~HAS] = np.nan
    LIMUP = C * 1.1
    lim_mask = rng.random((T, N)) < 0.03; LIMUP[lim_mask] = C[lim_mask]
    AMT = np.exp(rng.normal(np.log(8e7), 1.2, size=(T, N)))
    G = np.cumprod(1 + rng.normal(0, 0.02, size=(T, N)), axis=0)
    UA = np.ones((T, N), bool); V60 = np.full((T, N), 5e7); nbar = np.tile(np.arange(1, T + 1)[:, None], (1, N))
    elig, score = {}, {x: {} for x in F.CELLS}
    for e in EX:
        t = e - 1
        elig[e] = F.eligible(UA[t], V60[t], nbar[t], G[t], G[t - 21], G[t - 252])
        sc = F.scores(G[t], G[t - 21], G[t - 252])
        for x in F.CELLS:
            score[x][e] = sc[x]
    order = np.argsort(np.array(codes), kind='stable')
    e0 = {}
    for s in F.SHIFTS:
        for c in F.GRID:
            w50 = {e: float(rng.uniform(0.4, 0.95)) for e in EX}
            nav = {e: float(c * rng.uniform(1.5, 3.0)) for e in EX}
            held = {e: set(int(x) for x in rng.choice(N, 5, replace=False)) for e in EX}
            e0[(c, s)] = dict(w50=w50, nav=nav, held=held)
    disp = {e: set(int(x) for x in rng.choice(N, 3, replace=False)) for e in EX}
    D = dict(EX=EX, seg=seg, C=C, LIMUP=LIMUP, AMT=AMT, HAS=HAS, elig=elig, score=score, order=order, e0=e0, disp=disp)
    return D, dict(dry=True, seed=seed, T=T, N=N), codes


# ------------------------------------------------------------------ 主程式
def ledger_meta():
    rows = list(csv.DictReader(open(LEDGER, encoding='utf-8')))
    seq, n, nu = F.ledger_tail(rows)
    return dict(ledger_tail_seq=seq, N=n, N_upper=nu, ledger_sha256=sha(LEDGER))


def write_outputs(outdir, out, codes):
    body = json.dumps(out['result'], ensure_ascii=False, indent=1)
    leak = F.leaks_codes(body, codes)
    assert not leak, f'輸出含股票代號，拒寫（{len(leak)} 個）'
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    (outdir / OUT_JSON).write_text(txt, encoding='utf-8')
    js = sha(outdir / OUT_JSON)
    cs = out['result']['summary']['cstar']
    (outdir / OUT_CSTAR).write_text(
        f'C*＝{cs if cs is not None else "找不到（整題停在 0 格）"}' + (f'（約 {cs // 10000} 萬元以上，以 2016～2021 股價計）' if cs else '') +
        f'\nFCAP_RESULT.json sha256 {js}\n', encoding='utf-8')
    return js, sha(outdir / OUT_CSTAR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true'); ap.add_argument('--seed', type=int, default=268)
    a = ap.parse_args()
    t0 = time.time()
    if a.dry:
        outdir = SCR / 'dry' / 'fcap' / f'seed{a.seed}'; outdir.mkdir(parents=True, exist_ok=True)
        for n in (OUT_JSON, OUT_CSTAR):
            if (outdir / n).exists():
                (outdir / n).unlink()                          # 只刪乾跑目錄內自己產生的兩個檔
        k8()
        D, meta, codes = build_dry(a.seed)
        out = dict(meta=dict(meta, code={n: sha(HERE / n) for n in CODE_FILES}), result=scan(D))
        js, cs = write_outputs(outdir, out, codes)
        log_line(f'--dry seed {a.seed}：完成，{time.time()-t0:.1f}s，輸出 {outdir}，json {js[:12]}')
        print('dry ok', outdir, js)
        return
    # 正式
    for n in (OUT_JSON, OUT_CSTAR):
        if (HERE / n).exists():
            log_line(f'拒跑：{n} 已存在'); sys.exit(f'拒跑：{n} 已存在')
    if blocked_time():
        log_line('拒跑：禁跑時段'); sys.exit('拒跑：台北 08:00～08:50 或 18:15～19:10')
    ok, got = code_ok()
    if not ok:
        log_line('拒跑：CODE.sha256 不符'); sys.exit('拒跑：CODE.sha256 不符')
    k8()
    g = gates_real()
    watchdog()
    log_line(f'正式開始：CODE {sha(HERE / "CODE.sha256")[:12]}')
    D, meta, codes = build_real()
    meta.update(gates=g, ledger=ledger_meta(), code=got, code_sha256_file=sha(HERE / 'CODE.sha256'))
    out = dict(meta=meta, result=scan(D))
    meta['seconds'] = round(time.time() - t0)
    js, cs = write_outputs(HERE, out, codes)
    log_line(f'正式完成：{meta["seconds"]}s，FCAP_RESULT.json {js}，CSTAR.txt {cs}，C*＝{out["result"]["summary"]["cstar"]}')
    print('done', js, cs, out['result']['summary'])


if __name__ == '__main__':
    main()
