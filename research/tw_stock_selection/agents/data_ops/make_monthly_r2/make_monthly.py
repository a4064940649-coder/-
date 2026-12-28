# -*- coding: utf-8 -*-
# 產生網站「每個月換什麼股票」資料集 data/monthly.json（2026-12-26 加；產品擁有者要求：每一個月要換什麼股票，在網站上說清楚）。
# 用法：python3 -I -B xq_scripts/site/make_monthly.py <網站資料夾 data> <state/owner 資料夾> <上傳用完整檔（放暫存區，不進版控）> <交易日曆檔> [更多交易日曆檔]
# 倉庫是公開的：data/monthly.json（進版控）不含「你的帳戶」一欄；含那一欄的完整檔只寫到第三個參數，供上傳網站用。
# 讀：data/status.json、trades.json、actions.json、舊的 monthly.json（保留以前月份的賣出買進原因）、
#     state/owner/orders/owner_orders_<月>.json（只取動作與名稱，不取股數、價格、金額）、交易日曆檔（一行一個交易日 YYYY-MM-DD）
# 2026-12-28 加（D-500 ③）：沒有交出下單表的月份，讀 NO_LIST_LOG.csv（每月名單紀錄；可用 --nolist=<檔> 指定），寫「本月沒有交出下單表」與原因，
#     不寫「名單已出」「已換」，也不把過去的日期寫成下一次換股。有交表的月份，輸出和舊版逐字相同（test_make_monthly_r2.py）。紀錄檔不在或看不懂就停，不寫檔。
# 只整理已經有的紀錄與日期，不選股、不下單、不改帳戶檔。每天在 make_guide.py 之後跑。
import csv, json, os, sys

FIRST = {"2026-11": ("2026-11-11", "2026-11-12")}          # 上線第一個月：照規則的出名單日與下單日
FIRST_BUYS = {"2026-11": "台玻（1802）：當月新選到的、閎暉（3311）：照規則該續抱的、和碩（4938）：照規則該續抱的、敦陽科（2480）：照規則該續抱的"}   # 上線第一天把策略當時該持有的一次買齊；當月名單只新選 1 檔
PAST_DATES = {"2026-12": ("2026-12-11", "2026-12-14")}
# 主管機關可能延長營收申報期限、日期會跟著改的月份（官方原文還沒取得，取得後改這裡）
PENDING = {"2027-02": "1 月營收的申報期限可能因春節延長；若延長，改成 2/16 出名單、2/17 下單。確定後這裡會更新"}

LOG_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "research", "tw_stock_selection", "agents", "strategy_monthly_check", "no_list", "NO_LIST_LOG.csv")
NOSHEET = "本月沒有交出下單表"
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


def late_of(st, rec, m, today):         # 記了「延後」的月份：回（新的出名單日, 下單日）或 None，以及「新日期過了還沒補記」。status 已走到別的月份也算過了
    new = [(st.get(a, ""), st.get(b, ""), a) for a, b in (("下次訊號日", "下次執行日"), ("本月訊號日", "本月執行日")) if st.get(a, "")[:7] == m and st.get(a, "") > rec["原定出名單日"]]
    if new: return new[0][:2], today > new[0][0] or (today == new[0][0] and new[0][2] == "本月訊號日")
    return None, m not in (st.get("下次訊號日", "")[:7], st.get("本月訊號日", "")[:7])


def load(p, default=None):
    try: return json.load(open(p, encoding="utf-8"))
    except FileNotFoundError: return default


def md(s): return f"{int(s[5:7])}/{int(s[8:10])}"


def dates_of(cal, month):
    ds = [d for d in cal if d >= month + "-10"]
    i = next((k for k, d in enumerate(ds) if d[:7] == month), None)
    return (ds[i + 1], ds[i + 2]) if i is not None and len(ds) > i + 2 else (None, None)


def short(reason):
    r = str(reason or "")
    if "季線" in r: return "跌破季線"
    if "掉出" in r:
        n = r.split("第 ")[-1].split(" 名")[0] if "第 " in r else ""
        return "排名掉出前 20 名" + (f"，當時第 {n} 名" if n.isdigit() else "")
    return r


NONE = "策略帳戶這個月不用買賣個股"


def mine_of(owner_dir, month):          # 你的帳戶：只取正式下單表的動作與名稱；沒有下單表回 None
    od = load(os.path.join(owner_dir, "orders", f"owner_orders_{month}.json"))
    if not od or od.get("演練"): return None
    g = {}
    for r in od.get("下單表", []): g.setdefault(r["動作"], []).append(str(r["名稱"]))
    return "；".join(f"{a}{'、'.join(v)}" for a, v in g.items()) or "沒有買賣"


def main(data_dir, owner_dir, full_path, cals, log_path=LOG_DEFAULT):
    log = read_log(log_path); no = {m: r for m, r in log.items() if r["下單表交出"] == "否"}; late = {m: r for m, r in log.items() if r["下單表交出"] == "延後"}
    reason = lambda m: WHY.get(no[m]["原因"], no[m]["原因"])
    st = load(os.path.join(data_dir, "status.json"))["rows"][0]
    trades = load(os.path.join(data_dir, "trades.json"))["rows"]
    actions = load(os.path.join(data_dir, "actions.json"))["rows"]
    old = {r["月份"]: r for r in (load(os.path.join(data_dir, "monthly.json"), {}) or {}).get("rows", [])}
    cal = sorted({l.strip() for p in cals for l in open(p, encoding="utf-8") if l[:2] == "20" and len(l.strip()) == 10})
    today = st["今天"]; cur = st["本月執行日"][:7]
    why = {(r["動作"], r["代號"]): short(r.get("原因")) for r in actions}
    rows, held = [], {}
    for m in sorted({t["月份"] for t in trades}):
        ts = [t for t in trades if t["月份"] == m]
        stock = [t for t in ts if t["類別"] == "個股"]
        sig, exe = FIRST.get(m) or PAST_DATES.get(m) or ((st["本月訊號日"], st["本月執行日"]) if m == cur else None) or ((old[m]["出名單日"], old[m]["下單日"]) if m in old else dates_of(cal, m))
        done = next(t["成交日"] for t in ts if t["類別"] in ("個股", "0050"))
        if exe != done: raise SystemExit(f"{m} 下單日 {exe} 與成交紀錄 {done} 不同，停")
        sells = [t for t in stock if t["動作"] == "賣出"]; buys = [t for t in stock if t["動作"] in ("買進", "起始")]
        kept = [n for c, n in held.items() if c not in {t["代號"] for t in sells}]
        for t in sells: held.pop(t["代號"], None)
        for t in buys: held[t["代號"]] = t["名稱"]
        def names(xs, act):
            if m != cur and m in old: return old[m]["賣出" if act == "賣出" else "買進"]
            return "、".join(f"{x['名稱']}（{x['代號']}）" + (f"：{why[(act, x['代號'])]}" if act == "賣出" and why.get((act, x["代號"])) else "") for x in xs) or "沒有"
        mine = mine_of(owner_dir, m) or ("還沒開始" if m in FIRST else "沒有紀錄")
        note = "策略上線第一天，把當時該持有的四檔一次買齊" if m in FIRST else ""
        if log and m >= min(log) and log.get(m, {}).get("下單表交出") not in ("是", "否"): mine = "還沒有紀錄"      # 策略帳戶是模擬的，有成交不代表有交表
        if m in no: mine, note = "沒有下單表", f"這個月沒有交出下單表。原因：{reason(m)}。這一列是策略帳戶自己的買賣"
        rows.append({"月份": m, "狀態": NOSHEET if m in no else "已換", "出名單日": sig, "下單日": exe, "賣出": names(sells, "賣出"), "買進": FIRST_BUYS.get(m) or names(buys, "買進"),
                     "續抱": "、".join(kept) or "沒有", "換完的持股": "、".join(held.values()) + "，其餘放 0050", "你的帳戶": mine, "說明": note})
    # 出名單日晚上（名單已出、還沒成交）：用本月換股清單 actions 先填，成交後改由成交紀錄填
    # 以前整個月沒有買賣的月份：沒有成交紀錄，沿用舊檔那一列，才不會從表上消失
    have = {r["月份"] for r in rows}
    rows += [{**r, "你的帳戶": mine_of(owner_dir, m) or "沒有紀錄"} for m, r in old.items() if m not in have and m != cur and m not in no and r["狀態"] == "已換"]
    rows.sort(key=lambda r: r["月份"])
    for m in sorted(set(no) - have):       # 沒有交出下單表、策略帳戶也沒有買賣的月份：持股照前一個月
        before = [r for r in rows if r["月份"] < m]; hold = before[-1]["換完的持股"] if before else "—"
        sig = no[m]["原定出名單日"]; exe = next((d for d in cal if d > sig), "—")
        rows.append({"月份": m, "狀態": NOSHEET, "出名單日": sig, "下單日": exe, "賣出": "沒有", "買進": "沒有", "續抱": hold.replace("，其餘放 0050", ""), "換完的持股": hold,
                     "你的帳戶": "沒有下單表", "說明": ""})
        rows.sort(key=lambda r: r["月份"])
    blank = lambda m, sig, exe: {"月份": m, "狀態": "還沒有紀錄", "出名單日": sig, "下單日": exe, **{c: "等更新" for c in ("賣出", "買進", "續抱", "換完的持股")}, "你的帳戶": "—", "說明": "有沒有交出下單表，還沒有紀錄"}
    miss = cur if cur not in have and cur not in log and today >= st["本月訊號日"] else None      # 本月名單檔已產生、還沒成交，紀錄卻沒有這個月：不猜，不列買賣
    if miss: rows.append(blank(miss, st["本月訊號日"], st["本月執行日"]))
    over = {m: late_of(st, r, m, today) for m, r in late.items() if m not in have}; over = {m: (new or (late[m]["原定出名單日"], "—")) for m, (new, past) in over.items() if past or m < max(have | set(log))}
    for m, (sig, exe) in over.items(): rows.append(blank(m, sig, exe))      # 延後的新日期過了、沒有補記：當成還沒有紀錄
    rows.sort(key=lambda r: r["月份"])
    if not miss and over and max(over) >= max(have | set(log)): miss = max(over)
    planned = cur not in have and cur not in no and cur not in late and not miss
    if planned:
        sig, exe = st["本月訊號日"], st["本月執行日"]
        pick = lambda act: [r for r in actions if r["動作"] == act and r["代號"] != "0050"]
        sells, buys, keeps = pick("賣出"), pick("買進"), pick("續抱")
        none = not sells and not buys; over = today > exe
        state = "已換" if over and none else "等成交紀錄" if over else "名單已出"
        planned = state != "已換"
        rows.append({"月份": cur, "狀態": state, "出名單日": sig, "下單日": exe,
                     "賣出": "、".join(f"{r['名稱']}（{r['代號']}）" + (f"：{short(r.get('原因'))}" if r.get("原因") else "") for r in sells) or "沒有",
                     "買進": "、".join(f"{r['名稱']}（{r['代號']}）" for r in buys) or "沒有", "續抱": "、".join(r["名稱"] for r in keeps) or "沒有",
                     "換完的持股": "、".join(r["名稱"] for r in keeps + buys) + ("，" if keeps + buys else "") + "其餘放 0050",
                     "你的帳戶": mine_of(owner_dir, cur) or ("沒有紀錄" if state == "已換" else "看下面的正式下單表"), "說明": NONE if none else ""})
    last = max(r["月份"] for r in rows); nxt = st["下次執行日"][:7]
    y, k = int(last[:4]), int(last[5:7])
    exact = True                           # 下一次的日期要和 status 核對；status 還停在沒交表或延後的那個月時不核
    if nxt <= last: exact, nxt = False, f"{y + (k == 12)}-{k % 12 + 1:02d}"
    if cur in late and cur not in have and cur not in over: exact, nxt = False, cur
    gone = None                            # 出名單日過了卻沒有任何紀錄的月份（最近的一個）
    lost = lambda m, sig: m not in late and log.get(m, {}).get("下單表交出") != "是" and today > sig
    while True:
        k += 1
        if k == 13: y, k = y + 1, 1
        m = f"{y}-{k:02d}"; sig, exe = dates_of(cal, m)
        if not sig: break
        note = PENDING.get(m, "")
        if m == nxt and lost(m, st["下次訊號日"] if exact else sig):      # 可能連續幾個月都沒有紀錄：一個一個寫，下一次往後找
            rows.append(blank(m, sig, exe)); gone, exact, nxt = m, False, f"{int(m[:4]) + (m[5:] == '12')}-{int(m[5:]) % 12 + 1:02d}"; continue
        if m in late and m == nxt:         # 延後：status 已有新日期就用新的，沒有就寫還沒確定
            was = late[m]["原定出名單日"]; new, _ = late_of(st, late[m], m, today)
            exact = False; sig, exe = new or ("還沒確定", "還沒確定")
            note = f"申報期限延長，出名單日由 {md(was)} 改成 {md(sig)}" if new else f"原定 {md(was)} 出名單，申報期限延長，新日期還沒確定"
        if exact and m == nxt and (sig, exe) != (st["下次訊號日"], st["下次執行日"]) and m in PENDING:      # 申報期限已確定延長：以 status（已套期限例外表）為準
            sig, exe = st["下次訊號日"], st["下次執行日"]; note = "1 月營收申報期限延長，日期已照延長後調整"
        if exact and m == nxt and (sig, exe) != (st["下次訊號日"], st["下次執行日"]): raise SystemExit(f"{m} 日期 {sig}/{exe} 與 status {st['下次訊號日']}/{st['下次執行日']} 不同，停")
        w = "日期確定後才知道" if sig == "還沒確定" else f"{md(sig)} 晚上才知道"
        rows.append({"月份": m, "狀態": "下一次" if m == nxt else "還沒到", "出名單日": sig, "下單日": exe, "賣出": w, "買進": w, "續抱": w, "換完的持股": w, "你的帳戶": "—", "說明": note})
    rows.sort(key=lambda r: (r["狀態"] not in ("名單已出", "等成交紀錄"), r["狀態"] != "下一次", r["狀態"] not in ("已換", NOSHEET), r["月份"] if r["狀態"] not in ("已換", NOSHEET) else "".join(chr(255 - ord(c)) for c in r["月份"])))
    n = next(r for r in rows if r["狀態"] == "下一次"); p = next(r for r in rows if r["狀態"] == "已換")
    unknown = n["出名單日"] == "還沒確定"
    head = f"下一次換股：{n['說明']}。確定以前不用買、不用賣。" if unknown else f"下一次換股：{md(n['出名單日'])} 晚上 10 點後出名單，{md(n['下單日'])} 早上開盤下單。在那之前不用買、不用賣。"
    top = max((r for r in rows if r["狀態"] in ("已換", NOSHEET)), key=lambda r: r["月份"])
    for r in rows:                         # 沒交表的說明：連續幾個月照紀錄算；下次出名單日只寫在最近那一列，免得以後變成舊日期
        if r["狀態"] != NOSHEET or r["說明"]: continue
        c, m = 0, r["月份"]
        while m in no: c, m = c + 1, f"{int(m[:4]) - (m[5:] == '01')}-{(int(m[5:]) - 2) % 12 + 1:02d}"
        r["說明"] = ("這個月沒有交出下單表。照流程，舊股票照抱、0050 不動。" if c < 2 else f"已連續 {c} 個月沒有交出下單表。照流程，舊股票照抱；「跌破季線就賣」每月只在出名單那天看一次，這幾個月都沒有照它賣。") \
            + f"原因：{reason(r['月份'])}。" + ("" if r is not top or planned or miss or gone else "下次出名單日還沒確定。" if unknown else f"下次出名單日：{md(n['出名單日'])}。")
    if top["狀態"] == NOSHEET:
        head = f"{int(top['月份'][5:])} 月沒有交出下單表，原因：{reason(top['月份'])}。沒有下單表，就不要照網頁上的舊表或試算下單。" + (f"下一次換股：{n['說明']}。" if unknown else f"下一次換股：{md(n['出名單日'])} 晚上 10 點後出名單，{md(n['下單日'])} 早上開盤下單。")
    if miss or gone: head = f"{int((gone or miss)[5:])} 月有沒有交出下單表，還沒有紀錄。沒有收到下單表，就不要照網頁下單。" + ("" if unknown else f"下一次換股：{md(n['出名單日'])} 晚上 10 點後出名單，{md(n['下單日'])} 早上開盤下單。")
    if planned:
        c = rows[0]; head = (f"名單已出：{md(c['下單日'])} 早上開盤下單。策略帳戶賣出：{c['賣出']}。買進：{c['買進']}。" if c["狀態"] == "名單已出" else f"{md(c['下單日'])} 已過下單日，等成交紀錄更新。")
        if c["說明"] == NONE: head = f"名單已出：策略帳戶這個月不用買賣個股。你的帳戶照 {md(c['下單日'])} 的下單表做；下單表沒有列的就不用動。"
    meta = [{"label": "產生程式", "value": "xq_scripts/site/make_monthly.py"}, {"label": "今天", "value": today}, {"label": "重點", "value": head},
            {"label": "上一次", "value": f"上一次（{md(p['下單日'])}）策略帳戶賣出：{p['賣出']}。買進：{p['買進']}。"}]
    json.dump({"rows": rows, "meta": meta}, open(full_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    pub = [{k: v for k, v in r.items() if k != "你的帳戶"} for r in rows]
    json.dump({"rows": pub, "meta": meta}, open(os.path.join(data_dir, "monthly.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(head); print(len(rows), "個月")


if __name__ == "__main__":
    A = [a for a in sys.argv[1:] if not a.startswith("--nolist=")]; LP = [a[9:] for a in sys.argv[1:] if a.startswith("--nolist=")]
    if len(A) < 4: raise SystemExit("用法：make_monthly.py <data> <state/owner> <上傳用完整檔> <交易日曆檔> [...] [--nolist=<每月名單紀錄>]")
    main(A[0], A[1], A[2], A[3:], LP[0] if LP else LOG_DEFAULT)
