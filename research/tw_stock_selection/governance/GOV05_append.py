#!/usr/bin/env python3
"""GOV-05：研究根目錄早期回測（bt_revenue 等 11 檔）逐檔對帳，以更正列入帳（D-023(5)；D-013 只增不改；MT_SPEC v1.3 6.0、6.1、2.7(b2)）。

用法（python3 -I -B，於 governance/ 內）：
  GOV05_append.py plan     只印合計，不寫檔
  GOV05_append.py csv      寫 GOV05_RECON.csv（每來源一列）
  GOV05_append.py append   經 gov03_registry.append_rows 追加 12 列（11 來源＋1 結案列）；帳尾須為第 324 列 CORR-D022-O5_MISSING_CLOSE；重複執行會拒絕
凍結：追加後一律以 gov03_freeze.py 更新 FREEZE.sha256（逐次累加錨點，不另寫凍結程式）。

計數規則（與 GOV-03 第三節、GOV-04 第三節一致，取嚴）：
  N（正式）：原檔報告了績效、可被挑選的候選規則或參數格（含五分位最高組、前 N 檔組合、濾網變形、出場變形、可成交事件規則、曾被挑選的混合配置）。
  只入 N_upper：同一規則只換成交時點或換股日、資料版本（近似處置名單、存活者子集）、上櫃短窗、前視或不可成交的事件窗、
                描述用價差（每個訊號的 Q5−Q1 一項；同訊號另建的前 N 檔組合不另計）、與既有帳列同規則的重算。
  不計：只換成本或現金利率、子期間切分（IS／OOS／FULL、年度、子樣本）、對照組（0050、等權、上市同期間對照）、純統計（t 值、校對召回率）、
        資金規模（容量）掃描、與既有帳列逐位相同的格（同一函式 bt_final_rule.run 的 FINAL_R5）。
  每來源都不在第 284 列下界內（o5 missing_members 未收錄），所以 N_upper 增量＝N＋只入 N_upper。
只讀 governance/ 內檔案；核對時讀的是研究根目錄的 bt_*.py 與 output/*.json 的鍵名（未看報酬數值）。
"""
import csv, io, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

D = '2026-12-07'
N0, NU0 = 6288, 11642
TAIL = ('324', 'CORR-D022-O5_MISSING_CLOSE')
FAM = {
    'F01_SURGE_SELECT': 'SURGE 主策略選股定義', 'F09_EVENT': '個股公司事件策略', 'F10_DISPOSAL': '處置股策略',
    'F13_MULTIFACTOR': '多因子選股混合', 'F15_STANDALONE_OTHER': '其他獨立策略', 'F17_SURGE_DATA_ENGINE': 'SURGE 資料／引擎版本',
}

# (來源, 帳列代號尾, N, 只入N_upper, 家族, 事前登記, 證據路徑, 計 N 的格, 只入 N_upper 的格, 不計／備註, 已涵蓋情形)
S = [
    ('bt_revenue.py', 'BT_REVENUE', 7, 12, 'F01_SURGE_SELECT', '是（docstring「事前固定的檢定，全部報告，不挑選」，無 PREREG 檔）',
     'bt_revenue.py；output/bt_revenue.json（day11、day15 各 7 鍵＋_info）',
     '換股日 11 日版 R1 yoy 五分位最高組、R2 yoy3 五分位最高組、R3 前 300 名 yoy3 前 30、R4 營收創 12 月新高且 yoy>0 事件組合、'
     'R5 52 週高點×yoy3 百分位平均前 30（現行主策略原始選格）、R5b 只用 52 週高點前 30、R6 前 100 名 yoy3 前 30 共 7',
     '換股日 15 日版同 7 格（只換換股日／成交時點）7＋訊號價差 5（yoy、yoy3、R4 事件−其餘、R5 合成分數、52 週高點各一項 Q5−Q1）',
     '0050、可投資全體等權、前 300 名等權為對照不計；成本 1% 版不計；15 日版價差不另計；R5b 原註「control」，但為可被挑選的單訊號規則，取嚴入 N',
     '未涵蓋：o5 未收錄；第 286 列 bt_revenue_robust 的 R5_base 只是重算（只入 N_upper），第 291 列 FINAL_R5 另加處置濾網，格不同'),
    ('bt_52w_oos.py', 'BT_52W_OOS', 4, 4, 'F13_MULTIFACTOR', '是（docstring「規則與第一輪完全相同，事前固定，不調參」）',
     'bt_52w_oos.py；output/bt_52w_oos.json（19 鍵＝5 變形×3 期間＋存活者 4）',
     'A 全體五分位最高組、B 前 300 名前 30、C 前 500 名前 50、D 前 30 剔高波動一半 共 4（月底換股，2005～2026）',
     'E 延後一天執行 1（成交時點）＋52 週高點訊號 Q5−Q1 價差 1＋存活者偏誤 k66 現存股子集 A、B 2（資料版本）',
     'IS／OOS／FULL 為子期間切分不計；存活者段「全部上市」為子期間重算不計；docstring 所稱「第一輪」不在本研究資料夾（見 TXT 第四節）',
     '部分相關：第 110 列 S33（SURGE 名單內 52 週高點濾網）、agents/seasonal_statarb s5 沿用 B 版改 t−1 資訊，均為不同格；本來源格未涵蓋'),
    ('bt_more_methods.py', 'BT_MORE_METHODS', 10, 5, 'F13_MULTIFACTOR', '是（docstring「擇時開關事前固定」）',
     'bt_more_methods.py；output/bt_more_methods.json（24 鍵）',
     'M1 12-1 動能、M2 低波動、M3 避開樂透、M4 短期反轉 各×（全體五分位最高組、前 300 名前 30）8＋T1 52 週高點前 30 加 200 日線擇時 1＋T2 最終規則加 200 日線擇時 1',
     'M1～M4 訊號 Q5−Q1 價差 4＋T1 無擇時版（52 週高點前 30 重算，與本次 bt_52w_oos B 同規則、可投資條件略異）1',
     'IS／OOS 子期間不計；T2 無擇時版＝bt_final_rule.run(yoy3) 逐位同格（第 291 列 FINAL_R5），不重計；0050、現金月比率不計；T1、T2 擇時格屬 F05，主表家族取多數 F13',
     '部分相關：第 237 列 LONG-TIMING（timing_switch 照本檔規則改套 SURGE 20 年版）、第 301 列 timing_daily，基底不同，不抵銷；本來源格未涵蓋'),
    ('bt_value_avoid.py', 'BT_VALUE_AVOID', 5, 6, 'F13_MULTIFACTOR', '是（docstring「事前固定的檢定」）',
     'bt_value_avoid.py；output/bt_value_avoid.json（8 鍵）',
     'V1 殖利率、V2 淨值股價比、V3 盈餘殖利率 五分位最高組 3＋V4 R5 剔 PB 最貴 1/5 1＋V5 52 週高點＋yoy3＋1/PB 前 30 1',
     'V1～V3 價差 3＋R5_same_window 重算 1＋D1 R5 剔處置中個股（＝FINAL_R5 規則的原始檢定，2021-09 起重算）1＋D2 處置股對其他股下一期差 1（描述）',
     '同窗 R5 為對照性質但比照第 295 列 bt_flows「R5_same_window」只入 N_upper；V4、V5、D1 屬 F04，主表家族取多數 F13',
     '部分相關：第 291 列 FINAL_R5（R5＋處置濾網）已入 N，D1 為同規則重算；本來源其他格未涵蓋'),
    ('bt_rule_events.py', 'BT_RULE_EVENTS', 6, 8, 'F09_EVENT', '否（docstring 列出 E1～E6，無「全部報告」字樣）',
     'bt_rule_events.py；output/bt_rule_events.json（14 鍵）',
     'E1 除息前 10 日、除息前一日→後 20 日 2＋E3 處置結束→後 20 日 1＋E4 投信季底作帳最後 10 日、新季前 10 日 2＋E6 農曆年前 5 日 0050 1（可成交、報告扣成本淨值）',
     'E2 注意股公告收盤進場 1／5／20 日 3、E3 處置開始前一日進場 1（公告在盤後，前視）＋E5 鎖漲停收盤買進 3 種持有（實際買不到，不可成交）＋E6 月初效應 0050 [-1,+3] 1（與第 304 列 w12_turn_of_month 主規格同規則重算）',
     '事件 t 值、命中率為統計量不計；可成交版本在 bt_rule_events2；E3 屬 F10、E6 屬 F07，主表家族取多數 F09',
     '部分相關：第 294 列 events（除息日曆、處置分組）、GOV-03 w12_pre_holiday（農曆年 1～3 日窗）、第 304 列 w12_turn_of_month；窗與標的不同者不抵銷'),
    ('bt_rule_events2.py', 'BT_RULE_EVENTS2', 6, 2, 'F15_STANDALONE_OTHER', '否',
     'bt_rule_events2.py；output/bt_rule_events2.json（8 鍵）',
     "E2' 注意股隔日收盤進場持有 5／20 日 2＋E5' 鎖漲停隔日開盤買至收盤、持有 5 日、觸及漲停未鎖收盤買 3＋E1' 搶息逐日組合（流動股、≥5 檔）1",
     "E3' 處置第一天收盤進場→處置結束 1（處置策略 base，處置家族第 73、74 列已有帳列；比照第 294 列處置 base 重現）＋E3' 處置結束後 20 日 1（與 bt_rule_events E3 同規則重算）",
     "E5' 三格屬短線規則（比照第 296 列 short_term 記 F15），主表家族取多數；E2' 屬 F10、E1' 屬 F09",
     '部分相關：第 292 列 attention_disposal_mechanism（B 規則為連續注意，格不同）；本來源其他格未涵蓋'),
    ('bt_disposal_strategy.py', 'BT_DISPOSAL_STRATEGY', 0, 2, 'F10_DISPOSAL', '否',
     'bt_disposal_strategy.py；output/bt_disposal_strategy.json（15 鍵）；output/disposal_daily_returns.csv',
     '無',
     '處置第一天收盤買、最後一天收盤賣、等權：閒置現金版 1＋閒置 0050 版 1（處置 base 與其閒置變形，比照第 294 列「處置 base 重現」「閒置 0050 版」只入 N_upper）',
     '來回成本 0.5%／1%／1.5% 只換成本不計；子樣本 t 值、投入日超額為統計不計；0050 對照不計',
     '已部分涵蓋：處置策略本體屬第 73 列 O9、第 74 列 O13（處置腿重建）與第 11 列 o_disposal_rejudge；本檔為原始實作，只入 N_upper'),
    ('bt_disposal_robust.py', 'BT_DISPOSAL_ROBUST', 6, 3, 'F10_DISPOSAL', '否',
     'bt_disposal_robust.py；output/bt_disposal_robust.json（9 鍵）',
     '出場提前 2 日 1、只持有前 5 日 1、只做 90 日內首次處置 1（出場／濾網變形，比照第 294 列 events 出場時點入 N）＋0050／選股規則／處置三方配置 50/40/10、30/50/20、60/30/10 3（「最終配置」由此挑選，比照第 287 列 bt_aggressive 混合入 N）',
     'base 重算 1＋進場延後 1 日 1（成交時點）＋配置 40/40/20 1（與第 287 列 bt_aggressive「0050 40%＋選股30 40%＋處置 20%」同規則重算）',
     '延後 1 日且成本 1% 只換成本不計；2026-08-10 後事件為子期間不計；0050 100%、規則 100%（＝FINAL_R5 逐位同格）、處置 100%（＝base 月化）不計；50/50/0 與第 291 列 BLEND_50 同格不計；配置 t 值不計',
     '部分相關：第 287、291 列；出場與首次處置格未見於 O9／O13 帳列明細，依較嚴原則入 N'),
    ('bt_disposal_proxy_history.py', 'BT_DISPOSAL_PROXY_HISTORY', 0, 1, 'F10_DISPOSAL', '否',
     'bt_disposal_proxy_history.py；output/bt_disposal_proxy_history.json（4 鍵）',
     '無',
     '以價格近似規則重建處置名單、處置第一天收盤買持有 10 日 1（同一處置規則換資料版本）',
     '2005～2015-05、2015-06～2021-09、2021-10 起三段為子期間不計；召回率／精確率校對不計',
     '部分相關：agents/disposal_bear_longhistory 逐字沿用本近似規則，其淨值已在第 71 列 FAM-SHORT（只入 N_upper）；本列為事件均值版，另計 N_upper 1'),
    ('bt_disposal_tpex.py', 'BT_DISPOSAL_TPEX', 0, 1, 'F10_DISPOSAL', '否',
     'bt_disposal_tpex.py；output/bt_disposal_tpex.json（2 鍵）',
     '無',
     '上櫃 2025-09-24 起短窗套用同一處置規則 1（比照 GOV-04「上櫃短窗只入 N_upper」）',
     '上市同期間為對照／子期間不計',
     '未涵蓋（短窗資料版本）'),
    ('bt_cash_execution.py', 'BT_CASH_EXECUTION', 2, 2, 'F17_SURGE_DATA_ENGINE', '否',
     'bt_cash_execution.py；output/bt_cash_execution.json（10 鍵；6 模式×5 資金規模＋理想版＋自我檢查）',
     '整股「只選買得起」版（改變選股名單）1＋零股前 20 檔版（改檔數）1',
     '整股跳過買不起 1、零股 1（同一規則換執行方式；手續費下限 1／20 元為成本不另計）',
     '自我檢查（重現 bt_final_rule 毛報酬）、理想分數股含成本、零股滑價 0.4%（只換成本）不計；資金 30 萬～3,000 萬 5 檔為容量掃描不計（比照第 286 列「容量不計」）；N 兩格屬 F01，主表依程式性質記 F17',
     '部分相關：第 291 列 FINAL_R5（本檔規則來源）；第 286 列 n20 是 R5 無處置濾網、等權理想成交，格不同'),
]


def table():
    out, nu, n = [], NU0, N0
    for (src, tag, dn, du, fam, pre, ev, why_n, why_u, note, cov) in S:
        add = dn + du
        nu_prev, nu = nu, nu + add
        n_prev, n = n, n + dn
        belong = 'N＋N_upper' if dn and du else ('N' if dn else 'N_upper')
        out.append(dict(src=src, tag=tag, n=dn, u=du, cnt=add, add=add, nu_prev=nu_prev, nu=nu, n_prev=n_prev, n_cum=n, fam=fam, pre=pre,
                        ev=ev, why_n=why_n, why_u=why_u, note=note, cov=cov, belong=belong))
    return out


def check():
    t = table()
    assert len(t) == 11 and len({r['src'] for r in t}) == 11
    assert sum(r['n'] for r in t) == 46 and sum(r['u'] for r in t) == 46
    return t


def plan():
    t = check()
    dn = sum(r['n'] for r in t); du = sum(r['add'] for r in t)
    print(f'來源 {len(t)}；計入 N {dn}；只入 N_upper {sum(r["u"] for r in t)}；實跑計入合計 {sum(r["cnt"] for r in t)}')
    print(f'N {N0:,}→{N0 + dn:,}；N_upper {NU0:,}→{NU0 + du:,}')
    for r in t:
        print(f'{r["src"]:32s} N={r["n"]:>3} U={r["u"]:>3} ΔNU={r["add"]:>3} {r["belong"]:10s} {r["fam"]}')


def write_csv(path=HERE / 'GOV05_RECON.csv'):
    t = check()
    cols = ['來源', '證據路徑', '計入格數', '計入N', '只入N_upper', 'N_upper增量', '建議歸屬', '已涵蓋情形', '家族', '事前登記', '理由']
    buf = io.StringIO(newline='')
    w = csv.writer(buf, lineterminator='\r\n')
    w.writerow(cols)
    for r in t:
        why = f'計 N：{r["why_n"]}。只入 N_upper：{r["why_u"]}。不計／備註：{r["note"]}'
        w.writerow([r['src'], r['ev'], r['cnt'], r['n'], r['u'], r['add'], r['belong'], r['cov'], r['fam'], r['pre'], why])
    Path(path).write_bytes(buf.getvalue().encode('utf8'))
    print(f'寫入 {Path(path).name}：{len(t)} 列')


def rows():
    t = check()
    R = []
    for r in t:
        R.append(dict(
            題目代號=f'CORR-D023-{r["tag"]}', 日期=D, 家族=r['fam'], 家族名稱=FAM[r['fam']], 事前登記=r['pre'], PREREG_sha256='',
            計入試驗數=r['n'], 實跑格數=r['cnt'],
            來源檔=f'{r["ev"]}；DECISIONS D-023(5)（開 GOV-05）；governance/GOV05_RECON.csv、GOV05_RECON.txt',
            結論=(f'更正列：研究根目錄早期回測「{r["src"]}」帳上查無列（o5 missing_members 亦未收錄）；核實計入 {r["cnt"]} 格，'
                 f'計入正式 N {r["n"]}（{r["why_n"]}），只入 N_upper {r["u"]}（{r["why_u"]}）；不計：{r["note"]}；涵蓋：{r["cov"]}'),
            MON稽核='否', 保存序列數估=0, 序列覆蓋='無（output/*.json 只有摘要統計；disposal_daily_returns.csv 只有處置 base 日報酬）', 序列檔='',
            對帳備註=f'N +{r["n"]}；N_upper：{r["nu_prev"]:,}→{r["nu"]:,}（本來源不在第 284 列下界內，增量＝N {r["n"]}＋只入 N_upper {r["u"]}）'))
    dn = sum(r['n'] for r in t); nu = t[-1]['nu']
    R.append(dict(
        題目代號='CORR-D023-GOV05_CLOSE', 日期=D, 家族='—', 家族名稱='更正列（跨家族，結案）', 事前登記='不適用', PREREG_sha256='',
        計入試驗數=0, 實跑格數=0,
        來源檔='governance/GOV05_RECON.csv、GOV05_RECON.txt；DECISIONS D-023(4)(5)、D-024；MT_SPEC v1.3 2.7',
        結論=(f'更正列（結案）：研究根目錄 bt_*.py 共 17 檔已全部在帳（GOV-04 已核 6 檔：bt_factor_search、bt_revenue_robust、bt_aggressive、bt_final_rule、'
             f'bt_flows、bt_institution_horizons；本次 11 檔 CORR-D023-*）；11 檔合計計入 {sum(r["cnt"] for r in t)} 格，正式 N {dn}、只入 N_upper '
             f'{sum(r["u"] for r in t)}；依 D-023(4)，industry t3 的 1,624 次模型內迴歸（不產生策略報酬）不計入試驗數；舊列一律不改'),
        MON稽核='否', 保存序列數估=0, 序列覆蓋='—', 序列檔='',
        對帳備註=f'N +0（11 列合計 N {N0:,}→{N0 + dn:,}）；N_upper：{nu:,}→{nu:,}（11 列合計 {NU0:,}→{nu:,}）'))
    return R, N0 + dn, nu


def append():
    last, _ = GR.last_row()
    if (last['序'], last['題目代號']) != TAIL:
        raise GR.RegistryError(f'帳尾不是第 324 列 {TAIL[1]}（現為 {last["序"]} {last["題目代號"]}），拒絕追加')
    R, n_new, nu_new = rows()
    (head, nlines), seq, cum = GR.append_rows(R)
    if cum != n_new:
        raise GR.RegistryError(f'累計 N {cum} 與預期 {n_new} 不符')
    print(dict(appended=len(R), last_seq=seq, N=cum, N_upper=nu_new, chain_head=head, lines=nlines))


def append_d027():
    """D-027(2)：bt_revenue day15 的 7 格改入正式 N（只增；N_upper 不變，該 7 格已在第 326 行 CORR-D023-BT_REVENUE 計入 N_upper）。"""
    last, _ = GR.last_row()
    if (last['序'], last['題目代號']) != ('336', 'CORR-D023-GOV05_CLOSE'):
        raise GR.RegistryError(f'帳尾不是序 336 CORR-D023-GOV05_CLOSE（現為 {last["序"]} {last["題目代號"]}），拒絕追加')
    nu = GR.tail(allow_unfrozen_tail=True)['N_upper']
    R = [dict(題目代號='CORR-D027-BT_REVENUE_DAY15', 日期='2026-12-07', 家族='F01_SURGE_SELECT', 家族名稱='SURGE 主策略選股定義',
              事前登記='是（bt_revenue.py docstring「事前固定的檢定，全部報告，不挑選」，無 PREREG 檔）', PREREG_sha256='',
              計入試驗數=7, 實跑格數=0,
              來源檔='bt_revenue.py；output/bt_revenue.json（day15 7 鍵）；governance/GOV05_RECON.csv；DECISIONS D-027(2)',
              結論=('更正列：依 D-027(2)，bt_revenue 換股日 15 日的 7 格（R1Q5、R2Q5、R3、R4、R5、R5b、R6）由「時點變形、只入 N_upper」改判為選擇格，'
                    '計入正式 N；這 7 格已在 CORR-D023-BT_REVENUE 計入 N_upper 與實跑格數，本列實跑格數 0、N_upper 不變；舊列一律不改'),
              MON稽核='否', 保存序列數估=0, 序列覆蓋='—', 序列檔='',
              對帳備註=f'N +7；N_upper：{nu:,}→{nu:,}（day15 7 格已在 N_upper，只改入正式 N）')]
    (head, nlines), seq, cum = GR.append_rows(R)
    print(dict(appended=len(R), last_seq=seq, N=cum, N_upper=nu, chain_head=head, lines=nlines))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'plan'
    try:
        {'plan': plan, 'csv': write_csv, 'append': append, 'd027': append_d027}[cmd]()
    except GR.RegistryError as e:
        print('拒絕：' + str(e), file=sys.stderr); sys.exit(2)
