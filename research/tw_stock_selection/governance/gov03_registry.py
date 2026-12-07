#!/usr/bin/env python3
"""GOV-03：trial_registry.csv 只增不改的追加與驗證工具（D-013、D-018 Q4、D-019；MON-58 G9）。

用法（python3 -I -B）：
  gov03_registry.py verify            驗證 PREFIX（第 1～275 行）＋逐列鏈式雜湊（registry_chain.txt）；不符即非零結束
  gov03_registry.py chain             只在「既有鏈與檔案一致」時，為檔尾新增列補寫鏈（首次建立時以 PREFIX 驗證為前提）
  gov03_registry.py append-gov03      追加 GOV-03 的更正列（CORR-D016、CORR-D018-*）；先驗證、後追加、再補鏈；重複執行會拒絕

設計
- 舊列不得改：PREFIX＝head -n 275 的 sha256（FREEZE.sha256 記載）；另以逐列鏈式雜湊 c_i＝sha256(c_{i-1} ∥ 第 i 行原始位元組)，
  c_0＝sha256("GOV-03 registry chain v1")。registry_chain.txt 每行「行號<TAB>c_i」。任何舊行被改，自該行起的鏈全部不符。
- 追加一律以檔案 'ab' 模式、CRLF、與 build_registry.py 相同的 csv 方言寫入；不重寫整檔。
- 只讀 governance/ 內檔案；不讀 agents/。
"""
import csv, hashlib, io, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REG = HERE / 'trial_registry.csv'
CHAIN = HERE / 'registry_chain.txt'
FREEZE = HERE / 'FREEZE.sha256'
PREFIX_LINES = 275
PREFIX_SHA = 'c4a175121ff8f5719da93afcb80d8e944707a8a3c7821aff600f2ba9c6ea271e'
SEED = hashlib.sha256('GOV-03 registry chain v1'.encode()).hexdigest()
COLS = ['序', '題目代號', '日期', '家族', '家族名稱', '事前登記', 'PREREG_sha256', '計入試驗數', '實跑格數', '累計N', '帳上累計記錄值',
        '來源檔', '結論', 'MON稽核', '保存序列數估', '序列覆蓋', '序列檔', '對帳備註']


class RegistryError(RuntimeError):
    pass


def raw_lines(path=REG):
    b = Path(path).read_bytes()
    if not b.endswith(b'\r\n'):
        raise RegistryError('trial_registry.csv 檔尾不是 CRLF（疑似被改寫）')
    return [x + b'\r\n' for x in b[:-2].split(b'\r\n')]


def chain_of(lines):
    c, out = SEED, []
    for ln in lines:
        c = hashlib.sha256((c + hashlib.sha256(ln).hexdigest()).encode()).hexdigest()
        out.append(c)
    return out


def read_chain(path=CHAIN):
    if not Path(path).exists():
        return []
    rows = []
    for s in Path(path).read_text(encoding='utf8').splitlines():
        if not s or s.startswith('#'):
            continue
        i, h = s.split('\t')
        rows.append((int(i), h))
    return rows


def verify(reg=REG, chain=CHAIN, require_chain=True):
    """回傳 dict(lines, prefix_ok, chain_ok, chain_len)。任何不符即 RegistryError。"""
    lines = raw_lines(reg)
    if len(lines) < PREFIX_LINES:
        raise RegistryError(f'行數 {len(lines)} < {PREFIX_LINES}（舊列遺失）')
    pre = hashlib.sha256(b''.join(lines[:PREFIX_LINES])).hexdigest()
    if pre != PREFIX_SHA:
        raise RegistryError(f'PREFIX 不符：{pre}（舊列被改）')
    stored = read_chain(chain)
    if not stored:
        if require_chain:
            raise RegistryError('registry_chain.txt 不存在或為空')
        return dict(lines=len(lines), prefix_ok=True, chain_ok=None, chain_len=0)
    calc = chain_of(lines)
    if len(stored) > len(lines):
        raise RegistryError(f'鏈長 {len(stored)} > 檔案行數 {len(lines)}（列被刪）')
    for i, h in stored:
        if calc[i - 1] != h:
            raise RegistryError(f'第 {i} 行鏈式雜湊不符（該行或其前某行被改）')
    if [i for i, _ in stored] != list(range(1, len(stored) + 1)):
        raise RegistryError('鏈檔行號不連續')
    return dict(lines=len(lines), prefix_ok=True, chain_ok=True, chain_len=len(stored), head=calc[len(stored) - 1])


def write_chain(reg=REG, chain=CHAIN):
    """先驗證既有鏈（或首次：只驗 PREFIX），再寫完整鏈。"""
    verify(reg, chain, require_chain=False)
    lines = raw_lines(reg)
    calc = chain_of(lines)
    txt = '# GOV-03 逐列鏈式雜湊（MON-58 G9）。c_0＝sha256("GOV-03 registry chain v1")；c_i＝sha256(c_{i-1} ∥ sha256(第 i 行含 CRLF))。\n' \
          '# 驗證：python3 -I -B gov03_registry.py verify\n' + ''.join(f'{i + 1}\t{h}\n' for i, h in enumerate(calc))
    Path(chain).write_text(txt, encoding='utf8')
    return calc[-1], len(calc)


def last_row(reg=REG):
    rows = list(csv.DictReader(io.StringIO(Path(reg).read_bytes().decode('utf8'), newline='')))
    return rows[-1], rows


def append_rows(new_rows, reg=REG, chain=CHAIN):
    """new_rows：dict 清單（不含 序、累計N、帳上累計記錄值；由此處依上一列計算）。"""
    verify(reg, chain, require_chain=False)
    last, rows = last_row(reg)
    codes = {r['題目代號'] for r in rows}
    for r in new_rows:
        if r['題目代號'] in codes:
            raise RegistryError(f'{r["題目代號"]} 已存在，拒絕重複追加')
    seq, cum = int(last['序']), int(last['累計N'])
    buf = io.StringIO(newline='')
    w = csv.DictWriter(buf, fieldnames=COLS, lineterminator='\r\n')
    for r in new_rows:
        seq += 1; cum += int(r['計入試驗數'])
        row = dict(r); row['序'] = seq; row['累計N'] = cum; row['帳上累計記錄值'] = cum
        w.writerow({k: row.get(k, '') for k in COLS})
    with open(reg, 'ab') as f:
        f.write(buf.getvalue().encode('utf8'))
    return write_chain(reg, chain), seq, cum


# ------------------------------------------------------------------ GOV-03 追加內容
def gov03_rows():
    D = '2026-12-07'
    F = {'F06_HEDGE_OVERLAY': '衍生品／反向 ETF 避險或槓桿疊加', 'F07_INDEX_TIMING': '大盤獨立擇時（TX／0050）', 'F05_REGIME_OVERLAY': '市場環境減碼層'}
    nu = [9857]          # N_upper 逐列

    def up(add):
        nu.append(nu[-1] + add); return f'N_upper：{nu[-2]:,}→{nu[-1]:,}'

    R = []
    R.append(dict(題目代號='CORR-D016', 日期=D, 家族='—', 家族名稱='更正列（不屬任何家族）', 事前登記='不適用', PREREG_sha256='',
                  計入試驗數=0, 實跑格數=0, 來源檔='governance/DECISIONS.md D-016；MULTIPLE_TESTING_SPEC v1.2 第 2.7 節；MON-58 G5',
                  結論='更正列：第 275 列（CORR-D011）對帳備註所記 N_upper＝9,654 更正為 9,857（D-016：另納入 LONG-S32 乾跑 200 條與 S51 3 格）；正式 N 不變；第 1～275 列一律不改',
                  MON稽核='MON-58 G5', 保存序列數估=0, 序列覆蓋='—', 序列檔='',
                  對帳備註='本列對 N 增量 0；N_upper：9,654→9,857（D-016）；之後各更正列對帳備註逐列記 N_upper 前值→新值'))
    R.append(dict(題目代號='CORR-D018-W3_RSRS', 日期=D, 家族='F07_INDEX_TIMING', 家族名稱=F['F07_INDEX_TIMING'], 事前登記='是（原題 PREREG 2026-10-27T12:48:11Z）',
                  PREREG_sha256='97dbf5fd05fb0b548b219d9dcd9b06bd94156aaa285caea982c1d0a0beef52e5', 計入試驗數=72, 實跑格數=72,
                  來源檔='agents/w3_rsrs_timing/（PREREG.variants.grid、results.variants 72 組）；DECISIONS D-018 Q4；GOV03_RECON.txt',
                  結論='更正列：原題（2026-10-27，o5 前）未入任何帳列；o5 族群因無淨值檔只列 missing_members 合成成員 w3_rsrs（敏感度用，不計 N）；補計 72 格（3 score×3 N×2 M×2 門檻×2 濾網，主規格含於其中）',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='無（results.json 只有各期摘要與年報酬；程式可重跑）', 序列檔='',
                  對帳備註='N +72；' + up(72) + '；原題判定不可用（72 組全不過）'))
    R.append(dict(題目代號='CORR-D018-O_EXT_ZHENG2', 日期=D, 家族='F06_HEDGE_OVERLAY', 家族名稱=F['F06_HEDGE_OVERLAY'], 事前登記='否（外部專案查核，無 PREREG）',
                  PREREG_sha256='', 計入試驗數=633, 實跑格數=642,
                  來源檔='agents/o_ext_zheng2_signal/（grid_neighborhood.csv 630 列；results.main、results.robustness）；DECISIONS D-018 Q4；GOV03_RECON.txt',
                  結論='更正列：2026-11-12 外部專案 zheng2-signal 查核未入任何帳列；FINDINGS 4.6 自述以 630 組試驗算 DSR；補計 633＝630 組參數鄰域（MA 5×BUF 6×階梯 7×高點視窗 3，作者參數點含於其中）＋規則拆解 3（純逆勢、純順勢、去槓桿版）',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='無（鄰域只存摘要統計；程式可重跑）', 序列檔='',
                  對帳備註='N +633；' + up(642) + '（另 9 格只入 N_upper：j1～j5 成交日偏移 5、合成資料版本 synB／ALLsynA／ALLsynB 3、開盤成交 1；成本／現金利率版不計，與全帳慣例同）；比照 NEW-06-POST「事後敏感度保守另計」'))
    R.append(dict(題目代號='CORR-D018-W3_ADR25', 日期=D, 家族='F07_INDEX_TIMING', 家族名稱=F['F07_INDEX_TIMING'], 事前登記='是（原題 PREREG 2026-10-27T12:27:51Z）',
                  PREREG_sha256='8dff9100cb65efca32262c1775deeaab41d9cd4547e94a4c7373ee1c6fce84c6', 計入試驗數=10, 實跑格數=10,
                  來源檔='agents/w3_adr25_breadth_timing/（PREREG.variants：8 組＋Q 版 2 組）；DECISIONS D-018 Q4；GOV03_RECON.txt',
                  結論='更正列：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成成員 w3_adr（不計 N）；補計 10 格',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='無（只有摘要與交易明細；程式可重跑）', 序列檔='',
                  對帳備註='N +10；' + up(10) + '；原題判定不可用'))
    R.append(dict(題目代號='CORR-D018-W4_0050_DRAWDOWN_ADD', 日期=D, 家族='F07_INDEX_TIMING', 家族名稱=F['F07_INDEX_TIMING'], 事前登記='是（原題 PREREG 2026-10-27T09:40:36）',
                  PREREG_sha256='de043c7059a9eaca72c4f1214d4539d865f578d91bfb70ece2b7f01639e468a3', 計入試驗數=6, 實跑格數=6,
                  來源檔='agents/w4_0050_drawdown_add/（PREREG.strategies、reserve_sens）；DECISIONS D-018 Q4；GOV03_RECON.txt',
                  結論='更正列：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成成員 w4_ddadd（不計 N）；補計 6 格＝加碼主規格＋預備金敏感度 S1～S3＋KD、KD_same（DCA_same、DCA_1、LUMP 為對照，不計）',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='無（只有 XIRR／事件摘要；程式可重跑）', 序列檔='',
                  對帳備註='N +6；' + up(6) + '；原題判定不可用'))
    R.append(dict(題目代號='CORR-D018-W12_PRE_HOLIDAY_0050', 日期=D, 家族='F07_INDEX_TIMING', 家族名稱=F['F07_INDEX_TIMING'], 事前登記='是（原題 PREREG 2026-10-27T13:51:03，未存 sha）',
                  PREREG_sha256='', 計入試驗數=15, 實跑格數=18,
                  來源檔='agents/w12_pre_holiday_0050/（results.S2S3_event 18 鍵）；DECISIONS D-018 Q4；GOV03_RECON.txt',
                  結論='更正列：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成成員 w12_preholiday（不計 N）；補計 15 格＝窗口 5（main_h1、var_h2、LNY_h1～h3）×標的 3（0050、股池等權、加權指數）',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='部分（只有事件日曆與主版事件明細）', 序列檔='w12_pre_holiday_0050/results.json',
                  對帳備註='N +15；' + up(18) + '（另 3 格只入 N_upper：股池 T-1 開盤成交 2、含颱風前視診斷 1）'))
    R.append(dict(題目代號='CORR-D018-W12_FOREIGN_FLOW_BOLLINGER', 日期=D, 家族='F07_INDEX_TIMING', 家族名稱=F['F07_INDEX_TIMING'], 事前登記='是（原題 PREREG 2026-10-27T13:55:07，未存 sha）',
                  PREREG_sha256='', 計入試驗數=18, 實跑格數=20,
                  來源檔='agents/w12_foreign_flow_bollinger_timing/（PREREG.signal.grid_all_reported、results.variants 18 組）；DECISIONS D-018 Q4；GOV03_RECON.txt',
                  結論='更正列：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成成員 w12_ffboll（不計 N）；補計 18 格（F1／F5×N 60／120／252×k 1.0／1.5／2.0）',
                  MON稽核='否', 保存序列數估=1, 序列覆蓋='部分（只存主版每日淨報酬）', 序列檔='w12_foreign_flow_bollinger_timing/main_daily.csv.gz',
                  對帳備註='N +18；' + up(20) + '（另 2 格只入 N_upper：主版 t+1 收盤成交、現金 1% 敏感度）'))
    R.append(dict(題目代號='CORR-D018-BREADTH_DERISK', 日期=D, 家族='F05_REGIME_OVERLAY', 家族名稱=F['F05_REGIME_OVERLAY'], 事前登記='是（原題 PREREG 2026-10-27T12:16:59Z）',
                  PREREG_sha256='ea3ab096d035d2b6ce76755fd5272d2c71e2cd99e1add5de793a1cff168f7cd2', 計入試驗數=0, 實跑格數=0,
                  來源檔='agents/o_main_spa_breaks/data/family_members.csv（breadth_derisk 200 條，F_long＝False）；第 71 列 FAM-SHORT；DECISIONS D-012、D-018 Q4',
                  結論='更正列（確認，不改數）：breadth_derisk 已涵蓋——o5 族群 200 條（非長歷史）屬第 71 列 FAM-SHORT 4,553 條，依 D-012 計入 N_upper、不計正式 N；本列只供題名檢索',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='—（序列已由第 71 列計入）', 序列檔='breadth_derisk/navs_selval.parquet；breadth_derisk/navs_hold.parquet',
                  對帳備註='N +0；' + up(0) + '（已含於 D-012 的 4,553）'))
    R.append(dict(題目代號='CORR-D018-O5_MISSING_MEMBERS', 日期=D, 家族='—', 家族名稱='更正列（跨家族，待核）', 事前登記='不明',
                  PREREG_sha256='', 計入試驗數=0, 實跑格數=116,
                  來源檔='agents/o_main_spa_breaks/data/missing_members.csv（121 條）；DECISIONS D-018 Q4；GOV03_RECON.txt 第四節',
                  結論='更正列（不確定、較嚴）：o5 missing_members 121 條中，扣本次已補 5 題（5 條）後，116 條來自 39 個帳上以「agents/<資料夾>/」查無列的來源（output/bt_factor_search 43、w1／w3／w4／w12 規則 22 題 22 條、industry 6 等）；各題實跑格數未核，以每條至少 1 格為下界計入 N_upper',
                  MON稽核='否', 保存序列數估=0, 序列覆蓋='無（o5 以相似成員合成，只作敏感度）', 序列檔='o_main_spa_breaks/data/missing_members.csv',
                  對帳備註='N +0；' + up(116) + '（下界，待 GOV-04 逐題核格數；核出後以新更正列把應計入 N 者移入 N，N_upper 只增不減）'))
    return R, nu[-1]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'verify'
    if cmd == 'verify':
        print(verify())
    elif cmd == 'chain':
        print(write_chain())
    elif cmd == 'append-gov03':
        rows, n_upper = gov03_rows()
        (head, n), seq, cum = append_rows(rows)
        print(dict(appended=len(rows), last_seq=seq, N=cum, N_upper=n_upper, chain_head=head, lines=n))
    else:
        raise SystemExit('未知指令')


if __name__ == '__main__':
    try:
        main()
    except RegistryError as e:
        print('拒絕：' + str(e), file=sys.stderr); sys.exit(2)
