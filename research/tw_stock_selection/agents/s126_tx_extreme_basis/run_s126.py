#!/usr/bin/env python3
"""S126 台指期逆價差極端後做多。用法：python3 -I -B run_s126.py {check|prereg|train|validate} [--dryrun 輸出資料夾]
  check    → data_check.json（只做資料結構與時點檢查；凡牽涉報酬／價差數值的統計只用 2021-12-31 以前）
  prereg   → PREREG.json＋PREREG.sha256
  train    → results_train.json、FROZEN.json＋FROZEN.sha256（資料在讀入時就截到 2021-12-31）
  validate → results.json（已存在就拒跑；只跑一次）。--dryrun：把驗證流程套在訓練期（2019～2021），輸出到指定暫存資料夾，只為測程式。"""
import sys, json, math, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s126lib as L

CUT_TRAIN = L.TRAIN[1]
CODE = ['s126lib.py', 'run_s126.py']


def dump(o, p):
    Path(p).write_text(json.dumps(L.rnd(o, 5), ensure_ascii=False, indent=1), encoding='utf-8')


def code_sha():
    return {f: L.sha(HERE / f) for f in CODE}


def data_sha():
    fs = sorted(L.TWT49U.glob('*/*.csv.gz'))
    import hashlib
    h = hashlib.sha256()
    for f in fs:
        h.update(f.name.encode()); h.update(f.read_bytes())
    return {'tx_official_rows': L.sha(L.TX_OFF), 'taiex': L.sha(L.TAIEX), 'twt49u_all_files_combined': h.hexdigest(), 'twt49u_n_files': len(fs)}


def peak_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


# ================================================================ check
def do_check():
    out = {'id': 'S126', 'written_at': '2026-12-04', 'rule': '本檔只做資料結構與時點檢查。凡用到價差數值或報酬的統計，一律只用 2021-12-31 以前（訓練期）。'}
    a = L.load_tx(None)
    days = pd.DatetimeIndex(np.sort(a['date'].unique()))
    out['tx'] = {'file': str(L.TX_OFF), 'what': '期交所 TX 日盤（一般交易時段）逐契約原始列；本機既有（tx-flow-trend-backtest/source_audits）',
                 'first': str(days[0].date()), 'last': str(days[-1].date()), 'n_days': int(len(days)), 'n_rows': int(len(a)),
                 'n_contracts': int(a['contract'].nunique()), 'rows_open_or_close_missing': int((a['open'].isna() | a['close'].isna()).sum())}
    b = pd.read_csv(L.TX_ALLC, encoding='utf-8-sig', parse_dates=['date'])
    j = a.merge(b, on=['date', 'contract'], how='inner', suffixes=('', '_b'))
    both = j['close'].notna()
    out['tx']['crosscheck_vs_input_all_contracts'] = {'rows_all_contracts': int(len(b)), 'rows_matched': int(len(j)),
                                                       'close_diff_rows(兩邊都有價)': int((j.loc[both, 'close'] != j.loc[both, 'close_b']).sum()),
                                                       'open_diff_rows(兩邊都有價)': int((j.loc[both & j['open'].notna(), 'open'] != j.loc[both & j['open'].notna(), 'open_b']).sum()),
                                                       'note': 'all_contracts.csv 自 2016-10-05 起；本題改用原始列是為了多 2016-01-04～2016-10-04 這 182 個交易日當暖身與訓練。'}
    exp = L.expiry_table(a)
    ld = a.groupby('contract')['date'].max(); end = a['date'].max()
    done = ld[ld < end]
    rule = pd.Series({c: L.third_wed(int(c[2:6]), int(c[6:8])) for c in done.index})
    out['expiry'] = {'n_expired_contracts': int(len(done)), 'last_trade_eq_third_wed': int((done == rule).sum()),
                     'shifted': {c: [str(rule[c].date()), str(done[c].date())] for c in done.index[done != rule]},
                     'pit': '結算日＝第三個週三（遇假日順延），是事前公開的日曆；程式用資料內最後交易日，僅在順延月份與規則日不同，順延也是事前公告。'}
    # 近月契約在訊號日是否都有價
    a2 = a.assign(exp=a['contract'].map(exp)); f = a2[a2['exp'] > a2['date']].sort_values(['date', 'exp']).groupby('date').first()
    out['tx']['front_contract_days'] = int(len(f)); out['tx']['front_close_missing_days'] = int(f['close'].isna().sum())
    out['tx']['front_volume_min'] = float(f['volume'].min()); out['tx']['front_volume_median'] = float(f['volume'].median())
    sp_raw = pd.read_csv(L.TAIEX, parse_dates=['date'])
    sp = L.load_spot(None, days)
    out['spot'] = {'file': str(L.TAIEX), 'what': '加權股價指數（價格指數，不含息），日收盤＝13:30', 'first': str(sp_raw['date'].min().date()), 'last': str(sp_raw['date'].max().date()),
                   'tx_days_without_spot': [str(d.date()) for d in days[~days.isin(sp.index)]],
                   'spot_days_without_tx_in_range': [str(d.date()) for d in pd.DatetimeIndex(sp_raw['date'])[(sp_raw['date'] >= days[0]) & (sp_raw['date'] <= days[-1]) & ~sp_raw['date'].isin(days)]]}
    alt = Path('/home/user/chijiun/tx-flow-trend-backtest/input/taiex.csv')
    if alt.exists():
        t2 = pd.read_csv(alt, parse_dates=['date']).set_index('date')['close']
        jj = pd.concat([sp['close'].rename('a'), t2.rename('b')], axis=1, join='inner').dropna()
        out['spot']['crosscheck_vs_tx_repo_taiex'] = {'n_days': int(len(jj)), 'max_abs_diff_pts': float((jj['a'] - jj['b']).abs().max()), 'days_diff_gt_0.5pt': int(((jj['a'] - jj['b']).abs() > 0.5).sum())}
    # 股利點
    dv = L.build_div_yield(None)
    yr = dv.groupby(dv.index.year).agg(y=('y', 'sum'), y_mix_upper=('y_mix', 'sum'), n=('n', 'sum'), n_mix=('n_mix', 'sum'), n_noshares=('n_noshares', 'sum'), ex_days=('y', 'size'))
    out['dividend_points'] = {
        'method': 'y_d＝d 日除息（TWT49U 種類＝息）的上市四碼普通股 Σ(每股現金股利×前一交易日發行股數) ÷ 前一交易日上市四碼普通股總市值（收盤×發行股數；無成交用 last_price）。'
                  '預估：est_t＝Σ y_d，d∈(t−364日, 結算日−364日]。adj_t＝F_t/S_t−1＋est_t。',
        'yearly_index_cash_yield(息)': {str(k): {'yield_pct': round(float(r.y) * 100, 3), 'events': int(r.n), 'ex_days': int(r.ex_days), '權息_events(未計入)': int(r.n_mix),
                                                 '權息_value全當現金的上界增量_pct': round(float(r.y_mix_upper) * 100, 3), 'events_without_shares': int(r.n_noshares)} for k, r in yr.iterrows()},
        'known_gaps': ['種類＝權息 的列，TWT49U 的 value＝權值＋息值，拆不出現金，未計入（上界欄把 value 全當現金，嚴重高估，僅供知道家數）。',
                       '總市值用上市四碼普通股近似加權指數的成分（加權指數不含全額交割股、含部分非四碼證券），誤差小於 1%。',
                       '沒有計入利率持有成本（一個月約 0.1% 以內，方向固定，滾動分位數會吸收水準）。',
                       '去年同期法會錯過除息日跨結算日移動的情況（例如台積電季配息日與結算日都在月中）；誤差大小見 est_vs_actual。'],
        'data_first_exdate': str(dv.index.min().date()), 'data_last_exdate': str(dv.index.max().date())}
    # 時點檢查（逐項）
    m = L.build_market(CUT_TRAIN)
    bb = m.b
    viol = int((bb['est_last_src_date'] >= bb.index).sum())
    gap_min = int((bb.index - bb['est_last_src_date']).dt.days.min())
    m_full_struct = L.build_market(None)   # 只取結構性欄位（日期），不看報酬
    bf = m_full_struct.b
    out['timing_checks'] = [
        {'item': '期貨收盤', 'check': 't 日 13:45 日盤收盤價，t 日收盤後已知；成交在 t+1 日 08:45 開盤（主）或 t+1 日 13:45 收盤（另報）。', 'ok': True},
        {'item': '現貨收盤', 'check': 't 日 13:30 加權收盤，比期貨早 15 分鐘，t 日收盤後已知。', 'ok': True},
        {'item': '預估股利點 est_t 的來源事件', 'check': '來源除息日 ≤ 結算日−364 日。全樣本逐日檢查：來源最晚日期 ≥ 訊號日的天數必須為 0。',
         'violations_train': viol, 'violations_full': int((bf['est_last_src_date'] >= bf.index).sum()),
         'min_days_between_latest_source_event_and_signal_day': int((bf.index - bf['est_last_src_date']).dt.days.min()), 'ok': viol == 0 and int((bf['est_last_src_date'] >= bf.index).sum()) == 0},
        {'item': '預估股利點用到的發行股數與市值', 'check': '用除息日前一交易日的發行股數與收盤市值；除息日本身已在訊號日一年前，故都是已知資料。日 K 的 shares 欄是否為當日歷史值未逐筆核對（若為回填值，只影響權重的小數位）。', 'ok': True},
        {'item': 'TWT49U 公告時點', 'check': '沒有使用「今年已公告但尚未除息」的資料：TWT49U 是除息當天的計算結果表，本機沒有公告日，無法確定哪些事件在訊號日已公告，所以只用去年同期。', 'ok': True},
        {'item': '滾動分位數', 'check': 'x_t 只和 t−N…t−1 比（不含當日以後）；N＝120 或 250，N 天都有值才出訊號。截斷測試見 truncation_test。', 'ok': True},
        {'item': '結算日', 'check': '近月＝結算日嚴格晚於 t 的最近月份；成交契約＝結算日嚴格晚於出場日的最近月份。結算日是事前日曆。', 'ok': True},
        {'item': '事後實際股利點 act_t', 'check': '用到 t 之後的除息事件，非 PIT；只當診斷對照（不可交易、不入判定）。', 'ok': True},
    ]
    # 截斷測試：用截到 2021-12-31 的資料算出的價差/預估/分位，應與全資料算出的同日數值完全相同
    cols = ['raw', 'est', 'adj']
    common = bb.index
    same = {c: bool(np.allclose(bb[c].values, bf.loc[common, c].values, atol=1e-12)) for c in cols}
    p1 = L.rolling_pct(bb['adj'], 120); p2 = L.rolling_pct(bf['adj'], 120).loc[common]
    same['pct120_adj'] = bool(np.allclose(p1.fillna(-1).values, p2.fillna(-1).values))
    out['truncation_test'] = {'what': '資料截到 2021-12-31 重算 vs 全資料：2021-12-31 以前逐日相同＝沒有用到未來。', 'identical': same}
    # 預估 vs 實際（只用訓練期）
    e = (bb['est'] - bb['act']) * 100
    out['dividend_points']['est_vs_actual_train(pct of index)'] = {
        'n_days': int(len(e)), 'mean_err': float(e.mean()), 'std_err': float(e.std()), 'p05': float(e.quantile(.05)), 'p95': float(e.quantile(.95)), 'max_abs': float(e.abs().max()),
        'corr_est_act': float(bb['est'].corr(bb['act'])),
        'std_raw_basis': float(bb['raw'].std() * 100), 'std_adj_basis': float(bb['adj'].std() * 100), 'std_adj_basis_using_actual(nonPIT)': float(bb['adjact'].std() * 100),
        'monthly_mean_raw_pct': {str(k): round(float(v) * 100, 3) for k, v in bb.groupby(bb.index.month)['raw'].mean().items()},
        'monthly_mean_est_pct': {str(k): round(float(v) * 100, 3) for k, v in bb.groupby(bb.index.month)['est'].mean().items()},
        'monthly_mean_adj_pct': {str(k): round(float(v) * 100, 3) for k, v in bb.groupby(bb.index.month)['adj'].mean().items()}}
    # 13:45 vs 13:30 時間差（只用訓練期）
    px = a.set_index(['date', 'contract'])['close']
    fr = pd.Series([px.get((d, c), np.nan) / px.get((m.days[m.pos[d] - 1], c), np.nan) - 1 if m.pos[d] > 0 else np.nan for d, c in zip(bb.index, bb['contract'])], index=bb.index)
    sr = m.spot['close'].pct_change().reindex(bb.index)
    same_c = bb['contract'] == bb['contract'].shift(1)
    dadj = bb['adj'].diff().where(same_c)
    lead = (fr - sr)             # 同一契約：期貨日報酬 − 現貨日報酬 ≈ 價差變動
    nxt_sr = sr.shift(-1)
    X = pd.concat([dadj.rename('d'), nxt_sr.rename('s1'), fr.rename('f')], axis=1).dropna()
    out['close_time_gap'] = {
        'fact': '期貨日盤 13:45 收、現貨 13:30 收。價差＝13:45 期貨 ÷ 13:30 現貨 − 1，裡面混有「13:30～13:45 這 15 分鐘期貨自己的漲跌」。本機沒有 2024 年以前的期貨或指數分鐘資料，無法直接切出 13:30 的期貨價。',
        'no_lookahead': '兩個價格在 t 日 13:45 都已知，進場在 t+1 日，所以時間差不造成偷看；只影響「訊號的意義」。',
        'train_only_stats': {
            'std_daily_change_adj_basis_pct': float(dadj.std() * 100),
            'autocorr_lag1_of_daily_change': float(dadj.autocorr(1)),
            'corr(change_in_basis_t, futures_return_t)': float(X['d'].corr(X['f'])),
            'corr(change_in_basis_t, spot_return_t+1)': float(X['d'].corr(X['s1'])),
            'rough_15min_futures_move_pct(日報酬標準差×sqrt(15/300))': float(fr.std() * 100 * math.sqrt(15 / 300)),
            'n': int(len(X))},
        'reading': '價差日變動的一階自相關若接近 −0.5，代表價差變動大多是隔日就消失的雜訊（時間差＋報價跳動）；接近 0 代表是持續的水準變化。'
                   '「價差變動 vs 隔日現貨報酬」的相關若為正，表示價差裡有一部分只是期貨先反映了 13:30 之後的消息、隔天現貨補上——這對做多期貨沒有用（期貨已經反映）。'}
    s = L.surge_returns()
    out['surge'] = {'file': str(L.NAV), 'col': L.SURGE_COL, 'first': str(s.index.min().date()), 'last': str(s.index.max().date()), 'tx_days_missing_in_surge': int((~days[1:].isin(s.index)).sum())}
    out['data_sha256'] = data_sha()
    out['peak_memory_mb'] = peak_mb()
    dump(out, HERE / 'data_check.json')
    print('data_check.json 完成；峰值記憶體 MB', out['peak_memory_mb'])


# ================================================================ prereg
def do_prereg():
    p = HERE / 'PREREG.json'
    if p.exists():
        sys.exit('PREREG.json 已存在，拒絕覆寫')
    o = {
        'id': 'S126', 'title': '台指期逆價差極端後做多（TX，短抱 2～5 日）', 'written_at': '2026-12-04', 'written_before': '任何 S126 的訓練或驗證計算（data_check 只看資料結構、時點與訓練期的價差水準，沒有算任何交易報酬）',
        'hypothesis': '近月 TX 對加權指數的價差（扣掉預估股利點後）落到過去 N 日的最低一成／兩成，代表避險或恐慌賣壓造成的暫時貼水；之後 2～5 個交易日做多 TX 的報酬高於任意日同樣抱法。',
        'prior_exposure(誠實揭露)': 'IDEA-02 初篩（prescreen.py 的 c_tx_basis）已在 2016-10～2021-12 看過「原始價差、120 日、P10／P20／P90 × 抱 1／3／5 日」9 格，其中 P10×抱 3 日最好（52 筆、+0.61%、t 3.97）。'
                                   '所以訓練期不是新資料，G6 就是那一格；真正的檢驗只有驗證期。本題沒有人看過的部分：扣股利點版、250 日窗、抱 2 日、2016-01～2016-09 的資料、2022 以後全部。',
        'data': {'tx': str(L.TX_OFF), 'spot': str(L.TAIEX), 'dividends': str(L.TWT49U), 'shares_and_close': str(L.DAILY), 'surge': f'{L.NAV} [{L.SURGE_COL}]', 'sha256': data_sha()},
        'definitions': {
            'front_contract': '結算日嚴格晚於 t 的最近月份 TX 契約（結算日當天改看次月）',
            'raw_basis': 'F_t（13:45 日盤收盤）÷ S_t（13:30 加權收盤）− 1',
            'adj_basis': 'raw ＋ est；est＝去年同期指數除息殖利率合計＝Σ y_d，d∈(t−364 日, 結算日−364 日]；y_d 由 TWT49U（種類＝息）×前一日發行股數÷前一日上市四碼普通股總市值',
            'threshold': 'x_t 在過去 N 日（t−N…t−1）裡嚴格小於 x_t 的比例 ≤ q；N 天都要有值；不得用全樣本',
            'entry_exit_primary': 't 日收盤後定訊號 → t+1 日 08:45 開盤買進 → t+1+H 日 08:45 開盤賣出',
            'entry_exit_alt(另報，不入判定)': 't+1 日 13:45 收盤買進 → t+1+H 日 13:45 收盤賣出',
            'contract_traded': '進場日有成交、結算日嚴格晚於出場日的最近月份契約；整筆同一契約，不換月、不碰結算日當天的到期契約',
            'non_overlap': '前一筆出場日之前（不含出場日當天）的訊號略過',
            'cost': '期交稅 0.002%／邊＋手續費 50 元／口／邊（TX＝0.25 點）＋滑價每邊 2 點（主）；另報 1／3／5 點',
            'close_time_gap': '13:45 與 13:30 的時間差不造成偷看（進場在隔日）；影響見 data_check.json 的 close_time_gap'},
        'grid(最多 6 格)': {k: {'basis': v[0], 'window_N': v[1], 'quantile_q': v[2], 'hold_H_days': v[3]} for k, v in L.GRIDS.items()},
        'grid_notes': 'G1～G5 是扣股利點版（可被凍結）；G6 是初篩看過的原始價差那一格，只當對照，不可被凍結。',
        'split': {'train': '進場日 ≥ 資料起日＋暖身、出場日 ≤ 2021-12-31（已被初篩看過）', 'valid': '進場日 ≥ 2022-01-01、出場日 ≤ 資料尾（2026-10-05）；只跑一次',
                  'train_reads_only': '訓練階段所有檔案讀入時就丟掉 2021-12-31 以後的列（日 K 與 TWT49U 連 2022 以後的檔都不開）'},
        'selection_rule': '訓練期在 G1～G5 中取「主版本（隔日開盤、2 點）每筆淨報酬的月叢集 t」最高者凍結；t 差距 < 0.10 視為同分，同分取編號小者。'
                          '訓練門檻：凍結格訓練期每筆淨 > 0 且月叢集 t ≥ 2，且比任意日同抱法多（差 > 0）。門檻不過仍凍結並跑一次驗證，但標記「訓練未過」，即使驗證全過也不判通過。',
        'verdict_rule(驗證期，凍結格，主版本，全部要過)': {
            'C1': '每筆淨報酬平均 > 0 且月叢集 t ≥ 2',
            'C2': '每筆淨平均 > 同期「任意日同樣抱法」（所有有分位值的日子、隔日開盤進、同 H、同成本、可重疊）的平均，且「實際成交的訊號日 vs 其他日」差異的月叢集 t ≥ 2（迴歸 r = a + b·D，叢集＝進場月）',
            'C3': '只看非除息季（進場月 10 月～5 月）的交易，每筆淨平均 > 0',
            'C4': '拿掉最賺 5 筆後每筆淨平均 > 0',
            'C5': '滑價每邊 3 點時每筆淨平均 > 0',
            'pass': 'C1～C5 全過且訓練門檻有過 → 通過；否則不通過。驗證後不得換格、不得改定義。'},
        'controls(驗證時一併跑、只報告、不入判定、不可替換凍結格)': [
            'CTRL_raw：凍結格同參數但用原始價差', 'CTRL_actualdiv：凍結格同參數但用事後實際股利點（非 PIT，不可交易；只看預估誤差影響多大）',
            'CTRL_high：凍結格同參數但取最高一端（分位 ≥ 1−q），看是否只是「任何極端都漲」', 'ALT_close：凍結格的隔日收盤進出版',
            '其餘 5 格的驗證期數字（描述，註明多重檢定）'],
        'must_report': ['每年筆數', '在場比例', '年化貢獻（1 倍名目下每年淨報酬合計）', '保證金（假設原始保證金＝名目 15%）與 TX／小台／微台 1 口最低資金',
                        '與 SURGE（E0|W10_70）日報酬相關（全部日、在場日）', 'SURGE 兩段空頭（2022 全年；2024-07-01～2025-04-30）期間本策略、買進持有 TX、SURGE 的表現',
                        '除息季（6～9 月）與非除息季分開', '使用次月契約的筆數與進場日最小成交量', '成本 1／2／3／5 點'],
        'multiplicity': '6 格（其中 5 格可選）＋初篩 9 格。訓練期的 t 不做為證據；驗證期只對 1 個凍結格判定，所以驗證期不需再校正。',
        'posthoc_rule': '驗證後的任何追加分析另存 results_posthoc.json，標明不改判定。',
        'code_sha256': code_sha(),
    }
    dump(o, p)
    (HERE / 'PREREG.sha256').write_text(f'{L.sha(p)}  PREREG.json\n')
    print('PREREG', L.sha(p))


# ================================================================ 共用：一格的完整報告
def cell_report(m, ver, n, q, H, period, entry='open', side='low', full=False, surge=None, bh=None):
    tr, allr, pct = L.run_cell(m, ver, n, q, H, period, entry, side)
    st = L.trade_stats(tr, allr)
    st['params'] = {'basis': ver, 'N': n, 'q': q, 'H': H, 'entry': entry, 'side': side}
    lo, hi = pd.Timestamp(period[0]), pd.Timestamp(period[1])
    valid_days = pct.dropna().index
    pdays = m.days[(m.days >= max(lo, valid_days.min() if len(valid_days) else lo)) & (m.days <= hi)]
    st['period_days'] = int(len(pdays)); st['first_signal_possible'] = str(valid_days.min().date()) if len(valid_days) else None
    if st['n']:
        yrs = len(pdays) / L.ANN
        st['in_market_ratio'] = float(st['n'] * H / len(pdays))
        st['trades_per_year'] = float(st['n'] / yrs)
        st['annual_contribution_pct_at_1x_notional'] = float(st['net_sum_pct'] / yrs)
        st['annual_return_on_margin_pct(假設保證金15%)'] = float(st['net_sum_pct'] / yrs / L.MARGIN_RATE)
        st['worst_trade_as_frac_of_margin'] = float(st['worst_pct'] / 100 / L.MARGIN_RATE)
        st['raw_signal_days'] = int(allr['is_sig'].sum()); st['signal_day_share'] = float(allr['is_sig'].mean())
    if full and st['n']:
        r = L.daily_mtm(m, tr, entry).reindex(pdays).fillna(0.0)
        st['daily_series'] = L.series_metrics(r)
        st['yearly_return_pct'] = {str(k): round(float(v) * 100, 2) for k, v in ((1 + r).groupby(r.index.year).prod() - 1).items()}
        inm = pd.Series(False, index=pdays)
        for _, x in tr.iterrows():
            inm.loc[(pdays >= x['entry']) & (pdays <= x['exit'])] = True
        if surge is not None:
            j = pd.concat([r.rename('x'), surge.rename('s'), bh.rename('b')], axis=1, join='inner').dropna()
            im = inm.reindex(j.index).fillna(False)
            st['corr_surge'] = {'all_days': float(j['x'].corr(j['s'])), 'in_market_days_only': float(j.loc[im, 'x'].corr(j.loc[im, 's'])) if im.sum() > 5 else None,
                                'n_days': int(len(j)), 'n_in_market_days': int(im.sum()), 'bh_tx_vs_surge_all_days(對照)': float(j['b'].corr(j['s'])),
                                'surge_mean_daily_pct_on_in_market_days': float(j.loc[im, 's'].mean() * 100), 'surge_mean_daily_pct_all_days': float(j['s'].mean() * 100)}
            wins = {'2022_full_year': ('2022-01-01', '2022-12-31'), '2024-07_to_2025-04': ('2024-07-01', '2025-04-30')}
            st['surge_bear_windows'] = {}
            for k, (a_, b_) in wins.items():
                a_, b_ = pd.Timestamp(a_), pd.Timestamp(b_)
                if b_ < lo or a_ > hi:
                    continue
                tw = tr[(tr['entry'] >= a_) & (tr['entry'] <= b_)]
                seg = j[(j.index >= a_) & (j.index <= b_)]
                st['surge_bear_windows'][k] = {'n_trades': int(len(tw)), 'net_mean_pct': float(tw['net'].mean() * 100) if len(tw) else None, 'net_sum_pct': float(tw['net'].sum() * 100) if len(tw) else 0.0,
                                               'win_rate': float((tw['net'] > 0).mean()) if len(tw) else None, 'worst_pct': float(tw['net'].min() * 100) if len(tw) else None,
                                               'strategy_return': float((1 + seg['x']).prod() - 1), 'strategy_maxDD': float(((1 + seg['x']).cumprod() / (1 + seg['x']).cumprod().cummax() - 1).min()) if len(seg) else None,
                                               'tx_buy_hold_return(不扣換月成本)': float((1 + seg['b']).prod() - 1), 'surge_return': float((1 + seg['s']).prod() - 1), 'n_days': int(len(seg))}
        st['trades'] = [{'sig': str(x['sig'].date()), 'entry': str(x['entry'].date()), 'exit': str(x['exit'].date()), 'contract': x['contract'], 'next_month': bool(x['next_month']),
                         'p_entry': float(x['p_entry']), 'p_exit': float(x['p_exit']), 'net_pct': round(float(x['net']) * 100, 3)} for _, x in tr.iterrows()]
    return st, tr


def capital_table(m):
    last_d = m.b.index[-1]; px = float(m.b['fut'].iloc[-1])
    o = {'as_of': str(last_d.date()), 'tx_price': px, 'margin_assumption': '原始保證金＝名目 15%（假設；本機無期交所保證金表，實際金額以期交所公告為準）'}
    for k, mult in L.MULT.items():
        o[k] = {'ntd_per_point': mult, 'notional_1lot_ntd': px * mult, 'margin_1lot_ntd(假設15%)': px * mult * L.MARGIN_RATE,
                'min_capital_if_1x_notional_ntd': px * mult, 'roundtrip_cost_ntd_at_2pt': 2 * L.side_pts(px, 2.0, mult) * mult,
                'roundtrip_cost_pct_at_2pt': 2 * L.side_pts(px, 2.0, mult) / px * 100}
    o['note'] = '小台（MTX）、微台（TMF）價格用 TX 近似（本機無其行情）；微台 2024-07 才上市。手續費假設每口 50 元（小台、微台實際較低），所以小台／微台的成本百分比偏高估。'
    return o


# ================================================================ train
def do_train():
    assert (HERE / 'PREREG.json').exists()
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    if (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    m = L.build_market(CUT_TRAIN)
    assert m.days.max() <= pd.Timestamp(CUT_TRAIN) and m.dv.index.max() <= pd.Timestamp(CUT_TRAIN) and m.spot.index.max() <= pd.Timestamp(CUT_TRAIN)
    surge = L.surge_returns(); surge = surge[surge.index <= pd.Timestamp(CUT_TRAIN)]
    bh = L.bh_series(m)
    res = {'id': 'S126', 'stage': 'train', 'period': list(L.TRAIN), 'warning': '訓練期（2016-10～2021-12 的原始價差版）已被 IDEA-02 初篩看過，以下數字不是證據，只用來依事前規則選格。',
           'data_last_day_loaded': str(m.days.max().date()), 'cells': {}}
    for g, (ver, n, q, H) in L.GRIDS.items():
        st, _ = cell_report(m, ver, n, q, H, L.TRAIN, 'open', 'low', full=True, surge=surge, bh=bh)
        st.pop('trades', None)
        st['alt_close_entry'], _ = cell_report(m, ver, n, q, H, L.TRAIN, 'close')
        res['cells'][g] = st
    # 初篩重現（同起點）：G6 只取 2017-04 以後
    st, _ = cell_report(m, 'raw', 120, 0.10, 3, ('2017-03-31', L.TRAIN[1]))
    res['prescreen_replication_G6_from_2017-04'] = {k: st.get(k) for k in ('n', 'net_mean_pct', 't_month_cluster', 'win_rate', 'uncond_net_mean_pct', 'net_ex_top5_mean_pct')}
    res['prescreen_replication_G6_from_2017-04']['prescreen_reported'] = {'n': 52, 'net_mean_pct': 0.61, 't': 3.97, 'note': '初篩的近月含結算日當天到期契約以外的日子、分位窗含當日共 120、結算日用第三週三推算、指數檔不同路徑；小差異屬正常'}
    # 選格
    ts = {g: res['cells'][g]['t_month_cluster'] for g in L.SELECTABLE}
    best = max(ts.values())
    frozen = [g for g in L.SELECTABLE if ts[g] >= best - 0.10][0]
    fc = res['cells'][frozen]
    gate = bool(fc['net_mean_pct'] > 0 and fc['t_month_cluster'] >= 2 and fc['diff_vs_uncond_pct'] > 0)
    res['selection'] = {'t_by_cell': ts, 'frozen': frozen, 'train_gate_passed': gate,
                        'train_gate_detail': {'net_mean_pct': fc['net_mean_pct'], 't_month_cluster': fc['t_month_cluster'], 'diff_vs_uncond_pct': fc['diff_vs_uncond_pct']}}
    res['code_sha256'] = code_sha(); res['code_matches_prereg'] = res['code_sha256'] == pre['code_sha256']
    res['prereg_sha256'] = L.sha(HERE / 'PREREG.json'); res['peak_memory_mb'] = peak_mb()
    dump(res, HERE / 'results_train.json')
    ver, n, q, H = L.GRIDS[frozen]
    fz = {'id': 'S126', 'frozen_at': '2026-12-04', 'frozen_cell': frozen, 'params': {'basis': ver, 'window_N': n, 'quantile_q': q, 'hold_H_days': H, 'entry': 't+1 開盤', 'slip_pts_each_side': L.PRIMARY_SLIP},
          'train_gate_passed': gate, 'train_summary': res['selection'], 'note': '訓練門檻沒過時：仍跑一次驗證，但不論驗證結果一律判不通過。' if not gate else '訓練門檻通過；判定看驗證期 C1～C5。',
          'validation': {'period': list(L.VALID), 'runs_allowed': 1}, 'prereg_sha256': res['prereg_sha256'], 'results_train_sha256': L.sha(HERE / 'results_train.json'),
          'code_sha256': code_sha(), 'data_sha256': data_sha()}
    dump(fz, HERE / 'FROZEN.json')
    (HERE / 'FROZEN.sha256').write_text(f'{L.sha(HERE / "FROZEN.json")}  FROZEN.json\n')
    print('frozen', frozen, 'gate', gate, ts)


# ================================================================ validate
def do_validate(dry=None):
    fz = json.loads((HERE / 'FROZEN.json').read_text(encoding='utf-8'))
    assert (HERE / 'FROZEN.sha256').read_text().split()[0] == L.sha(HERE / 'FROZEN.json')
    if dry:
        outdir = Path(dry); outdir.mkdir(parents=True, exist_ok=True); cut = CUT_TRAIN; period = ('2019-01-01', '2021-12-31')
    else:
        outdir = HERE; cut = None; period = L.VALID
        if (HERE / 'results.json').exists():
            sys.exit('results.json 已存在：驗證只能跑一次，拒絕重跑')
    m = L.build_market(cut)
    surge = L.surge_returns(); bh = L.bh_series(m)
    g = fz['frozen_cell']; ver, n, q, H = L.GRIDS[g]
    res = {'id': 'S126', 'stage': 'validate' if not dry else 'DRYRUN（訓練期資料，僅測程式）', 'period': list(period), 'data_last_day': str(m.days.max().date()), 'frozen_cell': g,
           'frozen_params': fz['params'], 'train_gate_passed': fz['train_gate_passed']}
    st, tr = cell_report(m, ver, n, q, H, period, 'open', 'low', full=True, surge=surge, bh=bh)
    res['frozen'] = st
    c = {'C1_net>0_and_t>=2': bool(st['n'] > 0 and st['net_mean_pct'] > 0 and (st['t_month_cluster'] or 0) >= 2),
         'C2_beats_any_day_and_diff_t>=2': bool(st['n'] > 0 and st['diff_vs_uncond_pct'] > 0 and (st['diff_t_month_cluster'] or 0) >= 2),
         'C3_non_div_season_positive': bool(st['n'] > 0 and (st['non_div_season_OctMay']['net_mean_pct'] or -1) > 0),
         'C4_ex_top5_positive': bool(st['n'] > 0 and (st['net_ex_top5_mean_pct'] or -1) > 0),
         'C5_slip3_positive': bool(st['n'] > 0 and st['net_mean_pct_slip3'] > 0)}
    res['verdict'] = {'criteria': c, 'values': {'net_mean_pct': st.get('net_mean_pct'), 't_month_cluster': st.get('t_month_cluster'), 'uncond_net_mean_pct': st.get('uncond_net_mean_pct'),
                                                  'diff_vs_uncond_pct': st.get('diff_vs_uncond_pct'), 'diff_t_month_cluster': st.get('diff_t_month_cluster'),
                                                  'non_div_season_net_mean_pct': st.get('non_div_season_OctMay', {}).get('net_mean_pct'), 'net_ex_top5_mean_pct': st.get('net_ex_top5_mean_pct'),
                                                  'net_mean_pct_slip3': st.get('net_mean_pct_slip3')},
                      'all_validation_criteria_met': bool(all(c.values())), 'train_gate_passed': fz['train_gate_passed'],
                      'PASS': bool(all(c.values()) and fz['train_gate_passed'])}
    ctrl = {}
    ctrl['ALT_close'], _ = cell_report(m, ver, n, q, H, period, 'close', 'low', full=True, surge=surge, bh=bh); ctrl['ALT_close'].pop('trades', None)
    ctrl['CTRL_raw'], _ = cell_report(m, 'raw', n, q, H, period)
    ctrl['CTRL_actualdiv(非PIT)'], _ = cell_report(m, 'adjact', n, q, H, period)
    ctrl['CTRL_high'], _ = cell_report(m, ver, n, q, H, period, 'open', 'high')
    res['controls(不入判定)'] = ctrl
    oth = {}
    for k, (v2, n2, q2, H2) in L.GRIDS.items():
        if k != g:
            s2, _ = cell_report(m, v2, n2, q2, H2, period); oth[k] = s2
    res['other_cells(描述，不入判定，6 格多重檢定)'] = oth
    res['tx_buy_hold_period(不扣換月成本)'] = L.series_metrics(bh[(bh.index >= pd.Timestamp(period[0])) & (bh.index <= pd.Timestamp(period[1]))])
    res['capital'] = capital_table(m)
    res['frozen_sha256'] = L.sha(HERE / 'FROZEN.json'); res['code_sha256'] = code_sha(); res['code_matches_frozen'] = res['code_sha256'] == fz['code_sha256']
    res['data_sha256'] = data_sha(); res['data_matches_frozen'] = res['data_sha256'] == fz['data_sha256']; res['peak_memory_mb'] = peak_mb()
    dump(res, outdir / 'results.json')
    print('PASS' if res['verdict']['PASS'] else '不通過', json.dumps(L.rnd(res['verdict']), ensure_ascii=False))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'check':
        do_check()
    elif cmd == 'prereg':
        do_prereg()
    elif cmd == 'train':
        do_train()
    elif cmd == 'validate':
        do_validate(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--dryrun' else None)
    else:
        sys.exit(__doc__)
