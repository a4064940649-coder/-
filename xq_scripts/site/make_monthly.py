# -*- coding: utf-8 -*-
# 產生網站「每個月換什麼股票」資料集 data/monthly.json（2026-12-26 加；產品擁有者要求：每一個月要換什麼股票，在網站上說清楚）。
# 用法：python3 -I -B xq_scripts/site/make_monthly.py <網站資料夾 data> <state/owner 資料夾> <上傳用完整檔（放暫存區，不進版控）> <交易日曆檔> [更多交易日曆檔]
# 倉庫是公開的：data/monthly.json（進版控）不含「你的帳戶」一欄；含那一欄的完整檔只寫到第三個參數，供上傳網站用。
# 讀：data/status.json、trades.json、actions.json、舊的 monthly.json（保留以前月份的賣出買進原因）、
#     state/owner/orders/owner_orders_<月>.json（只取動作與名稱，不取股數、價格、金額）、交易日曆檔（一行一個交易日 YYYY-MM-DD）
# 只整理已經有的紀錄與日期，不選股、不下單、不改帳戶檔。每天在 make_guide.py 之後跑。
import json, os, sys

FIRST = {"2026-11": ("2026-11-11", "2026-11-12")}          # 上線第一個月：照規則的出名單日與下單日
FIRST_BUYS = {"2026-11": "台玻（1802）：當月新選到的、閎暉（3311）：照規則該續抱的、和碩（4938）：照規則該續抱的、敦陽科（2480）：照規則該續抱的"}   # 上線第一天把策略當時該持有的一次買齊；當月名單只新選 1 檔
PAST_DATES = {"2026-12": ("2026-12-11", "2026-12-14")}
# 主管機關可能延長營收申報期限、日期會跟著改的月份（官方原文還沒取得，取得後改這裡）
PENDING = {"2027-02": "1 月營收的申報期限可能因春節延長；若延長，改成 2/16 出名單、2/17 下單。確定後這裡會更新"}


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


def main(data_dir, owner_dir, full_path, cals):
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
        sig, exe = FIRST.get(m) or PAST_DATES.get(m) or ((old[m]["出名單日"], old[m]["下單日"]) if m in old else dates_of(cal, m))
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
        rows.append({"月份": m, "狀態": "已換", "出名單日": sig, "下單日": exe, "賣出": names(sells, "賣出"), "買進": FIRST_BUYS.get(m) or names(buys, "買進"),
                     "續抱": "、".join(kept) or "沒有", "換完的持股": "、".join(held.values()) + "，其餘放 0050", "你的帳戶": mine, "說明": "策略上線第一天，把當時該持有的四檔一次買齊" if m in FIRST else ""})
    # 出名單日晚上（名單已出、還沒成交）：用本月換股清單 actions 先填，成交後改由成交紀錄填
    # 以前整個月沒有買賣的月份：沒有成交紀錄，沿用舊檔那一列，才不會從表上消失
    have = {r["月份"] for r in rows}
    rows += [{**r, "你的帳戶": mine_of(owner_dir, m) or "沒有紀錄"} for m, r in old.items() if m not in have and m != cur and r["狀態"] == "已換"]
    rows.sort(key=lambda r: r["月份"])
    planned = cur not in have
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
    last = rows[-1]["月份"]; nxt = st["下次執行日"][:7]
    y, k = int(last[:4]), int(last[5:7])
    while True:
        k += 1
        if k == 13: y, k = y + 1, 1
        m = f"{y}-{k:02d}"; sig, exe = dates_of(cal, m)
        if not sig: break
        note = PENDING.get(m, "")
        if m == nxt and (sig, exe) != (st["下次訊號日"], st["下次執行日"]) and m in PENDING:      # 申報期限已確定延長：以 status（已套期限例外表）為準
            sig, exe = st["下次訊號日"], st["下次執行日"]; note = "1 月營收申報期限延長，日期已照延長後調整"
        if m == nxt and (sig, exe) != (st["下次訊號日"], st["下次執行日"]): raise SystemExit(f"{m} 日期 {sig}/{exe} 與 status {st['下次訊號日']}/{st['下次執行日']} 不同，停")
        w = f"{md(sig)} 晚上才知道"
        rows.append({"月份": m, "狀態": "下一次" if m == nxt else "還沒到", "出名單日": sig, "下單日": exe, "賣出": w, "買進": w, "續抱": w, "換完的持股": w, "你的帳戶": "—", "說明": note})
    rows.sort(key=lambda r: (r["狀態"] not in ("名單已出", "等成交紀錄"), r["狀態"] != "下一次", r["狀態"] != "已換", r["月份"] if r["狀態"] != "已換" else "".join(chr(255 - ord(c)) for c in r["月份"])))
    n = next(r for r in rows if r["狀態"] == "下一次"); p = next(r for r in rows if r["狀態"] == "已換")
    head = f"下一次換股：{md(n['出名單日'])} 晚上 10 點後出名單，{md(n['下單日'])} 早上開盤下單。在那之前不用買、不用賣。"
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
    if len(sys.argv) < 5: raise SystemExit("用法：make_monthly.py <data> <state/owner> <上傳用完整檔> <交易日曆檔> [...]")
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
