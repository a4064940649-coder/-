#!/usr/bin/env python3
"""寫 PREREG.json 與 PREREG.sha256（在算任何報酬之前；已存在就拒絕覆寫）。python3 -I -B prereg_write.py"""
import json, hashlib, datetime
from pathlib import Path

H = Path(__file__).resolve().parent
f = H / 'PREREG.json'
assert not f.exists(), 'PREREG.json 已存在，拒絕覆寫'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
PRE = dict(
    id='S113', written_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
    title='投信「首次連續買超」個股短線（持有 5／10 個交易日），與現行 SURGE 分開；現行策略不改',
    seen_before_prereg='只看過 data_check.json（資料覆蓋、訊號檔數、比率分布），沒有算過任何報酬。另知 w1_trust_first_buy_small 在 2022～2026 的相近規則結果為負（驗證期非盲，見 data_check）。',
    mechanism=('投信建倉通常分多日完成，「近 60 日完全沒買、突然連 3 日買超且金額占成交值一定比例」代表新納入研究名單／新建倉，'
               '後續幾日的持續買盤可能推動短線漂移。對手：跟單散戶與當沖客。反方說法：投信首買名單是公開資訊、跟單者多，隔天開盤就被追價，'
               '加上 0.3% 證交稅與滑價，短線剩不下來（w1 在 2022～2026 的結果即為負）。'),
    universe='上市四碼普通股（[1-9]xxx，排除 91xx），訊號日 t：60 日均成交值 ≥ NT$1,000 萬、t 日有成交且收盤 ≥ 10 元、不在全額交割名單、t-62～t 都在上市日 K 內。',
    signal=('t 日收盤後（T86 當天收盤後公布）：投信買超股數 t-2、t-1、t 三日都 > 0；t-62～t-3 共 60 個交易日投信買超日數 = 0（沒有列記 0）；'
            'ratio = Σ(t-2..t) 投信買超股數×當日收盤 ÷ Σ(t-2..t) 成交金額 ≥ X。'),
    entry='t+1 開盤買（還原開盤）；t+1 沒有開盤價或開盤 ≥ 漲停價−半檔（開盤漲停）→ 放棄，不遞補。',
    exit='進場後第 H 個交易日的開盤賣；當日開盤 ≤ 跌停價＋半檔（開盤跌停）或沒有成交 → 延到下一個可賣的開盤；資料結束／下市 → 最後成交收盤平倉。',
    costs=dict(strict='手續費 0.1425%×0.28 買賣各一次、證交稅 0.3%（賣）、每邊滑價 0.3%＋半個跳動點（÷ 成交價）', x2='以上全部 ×2（敏感度，不判定）'),
    grid=dict(X=[0.01, 0.03, 0.05], H=[5, 10], cells=['X1|H5', 'X1|H10', 'X3|H5', 'X3|H10', 'X5|H5', 'X5|H10']),
    periods=dict(train='進場日 2016-01-01～2021-12-31', valid='進場日 2022-01-01～2026-10-31（只跑一次）', lookback_only='2015'),
    stats=dict(event='每筆淨報酬（嚴成本），t_month＝同一進場月份先平均、再對月平均做 t', mean_ex_top5='拿掉淨報酬最高 5 筆後的平均',
               portfolio='10 槽、每筆投入前一日 NAV÷10、同日候選依 ratio 由高到低、滿槽放棄、空位現金 0 報酬、含息收盤逐日計值；期間＝第一個進場期交易日到最後一筆出場日；對照 0050 官方含息同期間買進持有'),
    selection='訓練期 6 格中，訓練期交易數 ≥ 60 的格子取 t_month（嚴成本淨報酬）最大者凍結；同分取平均較大者。',
    T0='凍結格訓練期每筆淨平均 > 0（不過則判不可用，但仍照規定把驗證跑一次留紀錄）。',
    verdict=dict(V1='驗證期每筆淨平均 > 0 且 t_month ≥ 2', V2='驗證期 10 槽組合年化 > 同期 0050 含息年化', V3='驗證期拿掉最賺 5 筆後每筆淨平均 > 0',
                 usable='T0、V1、V2、V3 全過 → 可用（仍需前瞻追蹤）；任一不過 → 不可用',
                 report_only='成本加倍的 V1～V3、成本占毛報酬比例、勝率、中位數、Sharpe、最大回撤、逐年、買不到筆數、對同期 0050 參考報酬'),
    code=dict(s113lib_sha256=sha(H / 's113lib.py'), data_check_sha256=sha(H / 'data_check.json')),
    snooping_N='+6 格（本題）',
)
b = json.dumps(PRE, ensure_ascii=False, indent=1).encode()
f.write_bytes(b)
(H / 'PREREG.sha256').write_text(hashlib.sha256(b).hexdigest() + '  PREREG.json\n')
print(hashlib.sha256(b).hexdigest())
