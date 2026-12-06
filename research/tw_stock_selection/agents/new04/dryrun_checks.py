#!/usr/bin/env python3
"""NEW-04 乾跑不變式檢查（只用 evlib.make_synth 合成資料與手寫小例子；不讀任何真實價格、0050、SURGE）。
python3 -I -B dryrun_checks.py → dry/dryrun_checks_log.txt（追加）。全部通過才可定版。"""
import sys, io, contextlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evlib as L  # noqa: E402
import uslib_orig_copy as O  # noqa: E402

RES = []


def ck(name, cond, info=''):
    RES.append((name, bool(cond), info))
    print(('PASS ' if cond else 'FAIL ') + name + (f'  [{info}]' if info else ''))


def main():
    D = L.make_synth()
    IDX, ci, COLS = D['IDX'], D['ci'], D['COLS']
    red = D['SYN']['red']; T = len(IDX)
    di = {d: i for i, d in enumerate(IDX)}
    U = L.universe(D)

    # ---- 1. 引擎逐字相同：evlib.simulate 與原檔 simulate 在同一組輸入逐位相同
    sig, rank, det = L.sig_ev(D, U, D['EV'], 'all')
    ban = np.zeros_like(sig); ban[:, 3] = True
    for kw in [dict(H=20), dict(H=60, cost='x2'), dict(H=120, idle='cash'), dict(H=120, ban=ban), dict(H=60, cost='zero', extend=True)]:
        H = kw.pop('H')
        a = L.simulate(D, sig, rank, H, L.STOP_NONE, capital=1e7, slots=L.SLOTS, **kw)
        b = O.simulate(D, sig, rank, H, L.STOP_NONE, capital=1e7, slots=L.SLOTS, **kw)
        same = np.array_equal(a[0].to_numpy(), b[0].to_numpy(), equal_nan=True) and a[1].equals(b[1]) and a[2] == b[2]
        ck(f'引擎逐位相同 H={H} {kw if kw else ""}'.replace('array', ''), same)
    D2 = {k: v for k, v in D.items() if k in ('IDX', 'COLS', 'O', 'C', 'VOL', 'AMT', 'CHG', 'MK', 'INNOV')}
    D2['info'] = {}
    f1 = L.finish_prices(dict(D2)); f2 = O.finish_prices(dict(D2))
    ck('finish_prices 逐位相同', all(np.array_equal(f1[k], f2[k], equal_nan=True) for k in ('R', 'REF', 'LIMUP', 'LIMDN', 'G')))

    # ---- 2. 停止買賣期與參考價
    nav, lg, st = L.simulate(D, sig, rank, 120, L.STOP_NONE, capital=1e7)
    halt_mask = np.zeros((T, len(COLS)), bool)
    for d, c, gs in zip(red['date'], red['code'], red['gap_start']):
        halt_mask[di[gs]:di[d], ci[c]] = True
    ent_ok = all(np.isfinite(D['O'][e, j]) for e, j in zip(lg['ent_t'], lg['j']))
    ex = lg[~lg['why'].isin(['open_end', 'delist'])]
    exit_ok = all(np.isfinite(D['O'][x, j]) and D['O'][x, j] > 0 for x, j in zip(ex['exit_t'], ex['j']))
    ck('進場日都有開盤價（停止買賣日不買）', ent_ok, f'{len(lg)} 筆')
    ck('出場日都有開盤價（停止買賣日不賣）', exit_ok, f'{len(ex)} 筆')
    in_halt = sum(halt_mask[e, j] for e, j in zip(lg['ent_t'], lg['j'])) + sum(halt_mask[x, j] for x, j in zip(ex['exit_t'], ex['j']))
    ck('沒有任何成交落在合成停止買賣期間', in_halt == 0)
    ck('停止買賣期間日報酬＝0（估值凍結）', np.all(D['R'][halt_mask] == 0.0), f'{int(halt_mask.sum())} 格')
    # 到期日落在停止期 → 延到恢復日（或之後）開盤
    hs = {(c, di[gs]): di[d] for d, c, gs in zip(red['date'], red['code'], red['gap_start'])}
    n_cross = 0; bad = 0
    for j, e, x, w in zip(lg['j'], lg['ent_t'], lg['exit_t'], lg['why']):
        due = e + 120
        for (c, a), b in hs.items():
            if ci[c] == j and a <= due < b and w == 'time':
                n_cross += 1
                bad += int(not (x >= b))
    ck('到期日落在停止期的交易延到恢復買賣日（含）之後才賣', n_cross > 0 and bad == 0, f'{n_cross} 筆跨停止期到期')
    st_ok = st['sell_defer_noopen'] > 0
    ck('引擎有記錄「無開盤價延後賣」', st_ok, str(st['sell_defer_noopen']))
    # 恢復日：日報酬＝收盤÷真參考價−1、參考價＝真參考價、漲跌停以參考價計算
    errs, lim_bad, ref_bad, jump_raw = [], 0, 0, []
    raw = D['SYN']['CHG_raw']
    rb_ok = D['REBUILT'].set_index(['code', 'date'])['ok'].to_dict() if len(D['REBUILT']) else {}
    for d, c, prev, ref in zip(red['date'], red['code'], red['prev_close'], red['ref_price']):
        t, j = di[d], ci[c]
        if not np.isfinite(D['C'][t, j]):
            continue
        if d < L.REDUCE_OFFICIAL_FROM and not rb_ok.get((c, d), False):
            continue
        errs.append(abs((1 + D['R'][t, j]) / (D['C'][t, j] / ref) - 1))
        ref_bad += int(abs(D['REF'][t, j] / ref - 1) > 1e-6)
        lim = 0.07 if d < L.LIM_CUT else 0.10
        u, dn = L.limits(np.array([ref]), lim)
        lim_bad += int(abs(D['LIMUP'][t, j] - u[0]) > 1e-9 or abs(D['LIMDN'][t, j] - dn[0]) > 1e-9)
        jump_raw.append(D['C'][t, j] / prev - 1)
    ck('恢復日含息日報酬＝收盤÷參考價−1（官方段＋重建段）', len(errs) > 20 and max(errs) < 1e-6, f'{len(errs)} 件，最大相對誤差 {max(errs):.2e}')
    ck('恢復日參考價 REF＝真參考價', ref_bad == 0)
    ck('恢復日漲跌停價以參考價計算', lim_bad == 0)
    ck('恢復日 |日報酬| ≤ 漲跌幅（沒有假跳升）', all(abs(D['R'][di[d], ci[c]]) <= 0.105 for d, c in zip(red['date'], red['code']) if np.isfinite(D['C'][di[d], ci[c]])))
    ck('對照：原始價格在恢復日確有大跳升（檢查有鑑別力）', np.mean(np.abs(jump_raw)) > 0.05, f'平均 |收盤÷停止前收盤−1|＝{np.mean(np.abs(jump_raw)):.3f}')
    # 未修正（舊資料：漲跌價差 0）→ 日報酬 0
    D3 = {k: v for k, v in D.items() if k in ('IDX', 'COLS', 'O', 'C', 'VOL', 'AMT', 'MK', 'INNOV')}
    D3['CHG'] = raw; D3['info'] = {}
    F3 = L.finish_prices(D3)
    r0 = [F3['R'][di[d], ci[c]] for d, c in zip(red['date'], red['code']) if np.isfinite(D['C'][di[d], ci[c]])]
    ck('未修正的舊資料型態：恢復日日報酬記 0（不會有假跳升，但抹掉當天漲跌）', np.all(np.array(r0) == 0.0))
    # 重建參考價＝真參考價
    rb = D['REBUILT']; m = red.set_index(['code', 'date'])['ref_price']
    rel = [abs(r / m[(c, d)] - 1) for c, d, r, ok in zip(rb['code'], rb['date'], rb['ref_price'], rb['ok']) if ok and (c, d) in m.index]
    ck('發行股數重建的參考價＝合成真參考價', len(rel) > 10 and max(rel) < 1e-9, f'{len(rel)} 件')
    ck('官方段（2015-08-24 起）不重建', (rb['date'] < L.REDUCE_OFFICIAL_FROM).all())
    # 財富守恆：1,000 股、停止前 17 元、減資 40%：600 股×參考價＋退款 4,000＝17,000
    prev, r = 17.0, 0.4; ref = (prev - L.PAR * r) / (1 - r)
    ck('財富守恆恆等式（600 股×參考價＋退款＝1,000 股×停止前收盤）', abs(1000 * (1 - r) * ref + 1000 * L.PAR * r - 1000 * prev) < 1e-9, f'參考價 {ref:.4f}')
    # 不合格的重建 → 不動面板
    tab = pd.DataFrame([(red['code'].iloc[0], red['date'].iloc[0], 999.0, 0.3, False, 'rebuilt')], columns=['code', 'date', 'ref_price', 'r', 'ok', 'src'])
    # 模擬 cslib 規則 (b)：恢復日漲跌價差被改成 收盤 − 停止前收盤（把機械跳升記成報酬）
    rawb = raw.copy(); CFx = pd.DataFrame(D['C']).ffill().to_numpy()
    for d, c, gs in zip(red['date'], red['code'], red['gap_start']):
        t, j = di[d], ci[c]
        if np.isfinite(D['C'][t, j]):
            rawb[t, j] = D['C'][t, j] - CFx[di[gs] - 1, j]
    c0, d0 = red['code'].iloc[0], red['date'].iloc[0]
    tab = pd.DataFrame([(c0, d0, 999.0, 0.3, False, 'rebuilt')], columns=['code', 'date', 'ref_price', 'r', 'ok', 'src'])
    C2, inf = L.apply_reduce_ref(IDX, COLS, D['C'], rawb, tab)
    t0_, j0_ = di[d0], ci[c0]
    others = np.ones(C2.shape, bool); others[t0_, j0_] = False
    ck('重建不合格 → 恢復日漲跌價差設 0（日報酬 0）、其他格不動', C2[t0_, j0_] == 0.0 and inf['n_failed_set_zero'] == 1
       and np.array_equal(C2[others], rawb[others], equal_nan=True))
    tab2 = red[['code', 'date', 'ref_price']].assign(r=np.nan, ok=True, src='x')
    C3, _ = L.apply_reduce_ref(IDX, COLS, D['C'], rawb, tab2)
    D5 = {k: v for k, v in D.items() if k in ('IDX', 'COLS', 'O', 'C', 'VOL', 'AMT', 'MK', 'INNOV')}; D5['CHG'] = C3; D5['info'] = {}
    F5 = L.finish_prices(D5)
    e5 = [abs((1 + F5['R'][di[d], ci[c]]) / (D['C'][di[d], ci[c]] / ref) - 1) for d, c, ref in zip(red['date'], red['code'], red['ref_price']) if np.isfinite(D['C'][di[d], ci[c]])]
    ck('規則 (b) 型的假跳升會被參考價修正蓋掉', max(e5) < 1e-9, f'{len(e5)} 件')
    tab3 = pd.DataFrame([(c0, d0, 12.3, np.nan, True, 'official_tail')], columns=['code', 'date', 'ref_price', 'r', 'ok', 'src'])
    off_t = pd.DataFrame([(d0, c0, 12.3)], columns=['date', 'code', 'ref_price'])
    D0t = dict(IDX=IDX, ci=ci, C=D['C'], has_raw=np.isfinite(D['C']) & (D['C'] > 0))
    hh = D['HALTS'][(D['HALTS']['code'] == c0) & (D['HALTS']['gap_end'] == d0)]
    rbt = L.rebuild_reduce(D0t, hh, D['SYN']['shares'], off_t)
    ck('2015-08 前有官方參考價者（tail）直接採用官方值', d0 >= L.REDUCE_OFFICIAL_FROM or (len(rbt) == 1 and rbt['src'].iloc[0] == 'official_tail' and rbt['ref_price'].iloc[0] == 12.3))
    # 重建合格檢查會擋下離譜的比例（r 錯 → 恢復日超出漲跌幅）
    sh_bad = D['SYN']['shares'].copy()
    sh_bad.loc[(sh_bad['code'] == c0) & (sh_bad['date'] >= d0), 'issued_shares'] *= 0.5
    D0 = dict(IDX=IDX, ci=ci, C=D['C'], has_raw=np.isfinite(D['C']) & (D['C'] > 0))
    rbb = L.rebuild_reduce(D0, D['HALTS'][D['HALTS']['code'] == c0], sh_bad, D['SYN']['official'])
    row = rbb[rbb['date'] == d0]
    ck('股數錯誤時重建檢查判不合格', (len(row) == 0 and d0 >= L.REDUCE_OFFICIAL_FROM) or (len(row) == 1 and not bool(row['ok'].iloc[0])), str(row.to_dict('records')))
    # 缺口偵測與合成停止期一致
    hk = set(zip(D['HALTS']['code'], D['HALTS']['gap_end']))
    hit = sum((c, d) in hk for c, d in zip(red['code'], red['date']))
    ck('停止買賣缺口偵測找到合成停止期', hit >= 0.9 * len(red), f'{hit}/{len(red)}')

    # ---- 3. 事件、時點、股池
    ck('進場日嚴格晚於發布日', (det['entry_date'] > det['pub_date']).all(), f'{len(det)} 件')
    ck('訊號只出現在股池內', not (sig & ~U).any())
    ck('每筆交易的訊號日都有訊號', all(sig[t, j] for t, j in zip(lg['sig_t'], lg['j'])))
    ck('交易在訊號日次一交易日開盤進場', (lg['ent_t'] == lg['sig_t'] + 1).all())
    sf, _, _ = L.sig_ev(D, U, D['EV'], 'first')
    ck('首次條件是全部事件的子集合', not (sf & ~sig).any() and sf.sum() < sig.sum(), f'{int(sf.sum())}/{int(sig.sum())}')
    # 手寫：分類規則
    pos = ['公告本公司董事會決議辦理現金減資案', '本公司董事會決議進行現金減資作業', '公告本公司董事會決議辦理現金減資退還股款案', '董事會通過現金減資案']
    neg = ['公告本公司董事會決議辦理減資彌補虧損', '本公司辦理現金減資致債權人公告', '公告本公司訂定現金減資基準日', '代子公司公告董事會決議現金減資事宜',
           '公告本公司辦理現金減資完成實收資本額變更登記', '公告本公司董事會決議不繼續辦理現金減資案', '本公司董事會決議減資']
    cs = L.classify_subjects(pd.Series(pos + neg))
    ck('主旨分類：正例全收、反例全排除', cs[:len(pos)].all() and not cs[len(pos):].any(), str(cs.tolist()))
    # 手寫：去重與首次
    ev = pd.DataFrame({'stock_id': ['1111'] * 5 + ['2222'], 'date': pd.to_datetime(['2010-03-01', '2010-05-01', '2011-03-01', '2013-03-01', '2017-03-01', '2010-03-01']),
                       'time': [''] * 6, 'subject': [''] * 6})
    dd = L.dedupe_first(ev)
    exp_dates = ['2010-03-01', '2011-03-01', '2013-03-01', '2017-03-01', '2010-03-01']
    ck('180 日去重', [str(x.date()) for x in dd['date']] == exp_dates, str(dd['date'].dt.date.tolist()))
    ck('首次（前 1,095 日無事件）判定', dd['first'].tolist() == [True, False, False, True, True], str(dd['first'].tolist()))

    # ---- 4. 其他
    pe = L.pool_excess(D, U, lg)
    ck('同池對照可計算', len(pe) == len(lg) and np.isfinite(pe['excess']).all())
    x = np.r_[np.ones(10), -np.ones(10)] + 0.5
    tt = L.clustered_t(x, pd.date_range('2010-01-01', periods=20, freq='15D'))
    ck('叢集 t 有限值', np.isfinite(tt), f'{tt:.3f}')
    nosig = np.zeros_like(sig)
    nv, _, _ = L.simulate(D, nosig, rank, 20, L.STOP_NONE, capital=1e7, idle='cash')
    ck('無訊號＋閒置現金 → 淨值恆等於本金', np.allclose(nv.to_numpy(), 1e7))
    # D4 禁買：禁掉某筆交易的持有期間 → 該筆不再出現
    top = lg.sort_values('pnl', ascending=False).iloc[0]
    bm = np.zeros_like(sig); bm[int(top['sig_t']):int(top['exit_t']) + 1, int(top['j'])] = True
    _, lg2, _ = L.simulate(D, sig, rank, 120, L.STOP_NONE, capital=1e7, ban=bm)
    ck('D4 禁買遮罩：被禁的交易消失', not ((lg2['j'] == top['j']) & (lg2['ent_t'] == top['ent_t'])).any())
    ck('引擎淨值全為有限值且 > 0', np.isfinite(nav.to_numpy()).all() and (nav > 0).all())

    n_ok = sum(r[1] for r in RES)
    return n_ok, len(RES)


if __name__ == '__main__':
    (HERE / 'dry').mkdir(exist_ok=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        n_ok, n = main()
    txt = buf.getvalue() + f'\n合計 {n_ok}/{n} 通過（{pd.Timestamp.now("UTC")}）\n'
    print(txt)
    with open(HERE / 'dry/dryrun_checks_log.txt', 'a') as f:
        f.write('=' * 80 + '\n' + txt)
    sys.exit(0 if n_ok == n else 1)
