#!/usr/bin/env python3
"""N07b F-CAP 資金掃描：純函式庫（PREREG.txt 第十節；不算任何報酬）。

只處理「股價、成交值、漲跌停價、是否有成交、合格與分數、E0 的 0050 部位占比與衛星持股」這些容量輸入，
輸出只有比例、次數與 C*。本檔不讀檔、不連網、不載入面板；真實資料的組裝在 fcap.py，合成資料在 fcap.py --dry 與 test_fcap.py。

口徑（照 PREREG 第十節與 N07 fcap.py；有解讀空間處見 FCAP_QUESTIONS.md，未自行決定的地方都照 N07 fcap.py 原樣）：
  - 建籃執行日 e（訓練窗內）：t＝e−1；ON[e] 為 off，且 ON[t] 為 on（轉弱）或 t 是月底（off 期間月底重建）。與 N07 fcap.py 相同；不依位移改變。
  - 主口徑目標金額＝c × w50(e) × 0.5；w50(e)＝該資金 c、該位移 E0 在 e 收盤的 0050 部位占淨值比例（1 − 個股市值占比）。
  - 累積淨值口徑（N07 原算法，只另報）＝E0 淨值(e) × w50(e) × 0.5。
  - 每檔目標＝目標金額 ÷ K（K＝5）；e 收盤無成交或收盤 ≥ 漲停 → 該檔 0（照 N07 fcap.py 與 PREREG 4.4「名額留 0050」）；
    張數＝floor(每檔目標 ÷ (收盤×1000))，且 ≤ floor(上限比例 × 當日成交值 ÷ (收盤×1000))。一般口徑上限 5%；嚴格口徑上限 1% 且當日成交值 < 1,000 萬記 0。
  - 可建比例＝實買金額 ÷ 目標金額。
  - C*＝最小資金格 c，使 c、c+10、c+20、c+30 萬在位移 0～3、兩格的中位數都 ≥ 60%（32 個中位數全過）；c+30 萬超過 500 萬即不成立。
"""
import re
import numpy as np

K = 5
HALF = 0.5
V60_MIN = 3e7
POOL_MIN = 20
GATE = 0.60
LOT = 1000.0
CAP_FRAC = 0.05
STRICT_CAP_FRAC = 0.01
STRICT_AMT_MIN = 1e7
GRID = tuple(int(x) for x in range(500_000, 5_000_001, 100_000))   # 50 萬～500 萬，每 10 萬一格，共 46 格
SHIFTS = (0, 1, 2, 3)
CELLS = ('CT12_HALF', 'CT1_HALF')
SPAN = 3                                                          # c 往上連續 3 格（+10、+20、+30 萬）
STEP = 100_000


# ------------------------------------------------------------------ 建籃日與 off 段
def exec_days(ON, month_end, TA, TB):
    """訓練窗 (TA, TB] 內的建籃執行日 e（與 N07 fcap.py 相同）。"""
    return [e for e in range(TA + 1, TB + 1) if (not ON[e]) and (ON[e - 1] or month_end[e - 1])]


def off_segment_ids(ON, EX):
    """每個執行日所屬 off 段的序號（0 起，依時間；只給序號，不給日期）。同一段連續 off。"""
    seg, cur, first = {}, -1, True
    for e in EX:
        if first or ON[e - 1]:                                   # 轉弱日開新段；窗內第一次（段可能始於 TA 之前）也開新段
            cur += 1
        seg[e] = cur
        first = False
    return seg


# ------------------------------------------------------------------ 合格與排名
def eligible(UA_t, V60_t, nbar_t, g0, g21, g252):
    """PREREG 4.3 的合格條件（不含持股排除）。"""
    ok = UA_t & (V60_t >= V60_MIN) & (nbar_t >= 253)
    ok = ok & np.isfinite(g0) & np.isfinite(g21) & np.isfinite(g252) & (g21 > 0) & (g252 > 0)
    return ok


def scores(g0, g21, g252):
    with np.errstate(divide='ignore', invalid='ignore'):
        return {'CT12_HALF': g21 / g252 - 1, 'CT1_HALF': g0 / g21 - 1}


def pick(score, ok, order, k=K):
    """分數最低 k 檔；同分依代號由小到大（order＝依代號排序的欄序）。回傳欄序陣列。"""
    cand = order[ok[order]]
    return cand[np.argsort(score[cand], kind='stable')][:k]


# ------------------------------------------------------------------ 單次建籃
def fill_basket(C_e, LIM_e, AMT_e, HAS_e, cand, tgt_total, k=K, strict=False):
    """回傳 dict：ratio、n_bought（買到 ≥1 張的檔數，分子分母都只算這 k 檔名單）、三種損失（金額）、可成交檔數。
    損失拆解：漲停或無成交（整檔目標）；成交值上限（因上限少買的張數金額；嚴格口徑成交值 < 1,000 萬也記在此）；張數不足（其餘的取整損失）。
    三種損失＋實買＝目標金額（容差 1e-6）。"""
    per = tgt_total / k if tgt_total > 0 else 0.0
    cap_frac = STRICT_CAP_FRAC if strict else CAP_FRAC
    bought = loss_lim = loss_cap = loss_lot = 0.0
    n_b = n_trad = 0
    bought_idx = []                                            # 只在記憶體內供 (iv) 計數，summarize 不輸出
    for j in cand:
        c = float(C_e[j])
        if not (bool(HAS_e[j]) and np.isfinite(c) and c > 0 and c < float(LIM_e[j]) - 1e-9):
            loss_lim += per
            continue
        n_trad += 1
        unit = c * LOT
        lots_t = int(np.floor(per / unit + 1e-12))
        amt = float(AMT_e[j]) if np.isfinite(AMT_e[j]) else 0.0
        if strict and amt < STRICT_AMT_MIN:
            lots_c = 0
        else:
            lots_c = int(np.floor(cap_frac * amt / unit + 1e-12))
        lots = max(min(lots_t, lots_c), 0)
        bought += lots * unit
        loss_cap += max(lots_t - lots, 0) * unit
        loss_lot += per - lots_t * unit
        n_b += int(lots >= 1)
        if lots >= 1:
            bought_idx.append(int(j))
    nslot = len(cand)
    if nslot < k:                                              # 名單不足 k 檔（合格 ≥20 時不會發生）：缺額記張數不足以外的獨立項
        loss_lot += per * (k - nslot)
    ratio = bought / tgt_total if tgt_total > 0 else 0.0
    # 報告用（待裁，見 FCAP_QUESTIONS.md Q2）：排除漲停或無成交的檔後的比例
    ratio_ex = bought / (per * n_trad) if n_trad > 0 and per > 0 else float('nan')
    return dict(ratio=ratio, ratio_ex_untradable=ratio_ex, n_bought=n_b, n_tradable=n_trad, bought_idx=bought_idx,
                loss_lots=loss_lot, loss_limit_or_notrade=loss_lim, loss_cap=loss_cap, bought=bought, target=tgt_total)


# ------------------------------------------------------------------ 彙總
def summarize(builds, seg_of=None):
    """builds：依時間順序的 fill_basket 結果（已排除合格 <20 的次數）。只輸出比例與次數。"""
    r = np.array([b['ratio'] for b in builds], float)
    out = dict(n_builds=int(len(r)))
    if len(r) == 0:
        out.update(median=None, min=None, share_ge_60=None)
        return out
    tgt = sum(b['target'] for b in builds)
    rex = np.array([b['ratio_ex_untradable'] for b in builds], float)
    out.update(median=float(np.median(r)), min=float(r.min()), share_ge_60=float((r >= GATE).mean()), n_ge_60=int((r >= GATE).sum()),
               ratios_in_order=[float(x) for x in r],
               losses_in_order=[dict(lots=float(b['loss_lots'] / b['target']) if b['target'] > 0 else None,
                                     limit_or_notrade=float(b['loss_limit_or_notrade'] / b['target']) if b['target'] > 0 else None,
                                     cap=float(b['loss_cap'] / b['target']) if b['target'] > 0 else None) for b in builds],
               n_bought_dist={str(i): int(sum(1 for b in builds if b['n_bought'] == i)) for i in range(K + 1)},
               loss_share=dict(lots=float(sum(b['loss_lots'] for b in builds) / tgt) if tgt > 0 else None,
                               limit_or_notrade=float(sum(b['loss_limit_or_notrade'] for b in builds) / tgt) if tgt > 0 else None,
                               cap=float(sum(b['loss_cap'] for b in builds) / tgt) if tgt > 0 else None),
               median_ex_untradable=float(np.nanmedian(rex)) if np.isfinite(rex).any() else None)
    if seg_of is not None:
        segs = {}
        for b in builds:
            segs.setdefault(b['seg'], []).append(b['ratio'])
        out['by_off_segment'] = {str(s): dict(n_builds=len(v), median=float(np.median(v))) for s, v in sorted(segs.items())}
    return out


def cstar(med, grid=GRID, shifts=SHIFTS, cells=CELLS, span=SPAN, step=STEP, gate=GATE):
    """med[(c, s, cell)]＝中位數（None＝無建籃，視為不過）。回傳最小可行 c（元）或 None。"""
    ok = lambda c: all(med.get((c, s, x)) is not None and med[(c, s, x)] >= gate for s in shifts for x in cells)
    gs = set(grid)
    for c in sorted(grid):
        need = [c + i * step for i in range(span + 1)]
        if all(n in gs for n in need) and all(ok(n) for n in need):
            return int(c)
    return None


# ------------------------------------------------------------------ 門禁與輔助
_FORBID = tuple('n04_regime_base' + '/' + s for s in ('results', 'main_navs', 'bvol_judge'))


def k8_scan(texts):
    """K8：程式文字不得含 N04 結果檔路徑字串。texts＝{名稱: 文字}。回傳命中的名稱清單（空＝通過）。"""
    return sorted(n for n, t in texts.items() if any(f in t for f in _FORBID))


_ARROW = re.compile(r'N_upper：\s*([\d,]+)\s*→\s*([\d,]+)')


LEDGER_CHAIN_FROM = 276


def ledger_tail(rows, chain_from=LEDGER_CHAIN_FROM):
    """rows＝trial_registry.csv 的 DictReader 列。回傳 (帳尾序, 累計 N, N_upper)。
    N_upper 用嚴格讀法（D-346、MON Q12）：自序 chain_from 起逐列取第一個「N_upper：a→b」，每列都必須有，且 a＝前一列的 b；
    任一列讀不到或不相接即 ValueError（呼叫者拒跑）。N_upper＝帳尾列的 b。"""
    last = rows[-1]
    prev = None
    for r in rows:
        if int(r['序']) < chain_from:
            continue
        m = _ARROW.search(r.get('對帳備註', '') or '')
        if not m:
            raise ValueError(f'帳本序 {r["序"]} 讀不到 N_upper 箭頭')
        a, b = int(m.group(1).replace(',', '')), int(m.group(2).replace(',', ''))
        if prev is not None and a != prev:
            raise ValueError(f'帳本序 {r["序"]} N_upper 不相接（{a}≠{prev}）')
        prev = b
    if prev is None:
        raise ValueError('帳本沒有可讀的 N_upper')
    return int(last['序']), int(str(last['累計N']).replace(',', '')), prev


_CODE4 = re.compile(r'(?<![0-9])[1-9][0-9]{3}(?![0-9])')


_STRIP = (re.compile(r'\d{4}-\d{2}-\d{2}'), re.compile(r'[0-9a-f]{12,64}'))


def leaks_codes(text, codes):
    """文字中是否出現任何股票代號（以實際面板代號集合比對）。"""
    cs = set(str(c) for c in codes)
    for rx in _STRIP:
        text = rx.sub(' ', text)
    return sorted(set(m for m in _CODE4.findall(text) if m in cs))


def leaks_in_obj(obj, codes):
    """MON 建議 1：只掃欄名與文字值（含 meta），數字不掃（數字欄只有比例、次數、金額格，由程式結構控管）。
    含 '/' 的字串（程式內寫死的檔案路徑）與 ISO 日期、十六進位雜湊先剔除再比對。回傳命中的代號清單。"""
    out = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                out.update(leaks_codes(str(k), codes)); walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, str) and '/' not in x:
            out.update(leaks_codes(x, codes))
    walk(obj)
    return sorted(out)
