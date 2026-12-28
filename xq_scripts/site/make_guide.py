# -*- coding: utf-8 -*-
# 產生網站「換股操作指南」兩個資料集（2026-12-11 加；產品擁有者要求：什麼時候換股、換什麼股、當天要做什麼，每天更新）。
# 用法：python3 -I -B xq_scripts/site/make_guide.py <網站資料夾 data> <state/owner 資料夾>
# 讀：data/status.json、data/preview.json、state/owner/account.json、holdings.csv、orders/owner_orders_<月>.json（訊號日晚上 owner_orders.py 產生；有就用正式下單表）
# 寫：data/guide.json（今天的步驟）、data/guide_orders.json（要下的單：正式或試算）
# 2026-12-28 加（D-501）：讀 NO_LIST_LOG.csv（每月名單紀錄；可用 --nolist=<檔> 指定）。策略帳戶是模擬的，有成交不代表有交表，所以不看成交紀錄。
#     這個月沒交出下單表、延後、或還沒有紀錄：寫明原因，不列任何單（下單表檔還在也不列）。有交表的月份，輸出和舊版逐字相同（test_make_guide_r2.py）。紀錄檔不在或看不懂就停，不寫檔。
# 只產生說明與下單表，不下單、不改任何帳戶檔。
import csv, json, math, os, sys
from datetime import date

E50 = "0050"
LOG_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "research", "tw_stock_selection", "agents", "strategy_monthly_check", "no_list", "NO_LIST_LOG.csv")
WHY = {"資料不足": "營收資料沒到齊", "有分數公司少於50家": "算得出分數的公司太少", "申報期限未確認": "營收申報期限還沒確認", "獨立重算不符": "兩邊算出來的名單不一樣",
       "名單核對不符": "下單表和名單對不起來", "KY示警": "有 KY 股票要先查清楚", "除權息核對不過": "除權息資料對不起來", "程式出錯": "程式出錯", "流程沒啟動": "出名單的流程沒有啟動", "其他": "其他（請看總監的說明）"}


def read_log(p):                        # 每月名單紀錄：月份 -> 最後一列。檔不在、欄位不對、有看不懂的列都停（寧可保留舊版網站，也不要寫錯）
    if not os.path.exists(p): raise SystemExit("找不到每月名單紀錄 NO_LIST_LOG.csv，看不出哪個月沒交表，停")
    with open(p, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        if not {"月份", "原定出名單日", "下單表交出", "原因"} <= set(rd.fieldnames or []): raise SystemExit("每月名單紀錄的欄位不對，停")
        out = {r["月份"]: r for r in rd}
    if any(r["下單表交出"] not in ("是", "否", "延後") or len(r["原定出名單日"] or "") != 10 for r in out.values()): raise SystemExit("每月名單紀錄有看不懂的列，停")
    return out


def tick_of(p, etf):                       # 與 monthly_rebalance.tick_of 相同
    if etf: return 0.01 if p < 50 else 0.05
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def limit_prices(ref, etf=False):          # 與 monthly_rebalance.limit_prices 相同
    t = tick_of(ref * 1.10, etf); lu = round(math.floor(ref * 1.10 / t + 1e-9) * t, 2)
    t = tick_of(ref * 0.90, etf); ld = round(math.ceil(ref * 0.90 / t - 1e-9) * t, 2)
    return lu, ld, round(lu - tick_of(lu - 1e-9, etf), 2), round(ld + tick_of(ld, etf), 2)


def md(s):
    return f"{int(s[5:7])}/{int(s[8:10])}" if s and len(s) >= 10 else (s or "—")


def wd(s):
    try: return "一二三四五六日"[date.fromisoformat(s).weekday()]
    except Exception: return ""


def late_of(st, rec, m, today):         # 記了「延後」的月份：回（新的出名單日, 下單日）或 None，以及「新日期過了還沒補記」。status 已走到別的月份也算過了
    new = [(st.get(a, ""), st.get(b, ""), a) for a, b in (("下次訊號日", "下次執行日"), ("本月訊號日", "本月執行日")) if st.get(a, "")[:7] == m and st.get(a, "") > rec["原定出名單日"]]
    if new: return new[0][:2], today > new[0][0] or (today == new[0][0] and new[0][2] == "本月訊號日")
    return None, m not in (st.get("下次訊號日", "")[:7], st.get("本月訊號日", "")[:7])


def load(p, default=None):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return default


def main(data_dir, owner_dir, log_path=LOG_DEFAULT):
    log = read_log(log_path); no = {m: r for m, r in log.items() if r["下單表交出"] == "否"}
    st = (load(os.path.join(data_dir, "status.json"), {}) or {}).get("rows", [{}])[0]
    pv = load(os.path.join(data_dir, "preview.json"), {}) or {}
    acct = load(os.path.join(owner_dir, "account.json"), {}) or {}
    hold = {}
    try:
        for r in csv.DictReader(open(os.path.join(owner_dir, "holdings.csv"), encoding="utf-8-sig")):
            if r.get("代號") and float(r.get("股數") or 0) > 0: hold[r["代號"]] = float(r["股數"])
    except Exception: pass
    today = st.get("今天", ""); sig = st.get("下次訊號日", ""); exe = st.get("下次執行日", "")
    # 名單已產生後 status 的「下次」會跳到下個月；本月執行日還沒過（含當天）就以本月為準
    if st.get("本月執行日") and today <= st["本月執行日"]: sig, exe = st.get("本月訊號日", sig), st["本月執行日"]
    month = sig[:7] if sig else ""
    od = load(os.path.join(owner_dir, "orders", f"owner_orders_{month}.json")) if month else None
    if od and od.get("演練"): od = None
    # 沒交表、延後、還沒有紀錄的月份：與 make_monthly.py 同一套判斷
    this, nxt = st.get("本月訊號日", ""), st.get("下次訊號日", "")
    miss = this[:7] if this and this[:7] not in log and today >= this else nxt[:7] if nxt and nxt[:7] not in log and today > nxt else None
    top = max(log, default=""); rec = log.get(top); n_sig, n_exe = (nxt, st.get("下次執行日", "")) if rec and nxt > rec["原定出名單日"] else ("", "")
    if rec and rec["下單表交出"] == "延後":
        new, past = late_of(st, rec, top, today); n_sig, n_exe = new or ("", "")
        if past and not miss: miss = top
    hold_off = bool(rec) and rec["下單表交出"] in ("否", "延後") and today >= rec["原定出名單日"] and (not n_sig or today < n_sig)
    if miss or hold_off or month in no: od = None          # 沒交出去的表不用
    official = bool(od) and today <= (od.get("預計執行日") or exe)
    cash = float(acct.get("現金") or 0)
    # 本月已換股、新一期營收還沒出：試算和本月正式名單用同一期營收，只差股價，容易被誤認為新名單 → 改列本月已執行的正式下單表（參考）
    done = None
    if not official and st.get("本月執行日") and today > st["本月執行日"]:
        od_cur = load(os.path.join(owner_dir, "orders", f"owner_orders_{st.get('本月訊號日', '')[:7]}.json"))
        pmeta0 = {m["label"]: m["value"] for m in (pv.get("meta") or []) if isinstance(m, dict)}
        if od_cur and not od_cur.get("演練") and od_cur.get("營收月份") and od_cur.get("營收月份") == pmeta0.get("營收月份") and this[:7] not in no: done = od_cur

    # ---------- 下單表 ----------
    orders = []
    if done:
        src = f"本月正式下單表（{md(st['本月執行日'])} 已執行，只供對照；下次名單 {md(sig)} 收盤後才出，在那之前沒有新的試算）"
        for r in done.get("下單表", []):
            orders.append({k: r.get(k) for k in ("動作", "代號", "名稱", "股數", "整張數", "零股數", "參考價", "漲停價", "跌停價", "掛單價", "約金額")} | {"來源": f"{md(st['本月執行日'])} 已執行", "備註": r.get("備註")})
    elif official:
        src = f"正式下單表（{md(od.get('訊號日'))} 收盤後產生，用你的帳戶現金與持股計算）"
        for r in od.get("下單表", []):
            orders.append({k: r.get(k) for k in ("動作", "代號", "名稱", "股數", "整張數", "零股數", "參考價", "漲停價", "跌停價", "掛單價", "約金額")} | {"來源": "正式", "備註": r.get("備註")})
    else:
        base = pv.get("rows", []); pmeta = {m["label"]: m["value"] for m in pv.get("meta", []) if isinstance(m, dict)}
        src = f"試算（用 {md(pmeta.get('試算基準日'))} 收盤與 {pmeta.get('營收月份', '舊一期')} 營收；不是正式名單，不要照這張下單）"
        if not hold:                       # 你的帳戶空手：照規則從現金算（新開始＝總資產 × 0.97 × 7% 一檔，其餘 0050）
            total = cash * 0.97; unit = cash * 0.97 * 0.07; used = 0.0
            for r in base:
                if r.get("動作") != "試算買進" or not r.get("收盤"): continue
                px = float(r["收盤"]); sh = int(round(unit / px)); lu, ld, bp, sp = limit_prices(px)
                used += sh * px
                orders.append(dict(動作="買進", 代號=r["代號"], 名稱=r["名稱"], 股數=sh, 整張數=sh // 1000, 零股數=sh % 1000, 參考價=px, 漲停價=lu, 跌停價=ld, 掛單價=bp, 約金額=round(sh * px), 來源="試算", 備註=r.get("原因")))
            e = next((r for r in base if r.get("代號") == E50 and r.get("收盤")), None)
            if e:
                px = float(e["收盤"]); sh = int((total - used) // px); lu, ld, bp, sp = limit_prices(px, True)
                orders.append(dict(動作="買進", 代號=E50, 名稱="元大台灣50", 股數=sh, 整張數=sh // 1000, 零股數=sh % 1000, 參考價=px, 漲停價=lu, 跌停價=ld, 掛單價=bp, 約金額=round(sh * px), 來源="試算", 備註="底倉 30%＋沒選滿的空位"))
        else:                              # 你已有持股：只列試算的動作，股數等訊號日晚上正式下單表
            for r in base:
                a = str(r.get("動作", "")).replace("試算", "")
                orders.append(dict(動作=a, 代號=r.get("代號"), 名稱=r.get("名稱"), 股數=None, 整張數=None, 零股數=None, 參考價=r.get("收盤"), 漲停價=None, 跌停價=None, 掛單價=None, 約金額=None, 來源="試算", 備註=(r.get("原因") or "") + ("（你持有）" if r.get("代號") in hold else "")))

    # ---------- 今天的步驟 ----------
    steps = []
    def add(when, what, how): steps.append(dict(順序=len(steps) + 1, 時間=when, 要做什麼=what, 怎麼做=how))
    if official:
        if today == exe:
            stage, headline = "今天開盤換股", f"今天（{md(exe)}）開盤照下面的下單表換股，收盤後把成交結果告訴我"
        else:
            stage, headline = "名單已出", f"正式名單已出：{md(exe)}（週{wd(exe)}）開盤照下面的下單表換股"
        add(f"{md(exe)} 前一天晚上" if today < exe else f"{md(exe)} 開盤前", "確認錢夠", "銀行交割戶要有足夠的錢：下單表「約金額」合計＋手續費；交割日是成交後第 2 個營業日上午扣款。有處置股的，下單日前一晚就要先備足那一檔買進的全額現金。")
        add(f"{md(exe)} 08:15～08:20", "確認上市股票的處置狀態", "上市股票的處置狀態待 08:15 確認，08:20 再看一次早上的「新增處置股」短表。短表寫「已更新，沒有新增」→照昨晚的表做。寫「新增：○○」→那一檔照處置股做：買單要在 08:59 前備足現金、辦好券商預收，辦不好就不送，已送的刪掉；賣單照常送。寫「還沒更新」或 08:20 沒收到→先照昨晚的表與昨晚的提醒準備；最晚 08:55 再通知一次，到 08:55 還是沒有，單子照常在 08:59 前送出。早上的短表只會增加，不會取消昨晚已標的處置股。短表比的是策略名單：你要賣、但短表沒列到的，自己到券商軟體看有沒有處置標示。")
        add(f"{md(exe)} 08:30～08:59", "送整張的單", "整股、限價、ROD。先送賣單、再送買單。價格照下單表「掛單價」（買＝漲停價往下一檔、賣＝跌停價往上一檔）。只送「整張數」的部分。")
        add(f"{md(exe)} 09:00", "看開盤", "開盤就漲停的買單、開盤就跌停的賣單不會成交：立刻刪單，不追價、不改買別檔，錢留著下個月再分配。還沒開盤的先等約 2 分鐘。處置股→等到 09:05（公告有寫撮合時間的，以公告為準）再判斷。買單沒鎖漲停只是還沒成交的留到 09:10，仍沒成交才刪；09:10 以後不可以留整張買單（公告寫明撮合晚於 09:10 的處置股除外）。處置股以外的賣單沒成交就刪，隔天再掛。")
        add(f"{md(exe)} 09:00 起", "送零股的單", "盤中零股、限價、ROD，價格和整張同一個掛單價，只送「零股數」的部分。該檔開盤漲停（買）或跌停（賣）就不要送。收盤前沒成交的刪掉。零股 09:00 開盤，送出後幾秒內會成交或排隊。")
        add(f"{md(exe)} 09:30 左右", "有賣單沒成交時，算現金夠不夠", "缺口大於 0 就當天賣 0050 補（算法見下單表）。只是買貴而不夠的，交割日前補錢。")
        add(f"{md(exe)} 收盤後", "把成交結果告訴我", "每一筆委託（整張、零股分開，沒成交的也要）：代號、買或賣、股數、成交價、手續費、交易稅。我幫你記帳、算損益。")
        add("之後到下個月訊號日", "不用動作", "平常跌破季線也不賣；只在每月訊號日收盤後重新檢查。")
    elif today and today == sig:
        stage, headline = "今天是訊號日", f"今天（{md(today)}）收盤後出正式名單，{md(exe)}（週{wd(exe)}）開盤換股"
        add("今天白天", "不用動作", "盤中不要先買。下面的表是試算，正式名單會改用新一期營收重新排名。")
        add("今天 22:00 後", "看正式名單", "本頁「換股操作指南」會換成正式下單表：要賣哪幾檔、要買哪幾檔、各幾股、掛什麼價。我也會傳給你。")
        add(f"{md(exe)} 開盤", "照正式下單表下單", "08:20 先看一次早上的處置股短表（上市股票的處置狀態待 08:15 確認；到 08:55 還沒有通知，單子照常在 08:59 前送出）；08:30～08:59 送整張（先賣後買），09:00 起送零股，價格照表上的「掛單價」。")
    elif today and today == exe:
        stage, headline = "今天開盤換股", "今天開盤換股，但正式下單表還沒產生"
        add("08:30 前", "先問我", "正式下單表應該在昨晚產生；本頁還沒有，請先問我，不要照試算下單。")
    else:
        stage = "等待"
        try: left = (date.fromisoformat(sig) - date.fromisoformat(today)).days
        except Exception: left = None
        headline = f"今天不用買賣。下次換股：{md(sig)}（週{wd(sig)}）收盤後出名單、{md(exe)}（週{wd(exe)}）開盤換股" + (f"，還有 {left} 天" if left is not None else "")
        add("今天", "不用動作", "策略每月只換股一次，平常跌破季線也不賣。")
        add(f"{md(sig)} 22:00 後", "看正式名單", "那天收盤後用新一期營收篩選，本頁會換成正式下單表。")
        add(f"{md(exe)} 開盤", "照正式下單表下單", "08:30～08:59 送整張（先賣後買），09:00 起送零股，價格照表上的「掛單價」。")

    # ---------- 沒交表、延後、還沒有紀錄：蓋掉上面的步驟與下單表 ----------
    if miss or hold_off:
        steps, orders = [], []; seen = f"{md(n_sig)}（週{wd(n_sig)}）" if n_sig else ""
        if miss:
            stage = "還沒有紀錄"; headline = f"{int(miss[5:])} 月有沒有交出下單表，還沒有紀錄。沒有收到下單表，就不要照網頁下單。"; src = "沒有下單表（還沒有紀錄，不列任何單）"
            add("現在", "先問我", "有沒有交出下單表還沒有紀錄，這裡不列任何單。沒有收到下單表，就不要照網頁下單。")
        elif rec["下單表交出"] == "否":
            why = WHY.get(rec["原因"], rec["原因"]); stage = "本月沒有交出下單表"; src = "沒有下單表（這個月沒有交出，不列任何單）"
            headline = f"{int(top[5:])} 月沒有交出下單表，原因：{why}。" + (f"下次出名單日：{seen}。" if n_sig else "下次出名單日看「每個月換什麼股票」。")
            add("現在", "不要照舊表或試算下單", f"本月沒有交出下單表，原因：{why}。這裡不列任何單。照流程，舊股票照抱、0050 不動；有疑問先問我。")
        else:
            stage = "延後"; src = "沒有下單表（名單延後，不列任何單）"
            headline = f"原定 {md(rec['原定出名單日'])} 出名單，營收申報期限延長，" + (f"改成 {seen}。" if n_sig else "新日期還沒確定。") + "在那之前不用買、不用賣。"
            add("現在", "不用動作", "名單延後，這裡先不列任何單。")
        if n_sig and not miss: add(f"{md(n_sig)} 22:00 後", "看正式名單", "那天收盤後用新一期營收篩選，下單表交出後本頁會換成正式下單表。")
        sig, exe = (n_sig or "還沒確定", n_exe or "還沒確定") if not miss else (sig, exe)

    meta = [dict(label="產生程式", value="xq_scripts/site/make_guide.py"), dict(label="今天", value=today), dict(label="階段", value=stage),
            dict(label="重點", value=headline), dict(label="下次訊號日", value=sig), dict(label="下次執行日", value=exe), dict(label="下單表來源", value=src),
            dict(label="你的帳戶", value=f"現金 {cash:,.0f} 元；持股 {len(hold)} 檔（截至 {acct.get('截至', '—')}，依你回報的成交紀錄）")]
    json.dump(dict(rows=steps, meta=meta), open(os.path.join(data_dir, "guide.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(dict(rows=orders, meta=meta), open(os.path.join(data_dir, "guide_orders.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(headline); print(src); print(f"{len(steps)} 步、{len(orders)} 筆單")


if __name__ == "__main__":
    A = [a for a in sys.argv[1:] if not a.startswith("--nolist=")]; LP = [a[9:] for a in sys.argv[1:] if a.startswith("--nolist=")]
    if len(A) != 2: raise SystemExit(__doc__ or "用法：make_guide.py <data> <state/owner> [--nolist=<每月名單紀錄>]")
    main(A[0], A[1], LP[0] if LP else LOG_DEFAULT)
