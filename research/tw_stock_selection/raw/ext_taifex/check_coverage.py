#!/usr/bin/env python3
"""ext_taifex 涵蓋範圍與核對：讀 tables/，寫 COVERAGE.txt 與 coverage.json。用法：python3 -I -B check_coverage.py
核對對象（全部只讀）：
  本機 TX 逐契約日 K：/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv（2016-10-05～2026-10-05）
  本機三大法人（臺股期貨）：同資料夾 institutional.csv（2018-06-05～2026-10-05）
  本機 PCR：/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv
  加權指數交易日：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
"""
import csv, gzip, json, re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
T = HERE / 'tables'
REPO = HERE.parents[3]
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest/input')
PCR_LOCAL = Path('/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv')
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'

out = []
res = {}


def P(*a):
    s = ' '.join(str(x) for x in a)
    out.append(s)
    print(s, flush=True)


def rd(rel):
    with gzip.open(T / rel, 'rt', encoding='utf-8', newline='') as f:
        yield from csv.DictReader(f)


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def miss(cal, have, lo=None, hi=None):
    have = set(have)
    lo = lo or min(have); hi = hi or max(have)
    m = sorted(d for d in cal if lo <= d <= hi and d not in have)
    return m


def main():
    man = json.loads((T / 'manifest.json').read_text(encoding='utf-8'))
    P('期交所公開資料（raw/ext_taifex）涵蓋範圍與核對')
    P('產生程式：check_coverage.py（讀 tables/；每次重跑會覆寫本檔）')
    P('')
    P('一、各表起訖與筆數（tables/manifest.json）')
    P('表｜起日｜迄日｜交易日數｜列數')
    opt_rows, opt_first, opt_last, opt_days = 0, None, None, 0
    for rel, m in man.items():
        if rel.startswith('opt_daily_TXO/'):
            opt_rows += m['rows']; opt_days += m['days']
            opt_first = min(opt_first or m['first'], m['first']); opt_last = max(opt_last or m['last'], m['last'])
            continue
        if 'rows' in m:
            P(f"{rel}｜{m['first']}｜{m['last']}｜{m['days']}｜{m['rows']:,}")
    if opt_rows:
        P(f"opt_daily_TXO/<年>.csv.gz（合計）｜{opt_first}｜{opt_last}｜{opt_days}｜{opt_rows:,}")
    P('')

    # ---------- 交易日曆 ----------
    tx_reg = defaultdict(dict)       # date -> expiry -> row（一般時段、非價差）
    first_night = {}
    cal = {}
    for cid in ['TX', 'MTX', 'TMF']:
        days = set()
        for r in rd(f'fut_daily_{cid}.csv.gz'):
            if r['session'] == 'after_hours':
                first_night.setdefault(cid, r['date'])
            elif r['is_spread'] == '0':
                days.add(r['date'])
                if cid == 'TX':
                    tx_reg[r['date']][r['expiry']] = r
        cal[cid] = sorted(days)
    txcal = cal['TX']
    P('二、交易日曆與缺日')
    P(f"基準日曆＝fut_daily_TX 一般時段有資料的日期：{txcal[0]}～{txcal[-1]}，共 {len(txcal)} 天。")
    tw = [r['date'] for r in csv.DictReader(open(TAIEX, encoding='utf-8')) if fnum(r['close'])]
    lo, hi = max(tw[0], txcal[0]), min(tw[-1], txcal[-1])
    a = sorted(d for d in tw if lo <= d <= hi and d not in set(txcal))
    b = sorted(d for d in txcal if lo <= d <= hi and d not in set(tw))
    P(f"和加權指數日曆（{lo}～{hi}）比：加權有、TX 沒有 {len(a)} 天 {a[:12]}；TX 有、加權沒有 {len(b)} 天 {b[:12]}")
    res['calendar_vs_taiex'] = {'taiex_only': a, 'tx_only': b}
    P(f"盤後（夜盤）資料起日：{first_night}")
    for cid in ['MTX', 'TMF']:
        m = miss(txcal, cal[cid], cal[cid][0], cal[cid][-1])
        P(f"fut_daily_{cid}：{cal[cid][0]}～{cal[cid][-1]}，{len(cal[cid])} 天；相對 TX 日曆缺 {len(m)} 天 {m[:10]}")
        res[f'missing_{cid}'] = m

    summ = list(rd('daily_summary.csv.gz'))
    by = {r['date']: r for r in summ}

    def cover(label, key, rel=None):
        have = [r['date'] for r in summ if r.get(key) not in ('', None)]
        if not have:
            P(f'{label}：沒有資料'); return
        m = miss(txcal, have)
        P(f"{label}：{min(have)}～{max(have)}，{len(have)} 天；區間內相對 TX 日曆缺 {len(m)} 天 {m[:10]}")
        res[f'missing_{key}'] = m
    cover('pcr（Put/Call 比）', 'pcr_oi_pct')
    cover('large_fut（大額交易人，TX 全部契約列）', 'lt_tx_all_top10_long')
    cover('large_opt（大額交易人，TXO 買權全部契約列）', 'lt_txo_c_all_top10_long')
    cover('inst 官方三大法人（臺股期貨）', 'inst_tx_foreign_long_oi')
    cover('inst 官方三大法人（小型臺指）', 'inst_mtx_foreign_long_oi')
    cover('inst 官方三大法人（微型臺指）', 'inst_tmf_foreign_long_oi')
    cover('inst 官方三大法人（臺指選擇權買賣權分計）', 'inst_txo_foreign_c_buy_oi')
    cover('第二來源 Joshua（小台三大法人淨未平倉）', 'sec_mtx_foreign_net_oi')
    cover('vix_daily', 'vix_last')
    optdays = set()
    opt_oi = defaultdict(lambda: [0, 0])
    for rel in sorted(man):
        if rel.startswith('opt_daily_TXO/'):
            for r in rd(rel):
                if r['session'] == 'regular':
                    optdays.add(r['date'])
                    v = fnum(r['oi'])
                    if v:
                        opt_oi[r['date']][0 if r['cp'] == 'C' else 1] += v
    if optdays:
        m = miss(txcal, optdays)
        P(f"opt_daily_TXO（一般時段）：{min(optdays)}～{max(optdays)}，{len(optdays)} 天；區間內相對 TX 日曆缺 {len(m)} 天 {m[:10]}")
        res['missing_opt'] = m
    P('')

    # ---------- 與本機 TX 核對 ----------
    P('三、與本機既有資料核對')
    n = bad = nomatch = 0
    worst = []
    for r in csv.DictReader(open(TXDIR / 'all_contracts.csv', encoding='utf-8-sig')):
        exp = r['contract'][2:]
        mine = tx_reg.get(r['date'], {}).get(exp)
        if mine is None:
            nomatch += 1
            if len(worst) < 5:
                worst.append(('本表無此列', r['date'], r['contract']))
            continue
        n += 1
        diff = [k for k in ['open', 'high', 'low', 'close'] if fnum(r[k]) is not None and fnum(mine[k]) is not None and abs(fnum(r[k]) - fnum(mine[k])) > 1e-6]
        diff += [k for k in ['open', 'high', 'low', 'close'] if (fnum(r[k]) is None) != (fnum(mine[k]) is None)]
        if diff:
            bad += 1
            if len(worst) < 8:
                worst.append((r['date'], r['contract'], diff, [r[k] for k in diff], [mine[k] for k in diff]))
    P(f"1. TX 逐契約日 K（本機 all_contracts.csv，2016-10-05～2026-10-05）：對得上的列 {n:,}、OHLC 不一致 {bad}、本表找不到 {nomatch}。{worst if (bad or nomatch) else ''}")
    res['tx_vs_local'] = {'matched': n, 'ohlc_diff': bad, 'not_found': nomatch, 'examples': worst}
    # 反向：本表在同期間有、本機沒有的月份契約列（有成交者）
    local = set()
    for r in csv.DictReader(open(TXDIR / 'all_contracts.csv', encoding='utf-8-sig')):
        local.add((r['date'], r['contract'][2:]))
    extra = [(d, e) for d in tx_reg if '2016-10-05' <= d <= '2026-10-05' for e, row in tx_reg[d].items()
             if re.fullmatch(r'\d{6}', e) and row['close'] and (d, e) not in local]
    P(f"   反向：同期間本表有收盤價、本機沒有的月份契約列 {len(extra)} 筆 {extra[:5]}")
    res['tx_vs_local']['extra_in_ours'] = len(extra)

    # 三大法人（臺股期貨）
    n = bad = 0
    ex = []
    WHO = {'外資及陸資': 'foreign', '投信': 'trust', '自營商': 'dealer'}
    for r in csv.DictReader(open(TXDIR / 'institutional.csv', encoding='utf-8-sig')):
        d = r['日期'].replace('/', '-')
        s = by.get(d)
        w = WHO[r['身份別']]
        if not s or s.get(f'inst_tx_{w}_long_oi', '') == '':
            continue
        n += 1
        if int(r['多方未平倉口數']) != int(s[f'inst_tx_{w}_long_oi']) or int(r['空方未平倉口數']) != int(s[f'inst_tx_{w}_short_oi']):
            bad += 1
            if len(ex) < 5:
                ex.append((d, w, r['多方未平倉口數'], s[f'inst_tx_{w}_long_oi'], r['空方未平倉口數'], s[f'inst_tx_{w}_short_oi']))
    P(f"2. 三大法人臺股期貨未平倉（本機 institutional.csv 與官方近三年重疊段）：比對 {n:,} 列（日×身份別），多方或空方口數不一致 {bad}。{ex if bad else ''}")
    res['inst_tx_vs_local'] = {'compared': n, 'diff': bad, 'examples': ex}

    # 第二來源 Joshua vs 本機（TXF 淨額，2018-06～2018-10）
    n = bad = 0
    for r in csv.DictReader(open(TXDIR / 'institutional.csv', encoding='utf-8-sig')):
        d = r['日期'].replace('/', '-')
        s = by.get(d)
        w = WHO[r['身份別']]
        if not s or s.get(f'sec_tx_{w}_net_oi', '') == '':
            continue
        n += 1
        bad += int(float(s[f'sec_tx_{w}_net_oi'])) != int(r['多空未平倉口數淨額'])
    P(f"3. 第二來源 Joshua 的臺股期貨法人淨未平倉 vs 本機 institutional.csv（重疊段）：比對 {n} 列，不一致 {bad}。"
      "小型臺指（MXF）那一份沒有任何官方或本機資料可重疊核對，只能靠同一支程式、同一來源端點的旁證。")
    res['joshua_txf_vs_local'] = {'compared': n, 'diff': bad}

    # PCR
    n = bad = 0
    ex = []
    for r in csv.DictReader(open(PCR_LOCAL, encoding='utf-8')):
        s = by.get(r['date'])
        if not s or s.get('pcr_oi_pct', '') == '':
            continue
        n += 1
        if abs(float(r['pcr']) - float(s['pcr_oi_pct'])) > 0.011:
            bad += 1
            if len(ex) < 5:
                ex.append((r['date'], r['pcr'], s['pcr_oi_pct']))
    P(f"4. PCR 未平倉比 vs 本機 taifex_pcr.csv：比對 {n:,} 天，不一致 {bad}。{ex if bad else ''}")
    res['pcr_vs_local'] = {'compared': n, 'diff': bad, 'examples': ex}

    # PCR 未平倉量 vs 選擇權逐履約價未平倉加總（結算日當天，行情表仍列出當日到期契約的未平倉，PCR 表不含，分開統計）
    settle_days = {r['final_settlement_date'] for r in rd('fsp_index_options.csv.gz')}
    n = bad = n_s = bad_s = 0
    ex = []
    bad_dates = []
    for d, (c, p) in sorted(opt_oi.items()):
        s = by.get(d)
        if not s or s.get('txo_call_oi', '') == '':
            continue
        diff = abs(c - float(s['txo_call_oi'])) > 0.5 or abs(p - float(s['txo_put_oi'])) > 0.5
        if d in settle_days:
            n_s += 1; bad_s += diff
            continue
        n += 1
        if diff:
            bad += 1
            bad_dates.append(d)
            if len(ex) < 3:
                ex.append((d, int(c), s['txo_call_oi'], int(p), s['txo_put_oi']))
    old_ltd = sum(1 for d in bad_dates if d < '2008-12-01')
    P(f"5. 內部一致性：opt_daily_TXO 各履約價未平倉加總 vs pcr 表的買權／賣權未平倉量：非結算日比對 {n:,} 天，不一致 {bad}"
      f"（其中 {old_ltd} 天在 2008-12 以前：舊制最後交易日在最後結算日的前一天，行情表仍列出到期契約；2008-12 以後不一致 {bad - old_ltd} 天 {[d for d in bad_dates if d >= '2008-12-01'][:10]}）。{ex if bad else ''}"
      f" 選擇權結算日 {n_s} 天另計（其中 {bad_s} 天不一致：行情表在結算日仍列出當日到期契約的未平倉，pcr 表不含，屬定義差異）。")
    res['opt_oi_vs_pcr'] = {'non_settlement_days': n, 'diff': bad, 'examples': ex, 'settlement_days': n_s, 'settlement_days_diff': bad_s}

    # 大額交易人全市場 OI vs 行情表（定義不同，只報比值分布，不當成錯誤）
    ratios = []
    for r in summ:
        if r['lt_tx_market_oi'] in ('', '0') or r['tx_oi_total'] == '':
            continue
        calc = float(r['tx_oi_total']) + (float(r['mtx_oi_total'] or 0)) / 4 + (float(r['tmf_oi_total'] or 0)) / 20
        ratios.append(float(r['lt_tx_market_oi']) / calc)
    ratios.sort()
    q = lambda p: ratios[min(len(ratios) - 1, int(p * len(ratios)))]
    P(f"6. 參考：大額交易人表的「TX 全市場未沖銷部位數」÷ 行情表（TX＋MTX/4＋TMF/20 未沖銷加總），{len(ratios):,} 天："
      f"最小 {ratios[0]:.3f}、10% {q(.1):.3f}、中位 {q(.5):.3f}、90% {q(.9):.3f}、最大 {ratios[-1]:.3f}。"
      "兩者不相等（期交所大額交易人表的全市場部位有自己的歸戶／折算口徑），算大額交易人占比時分母請用同一張表的 market_oi，不要混用。")
    res['large_market_oi_over_quotes'] = {'n': len(ratios), 'min': ratios[0], 'p10': q(.1), 'median': q(.5), 'p90': q(.9), 'max': ratios[-1]}

    # 最後結算價 vs 行情表（到期日當天到期契約的列）
    n = zero = eq = miss_ = 0
    for r in rd('fsp_index_futures.csv.gz'):
        d, cm, v = r['final_settlement_date'], r['contract_month'].strip(), fnum(r['fsp_0'])
        if v is None or not re.fullmatch(r'\d{6}', cm):
            continue
        row = tx_reg.get(d, {}).get(cm)
        if row is None:
            miss_ += 1
            continue
        n += 1
        sv = fnum(row['settle'])
        zero += sv in (None, 0.0)
        eq += sv is not None and abs(sv - v) <= 0.5
    P(f"7. 參考：最後結算價表（TX 月契約 {n + miss_} 個月）對行情表到期日當天的到期契約列：有列 {n} 個月（其中結算價欄是 0 或空白 {zero}、等於最後結算價 {eq}），"
      f"沒有列 {miss_} 個月（2008-11 以前最後結算日是最後交易日的次一營業日，當天行情表已無該契約）。最後結算價請一律用 fsp_index_futures／fsp_index_options 表。")
    res['fsp_vs_quotes'] = {'rows_found': n, 'settle_zero_or_blank': zero, 'equal': eq, 'no_row': miss_}

    # 第二來源 Andrew vs 官方
    n = bad = 0
    ex = []
    MAP = {'外資BC口數': 'inst_txo_foreign_c_buy_oi', '外資SC口數': 'inst_txo_foreign_c_sell_oi', '外資BP口數': 'inst_txo_foreign_p_buy_oi',
           '外資SP口數': 'inst_txo_foreign_p_sell_oi', '自營BC口數': 'inst_txo_dealer_c_buy_oi', '自營SP口數': 'inst_txo_dealer_p_sell_oi',
           '外資BC金額': 'inst_txo_foreign_c_buy_oi_amt_k', '外資SP金額': 'inst_txo_foreign_p_sell_oi_amt_k'}
    andrew_days = 0
    for r in rd('secondary_andrew_options.csv.gz'):
        s = by.get(r['date'])
        if not s or s.get('inst_txo_foreign_c_buy_oi', '') == '':
            continue
        andrew_days += 1
        for k, k2 in MAP.items():
            a_, b_ = fnum(r.get(k)), fnum(s.get(k2))
            if a_ is None or b_ is None:
                continue
            n += 1
            if abs(a_ - b_) > 0.5:
                bad += 1
                if len(ex) < 6:
                    ex.append((r['date'], k, a_, b_))
    P(f"8. 第二來源 Andrew 的選擇權表（外資／自營 買賣權 買方賣方 未平倉口數與金額）vs 官方近三年（臺指選擇權）：重疊 {andrew_days} 天、比對 {n:,} 格，不一致 {bad}。{ex if bad else ''}")
    res['andrew_vs_official'] = {'days': andrew_days, 'cells': n, 'diff': bad, 'examples': ex}

    # 散戶多空比摘要
    for key in ['mtx_retail_ratio_official', 'mtx_retail_ratio_secondary', 'tmf_retail_ratio_official']:
        v = sorted(float(r[key]) for r in summ if r.get(key) not in ('', None))
        if v:
            q = lambda p: v[min(len(v) - 1, int(p * len(v)))]
            dd = [r['date'] for r in summ if r.get(key) not in ('', None)]
            P(f"9. {key}：{min(dd)}～{max(dd)}，{len(v)} 天；最小 {v[0]:.3f}、10% {q(.1):.3f}、中位 {q(.5):.3f}、90% {q(.9):.3f}、最大 {v[-1]:.3f}")
            res[key] = {'first': min(dd), 'last': max(dd), 'n': len(v), 'min': v[0], 'p10': q(.1), 'median': q(.5), 'p90': q(.9), 'max': v[-1]}

    (HERE / 'coverage.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    tail = (HERE / 'COVERAGE_notes.txt')
    body = '\n'.join(out) + '\n'
    if tail.exists():
        body += '\n' + tail.read_text(encoding='utf-8')
    (HERE / 'COVERAGE.txt').write_text(body, encoding='utf-8')


if __name__ == '__main__':
    main()
