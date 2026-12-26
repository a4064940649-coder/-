#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 產品擁有者「實際帳戶」的專屬下單表產生器（只產生檔案，不連券商、不下單、不改策略規則）。2026-12-04 加（EXEC-1204；eng_dryrun_2026-12 issues I06、I08）。
#
# 訊號日收盤後（先跑完 monthly_rebalance.py plan，正式名單已經出來）：
#   python3 -I -B xq_scripts/site/owner_orders.py --month 2026-12 --tsd <官方日K倉庫> --rev-cutoff 2026-12-11T22:00:00Z
#   讀 state/owner/account.json（現金、底倉股數）與 state/owner/holdings.csv（代號,股數,…；空手＝只有表頭），
#   寫 state/owner/orders/owner_orders_<月>.csv／.txt／.json。
#
# 做法（選股與配置完全沿用名單產生器 make_list.py 的 compute()／plan()，本檔只 import、不改它）：
#   1. 總資產＝現金＋持股 × 訊號日收盤（0050 也算）。緩衝比例 buffer（預設 0.97）：保留「總資產 ×(1−buffer)」的現金不投入。
#      - 空手：plan(total＝現金 × buffer)，和「空倉版」同一段程式，只是總資產換成他的本金 × 0.97。
#      - 有持股：plan(持股, cash＝現金 − 保留現金, base_shares＝帳上底倉股數)。續抱不調整；新買每檔＝（總資產 × buffer − 底倉）÷ 10
#        （新開始時＝總資產 × buffer × 7%）；空位與底倉放 0050；錢不夠時賣 0050 補、再不夠就少買（照 plan() 現行邏輯）。
#      - 現金比保留現金少時：保留現金就是手上全部現金（可投入現金＝0），不為了補緩衝去賣 0050；表上會寫出來。
#   2. 掛單價：買＝漲停價下一檔、賣＝跌停價上一檔（限價 ROD）。漲跌停與跳動單位直接呼叫 monthly_rebalance.py 的 limit_prices()／tick_of()，
#      不另寫一份（單元測試 test_owner_tools.py 用獨立算法比對）。參考價＝訊號日收盤；執行日若除權息，以券商軟體顯示的漲跌停為準。
#   3. 零股採 A（2026-12-01 產品擁有者決定）：整張 08:30～08:59 送整股單；零頭 09:00 起送盤中零股單，掛同一個價。
#   4. 若 <名單資料夾>/<月>.json（monthly_rebalance.py plan 產生的正式空倉版名單）要存在，且訊號日、前 20 名、買進名單要相同；不同或找不到就停（--force 才產生，表上標明不可發出）。
#
# 演練：--drill-signal-date latest（或 YYYY-MM-DD）把訊號日換成那一天（同 preview_today.py 的做法，只在本行程內替換、不改任何檔案），
#       輸出全部標「演練，不是正式名單」。演練一定要加 --state-dir／--out-dir 指到暫存資料夾。
# 個資：帳戶檔只有代號、股數、成本、日期、現金；不要放姓名、帳號、券商。
import argparse, csv, importlib.util, json, math, os, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
OWNER_DEFAULT = os.path.join(HERE, "state", "owner")


def load(name, path=None):
    p = path or os.path.join(HERE, name + ".py")
    sp = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


MR = load("monthly_rebalance")          # 只用它的 limit_prices／tick_of 與預設路徑；import 不會執行任何流程
limit_prices, tick_of = MR.limit_prices, MR.tick_of
E50, E50_NAME = "0050", "元大台灣50"


# ---------------------------------------------------------------- 帳戶狀態檔
def read_account(state_dir, account=None, holdings=None):
    """回傳 dict(cash, base, hold{代號: 股數}, cost{代號: 總成本}, as_of, paths)。"""
    ap = account or os.path.join(state_dir, "account.json"); hp = holdings or os.path.join(state_dir, "holdings.csv")
    if not os.path.exists(ap): raise SystemExit(f"找不到帳戶狀態檔 {ap}")
    A = json.load(open(ap, encoding="utf-8"))
    cash = float(A["現金"]); base = A.get("底倉股數"); base = None if base in (None, "") else float(base)
    hold, cost = {}, {}
    if os.path.exists(hp):
        with open(hp, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                c = (r.get("代號") or "").strip()
                if not c or c.startswith("#"): continue
                n = float(str(r.get("股數") or "0").replace(",", ""))
                if abs(n - round(n)) > 1e-9: raise SystemExit(f"持股檔 {hp} 的 {c} 股數不是整數（{n}）；實際帳戶不會有不足 1 股的股數，請檢查")
                if n < 0: raise SystemExit(f"持股檔 {hp} 的 {c} 股數是負的")
                if n:
                    hold[c] = hold.get(c, 0) + int(round(n))
                    cost[c] = cost.get(c, 0.0) + float(str(r.get("總成本") or "0").replace(",", "") or 0)
    if cash < -1e-6: raise SystemExit(f"帳戶狀態檔的現金是負的（{cash:,.2f}），請先修正")
    return dict(cash=cash, base=base, hold=hold, cost=cost, as_of=A.get("截至"), account_path=ap, holdings_path=hp)


# ---------------------------------------------------------------- 計算
def owner_plan(ml, res, acct, buffer):
    """照 make_list.plan() 算出產品擁有者帳戶這個月要做的事。回傳（plan, 口徑說明 dict）。"""
    hold = dict(acct["hold"]); cash = acct["cash"]; p50 = float(res["e50_close"]); ci = res["_ci"]
    mv = 0.0; nopx = []
    for c, n in hold.items():
        if c == E50: mv += n * p50; continue
        px = res["_row"](ci[c]).get("close") if c in ci else None
        if not px: nopx.append(c)
        mv += n * (px or 0.0)
    total = cash + mv
    target = total * (1.0 - buffer)                   # 想保留的現金
    reserve = min(target, cash)                       # 實際保留（現金不夠就全部保留，不賣 0050 來補）
    notes = []
    if nopx: notes.append(f"持股 {'、'.join(nopx)} 在訊號日沒有收盤價（停止交易或下市？），市值以 0 計，請人工處理。")
    if reserve < target - 0.5:
        notes.append(f"手上現金 {cash:,.0f} 元比要保留的緩衝 {target:,.0f} 元少：這個月緩衝只有 {reserve:,.0f} 元，不會為了補緩衝去賣 0050。")
    if not hold:
        pl = ml.plan(res, None, total=cash - reserve)
    else:
        pl = ml.plan(res, hold, cash=cash - reserve, base_shares=acct["base"])
    basis = dict(現金=cash, 持股市值_訊號日收盤=mv, 總資產=total, 緩衝比例=buffer, 保留現金目標=target, 保留現金=reserve,
                 投入計算的總資產=total - reserve, 帳上底倉股數=acct["base"], 沒有收盤價的持股=nopx)
    return pl, basis, notes


def lots_text(n):
    return f"{n // 1000} 張 {n % 1000} 股"


def build_rows(res, pl, acct):
    """plan → 下單表各列（先賣、後買、最後列續抱）。金額用訊號日收盤估。"""
    rows = []
    def add(act, code, name, sh, ref, etf, why, order=True):
        sh = int(round(sh)); r = {"順序": len(rows) + 1, "動作": act, "代號": code, "名稱": name, "股數": sh, "整張數": sh // 1000, "零股數": sh % 1000,
                                  "參考價": ref, "漲停價": "", "跌停價": "", "掛單價": "", "約金額": round(sh * ref) if ref else "", "掛單價金額": "", "備註": ""}
        memo = []
        if order and ref:
            lu, ld, bpx, spx = limit_prices(ref, etf)
            px = bpx if act == "買進" else spx
            r.update(漲停價=lu, 跌停價=ld, 掛單價=px, 掛單價金額=round(sh * px))
            if sh // 1000: memo.append(f"整股單 {sh // 1000} 張：08:30～08:59 送出，限價 {px:g}、ROD")
            if sh % 1000: memo.append(f"盤中零股單 {sh % 1000} 股：09:00 起送出，同樣限價 {px:g}、ROD")
            memo.append("開盤漲停沒成交→立刻刪單，不追、不改買別檔；沒有鎖漲停只是還沒成交→留到 09:10，仍沒成交才刪；處置股→等到 09:05（公告有寫撮合時間的，以公告為準）再判斷" if act == "買進" else "處置股以外的賣單沒成交→刪單，隔天開盤用券商當天顯示的跌停價上一檔再掛（回測規則）；處置股→等到 09:05（公告有寫撮合時間的，以公告為準）再判斷")
        elif order:
            memo.append("訊號日沒有收盤價，無法算掛單價，請人工處理")
        if why: memo.append(why)
        r["備註"] = "；".join(memo); rows.append(r)
    for st in pl["sells"]:
        if st["shares"] > 0: add("賣出", st["code"], st.get("name", ""), st["shares"], st.get("close") or 0, False, st.get("reason", ""))
    e = pl["e50"]; d50 = int(round(e["shares_after"] - e["shares_before"])); p50 = e["price"]
    if d50 < 0: add("賣出", E50, E50_NAME, -d50, p50, True, e["action"])
    for b in pl["buys"]:
        if b["action"] == "買進":
            add("買進", b["code"], b["name"], b["shares"], b["close"], False, f"L_MA 第 {b['rank_ma']} 名，目標 {b['target']:,.0f} 元" + ("；" + b["warn"] if b.get("warn") else ""))
    if d50 > 0: add("買進", E50, E50_NAME, d50, p50, True, e["action"])
    for st in pl["keeps"]:
        add("續抱", st["code"], st.get("name", ""), st["shares"], st.get("close") or 0, False, "不用動；" + st.get("reason", ""), order=False)
    keep50 = int(round(min(e["shares_before"], e["shares_after"])))
    if keep50 > 0:
        add("續抱", E50, E50_NAME, keep50, p50, True, f"不用動；換股後 0050 共 {e['shares_after']:,.0f} 股，其中底倉 {pl['band']['base_shares_new']:,.0f} 股", order=False)
    return rows


COLS = ["順序", "動作", "代號", "名稱", "股數", "整張數", "零股數", "參考價", "漲停價", "跌停價", "掛單價", "約金額", "掛單價金額", "備註"]


def wlen(s):
    return sum(2 if unicodedata.east_asian_width(ch) in "WFA" else 1 for ch in str(s))


def pad(s, w, right=False):
    s = str(s); k = max(w - wlen(s), 0)
    return " " * k + s if right else s + " " * k


def num(x, money=False):
    if x == "" or x is None: return "—"
    return f"{x:,.0f}" if money else (f"{x:,}" if isinstance(x, int) else f"{x:g}")


def summary(ml, pl, basis, rows):
    buy = [r for r in rows if r["動作"] == "買進"]; sell = [r for r in rows if r["動作"] == "賣出"]
    bv = sum(r["約金額"] or 0 for r in buy); sv = sum(r["約金額"] or 0 for r in sell)
    bw = sum(r["掛單價金額"] or 0 for r in buy)
    cash_end = pl["cash_left"] + basis["保留現金"]
    e = pl["e50"]; d50 = e["shares_before"] - e["shares_after"]; p50 = e["price"]
    net50 = d50 * p50 * (1 - 0.5 * ml.etf_tick(p50) / p50) * (1 - ml.FEE - ml.TAX_ETF) if d50 > 0 else 0.0      # 和 make_list.plan() 賣 0050 的估法相同
    return dict(賣出約金額=sv, 買進約金額=bv, 買進掛單價金額_最壞=bw, 估計賣出實得=sum(st.get("est_proceeds", 0.0) for st in pl["sells"]) + net50,
                預估現金剩餘=cash_end, 其中保留緩衝=basis["保留現金"], 其中規則內零頭=pl["cash_left"],
                可承受買進平均多貴_pct=(cash_end / bv * 100) if bv else None,
                每檔目標金額=pl["unit"], 換股後0050股數=pl["e50"]["shares_after"], 換股後底倉股數=pl["band"]["base_shares_new"])


def render_txt(a, res, pl, basis, rows, S, notes, drill, check):
    sig = res["sig_date"]; exd = res.get("exec_date") or "訊號日的下一個交易日"
    L = []
    if drill: L += ["【演練，不是正式名單；不要照這張下單】" + drill, ""]
    L += [f"產品擁有者下單表　訊號月份 {a.month}（訊號日 {sig} 收盤後產生；預計 {exd} 開盤執行）",
          "=" * 100,
          f"帳戶（{basis['帳戶截至'] or '未註明日期'}）：現金 {basis['現金']:,.0f} 元＋持股市值（訊號日收盤）{basis['持股市值_訊號日收盤']:,.0f} 元＝總資產 {basis['總資產']:,.0f} 元",
          f"緩衝：保留現金 {basis['保留現金']:,.0f} 元（總資產 ×{1 - basis['緩衝比例']:.2%}）；用 {basis['投入計算的總資產']:,.0f} 元照策略規則計算。"
          f"新買每檔目標 {S['每檔目標金額']:,.0f} 元。",
          f"名單核對：{check}", ""]
    W = [4, 6, 6, 12, 8, 6, 6, 9, 9, 9, 9, 11, 11]
    head = "".join(pad(c, w, right=i >= 4) + " " for i, (c, w) in enumerate(zip(COLS[:-1], W)))
    for title, acts in (("一、先賣（08:30～08:59 送整股單；零頭 09:00 起送盤中零股單）", ("賣出",)), ("二、再買（同上）", ("買進",)), ("三、續抱（不用下單）", ("續抱",))):
        rs = [r for r in rows if r["動作"] in acts]
        L += [title, head, "-" * wlen(head)]
        if not rs: L.append("（無）")
        for r in rs:
            v = [r["順序"], r["動作"], r["代號"], r["名稱"], num(r["股數"]), num(r["整張數"]), num(r["零股數"]), num(r["參考價"]), num(r["漲停價"]), num(r["跌停價"]),
                 num(r["掛單價"]), num(r["約金額"], True), num(r["掛單價金額"], True)]
            L.append("".join(pad(x, w, right=i >= 4) + " " for i, (x, w) in enumerate(zip(v, W))))
            L.append("      └ " + r["備註"])
        L.append("")
    skip = [b for b in pl["buys"] if b["action"] not in ("買進", "續抱（已持有）")]
    L += ["四、合計與現金",
          f"  賣出約 {S['賣出約金額']:,.0f} 元（扣滑價、手續費、交易稅後估計實得 {S['估計賣出實得']:,.0f} 元）",
          f"  買進約 {S['買進約金額']:,.0f} 元（以訊號日收盤估）；若全部以掛單價成交（最壞情況）是 {S['買進掛單價金額_最壞']:,.0f} 元——這只是委託金額上限，開盤是單一價格成交，不會因為掛高而買貴。",
          f"  預估現金剩餘 {S['預估現金剩餘']:,.0f} 元＝保留緩衝 {S['其中保留緩衝']:,.0f}＋規則內零頭 {S['其中規則內零頭']:,.0f}（已照研究中心嚴成本估：每邊半檔＋0.3% 滑價、手續費、交易稅）。"
          + (f"\n  換句話說：買進的股票開盤平均比訊號日收盤再貴約 {S['可承受買進平均多貴_pct']:.1f}% 以內，現金都夠；超過就會不夠，要在交割日（成交後第 2 個營業日）前補錢。因為賣單沒成交而不夠的，見下面第五段步驟 5。" + ("（有賣出時，賣出價若比訊號日收盤低，餘裕會更少。）" if S["賣出約金額"] else "") if S["可承受買進平均多貴_pct"] is not None else ""),
          f"  換股後 0050 共 {S['換股後0050股數']:,.0f} 股，其中底倉 {S['換股後底倉股數']:,.0f} 股。0050：{pl['e50']['action']}。底倉／衛星：{pl['band']['action']}。",
          f"  名單上沒買的：{'、'.join(b['code'] + ' ' + b['name'] + '（' + b['action'] + '）' for b in skip) or '無'}"]
    L += [f"  注意：{n}" for n in notes] + [""]
    L += ["五、下單步驟提醒",
          f"  0. {exd} 08:15～08:20：上市股票的處置狀態待 08:15 確認，08:20 再看一次早上的「新增處置股」短表。寫「新增：○○」的，那一檔照處置股做：買單要在 08:59 前備足現金、辦好券商預收，辦不好就不送，已送的刪掉；賣單照常送。寫「還沒更新」或沒收到：先照本表與昨晚的處置提醒準備，最晚 08:55 再通知一次；到 08:55 還是沒有，單子照常在 08:59 前送出。早上的短表只會增加，不會取消昨晚已標的處置股；你要賣、但短表沒列到的，自己到券商軟體看有沒有處置標示。",
          "  1. 程式只產生這張表，不會下單。參考價＝訊號日收盤；執行日若有除權息，漲跌停以券商軟體顯示的為準（買＝漲停價下一檔、賣＝跌停價上一檔）。",
          "  2. 08:30～08:59：整張的部分送「整股、限價、ROD」，先送賣單再送買單，價格照「掛單價」欄。",
          "  3. 09:00 開盤：看成交回報。還沒開盤（暫緩開盤約 2 分鐘）先等。開盤漲停買不到／開盤跌停賣不掉 → 立刻刪單。處置股→等到 09:05（公告有寫撮合時間的，以公告為準）再判斷。買單沒有鎖漲停、只是還沒成交 → 留到 09:10，仍沒成交才刪；分不出來的買單直接刪。09:10 以後帳上不可以留整張買單（開盤不能設定自動取消，要人工刪；公告撮合時間晚於 09:10 的處置股除外）。處置股以外的賣單沒成交 → 刪單，隔天開盤用當天的跌停價上一檔再掛。買不到的不追、不改買別檔，錢留著。",
          "  4. 09:00 起：零頭送「盤中零股、限價、ROD」，價格和整張同一個掛單價（零股 09:00 開盤，之後約每 5 秒撮合一次）。該檔開盤漲停／跌停就不要送。收盤前沒成交的零股單刪掉。",
          "  5. 有賣單沒成交時：缺口＝買進成交金額＋手續費 − 已成交賣出實得 − 交割帳戶現在的現金（還掛著的零股買單照委託價先算進去；處置股已預收的錢加回現金）。缺口大於 0 就當天賣 0050：股數＝（缺口＋40）÷（0050 買進報價×0.997），無條件進位；限價、ROD，13:00 前成交；賣完、零股都有結果後再算一次。只是買貴而不夠的，照原規則在交割日前補錢。",
          "  6. 一律不用市價單。不要因為某檔沒買到就把錢挪去買名單外的股票。",
          "  7. 交割：成交後第 2 個營業日上午扣款，銀行帳戶的錢要夠付「實際成交金額＋手續費」。",
          "  8. 當天收盤後：每一筆委託（整股、零股分開各一列，沒成交的也記，成交股數填 0）記到成交紀錄 fill_log.csv，再跑 owner_fills.py 更新帳戶。",
          ""]
    if drill: L += ["【演練，不是正式名單；不要照這張下單】"]
    return "\n".join(L) + "\n"


def list_check(a, res):
    """和 monthly_rebalance.py plan 產生的正式空倉版名單核對。回傳（說明, 是否相符或 None＝沒得比）。"""
    p = os.path.join(a.lists_dir, a.month + ".json")
    if not os.path.exists(p): return f"找不到正式名單 {p}（還沒跑 monthly_rebalance.py plan？），沒有核對", None
    J = json.load(open(p, encoding="utf-8"))
    same = (J.get("sig_date") == res["sig_date"] and [t["code"] for t in J.get("top20", [])] == [t["code"] for t in res["top20"]]
            and [t["code"] for t in J.get("f1", [])] == [t["code"] for t in res["f1"]])
    return (f"和正式名單 {os.path.basename(p)}（訊號日 {J.get('sig_date')}）的前 20 名與買進名單" + ("相同" if same else "不同！")), same


def main(argv=None):
    ap = argparse.ArgumentParser(description="產品擁有者實際帳戶的下單表（只產生檔案，不下單）")
    ap.add_argument("--month", required=True, help="訊號月份，例如 2026-12（用 2026-11 營收）")
    ap.add_argument("--tsd", required=True, help="官方日 K 倉庫（git）")
    ap.add_argument("--state-dir", default=OWNER_DEFAULT, help="帳戶狀態資料夾（account.json、holdings.csv）")
    ap.add_argument("--account", help="帳戶狀態檔（預設 <state-dir>/account.json）"); ap.add_argument("--holdings", help="持股檔（預設 <state-dir>/holdings.csv）")
    ap.add_argument("--buffer", type=float, default=0.97, help="緩衝比例：用總資產 × 這個比例計算，其餘留現金（預設 0.97）")
    ap.add_argument("--out-dir", help="輸出資料夾（預設 <state-dir>/orders）")
    ap.add_argument("--rev-cutoff", help="補充營收的時點截止，寫「訊號日T22:00:00Z」（＝台北 22:00）；要和 monthly_rebalance.py plan 用同一個")
    ap.add_argument("--raw", help="研究中心的官方日 K 封存倉庫（預設 make_list.py 的 RAW_DEFAULT）")
    ap.add_argument("--extra-repo", action="append", default=[], help="額外的營收備援小倉庫，可多次（和 monthly_rebalance.py 相同）")
    ap.add_argument("--make-list", default=MR.ML_DEFAULT); ap.add_argument("--twt49u-dir", default=MR.TWT49U_DEFAULT)
    ap.add_argument("--lists-dir", default=MR.LISTS_DEFAULT, help="正式名單資料夾（只讀，用來核對）")
    ap.add_argument("--force", action="store_true", help="和正式名單不同、或找不到正式名單時仍然產生（輸出會標明不可發出）")
    ap.add_argument("--drill-signal-date", help="演練：把訊號日換成這一天（YYYY-MM-DD 或 latest）；輸出標明是演練")
    a = ap.parse_args(argv)
    if not (0.5 <= a.buffer <= 1.0): raise SystemExit("--buffer 要在 0.5～1 之間")
    a.state_dir = os.path.abspath(a.state_dir); a.out_dir = os.path.abspath(a.out_dir or os.path.join(a.state_dir, "orders"))
    a.make_list = os.path.abspath(a.make_list); a.twt49u_dir = os.path.abspath(a.twt49u_dir); a.lists_dir = os.path.abspath(a.lists_dir)
    if a.drill_signal_date and (a.state_dir == os.path.abspath(OWNER_DEFAULT) or a.out_dir.startswith(os.path.abspath(OWNER_DEFAULT))):
        raise SystemExit("演練（--drill-signal-date）不能讀寫正式的 state/owner，請用 --state-dir／--out-dir 指到暫存資料夾")
    acct = read_account(a.state_dir, a.account, a.holdings)
    sys.path.insert(0, os.path.dirname(a.make_list))
    ml = load("make_list", a.make_list)
    D = ml.Data([a.raw or ml.RAW_DEFAULT, a.tsd] + [os.path.abspath(r) for r in a.extra_repo], rev_cutoff=a.rev_cutoff)
    drill = ""
    if a.drill_signal_date:
        d = D.dates[-1] if a.drill_signal_date == "latest" else a.drill_signal_date
        if d not in D.dates: raise SystemExit(f"官方日 K 沒有 {d}")
        k = D.dates.index(d)
        ml.signal_day = lambda D_, month, deadline=False: (k, k + 1 if k + 1 < len(D.dates) else None, "")
        drill = f"（把 {d} 當成訊號日、用 --month {a.month} 對應的營收月份試算）"
    res = ml.compute(D, a.month, exright=True, twt49u_dir=a.twt49u_dir, extra_codes=[c for c in acct["hold"] if c != E50], deadline=True, reduce=True)
    if res.get("status") != "有訊號": raise SystemExit(f"名單狀態是「{res.get('status')}」：{res.get('reason')}（沒有產生下單表）")
    if drill: check, same = "演練，不核對正式名單", None
    else:
        check, same = list_check(a, res)
        if same is None and not a.force: raise SystemExit(check + "。停止，沒有產生下單表：先跑完 monthly_rebalance.py plan；確定要產生請加 --force")
        if same is False and not a.force: raise SystemExit(check + " 請確認官方日 K 倉庫與 --rev-cutoff 和 monthly_rebalance.py plan 用的相同；確定要產生請加 --force")
        if not same: check += "【--force 產生，沒有通過名單核對，不可發出】"
    pl, basis, notes = owner_plan(ml, res, acct, a.buffer)
    basis["帳戶截至"] = acct["as_of"]
    notes = notes + [n for n in pl["notes"] if "輸入的總資產比持股市值還少" not in n]
    if pl["band"].get("trim_value"):
        notes.append(f"衛星占比超過 80% 而且現金＋0050 不足：規則要依市值等比例減碼續抱股共約 {pl['band']['trim_value']:,.0f} 元。程式沒有自動算每檔減多少（和 monthly_rebalance.py 相同），這張表沒有包含這些賣單，請找工程人工處理。")
    if pl["cash_left"] < -1: notes.append(f"照估計現金會不足 {-pl['cash_left']:,.0f} 元（0050 也不夠賣），請人工檢查。")
    if pl["e50"]["shares_after"] < -1e-9: notes.append("要賣的 0050 超過持有股數，請人工檢查。")
    rows = build_rows(res, pl, acct)
    S = summary(ml, pl, basis, rows)
    os.makedirs(a.out_dir, exist_ok=True)
    pre = os.path.join(a.out_dir, f"owner_orders_{a.month}" + ("_drill" if drill else ""))
    with open(pre + ".csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        if drill: w.writerow(["# 演練，不是正式名單；不要照這張下單 " + drill])
        w.writerow(COLS)
        for r in rows: w.writerow([r[c] for c in COLS])
        w.writerow([]); w.writerow(["# 合計"])
        for k, v in S.items(): w.writerow(["#", k, "" if v is None else round(v, 2)])
        w.writerow(["# 訊號日", res["sig_date"], "預計執行日", res.get("exec_date") or "訊號日的下一個交易日", "名單核對", check])
        for n in notes: w.writerow(["# 注意", n])
    txt = render_txt(a, res, pl, basis, rows, S, notes, drill, check)
    open(pre + ".txt", "w", encoding="utf-8").write(txt)
    ex = res.get("_ex"); ci = res["_ci"]; opens = None
    if ex is not None:                                    # 事後重跑或演練才有：執行日開盤價（給演練造假成交用）
        opens = {r["代號"]: (lambda o: o if (o == o and o > 0) else None)(float(ex["e50_open"]) if r["代號"] == E50 else float(ex["open"][ci[r["代號"]]]) if r["代號"] in ci else float("nan")) for r in rows}
    J = dict(月份=a.month, 演練=bool(drill), 演練說明=drill, 訊號日=res["sig_date"], 預計執行日=res.get("exec_date"), 營收月份=res.get("rev_month"), 營收截止=a.rev_cutoff,
             名單核對=check, 帳戶=dict(basis, 持股=acct["hold"]), 合計=S, 換股後底倉股數=pl["band"]["base_shares_new"], 換股後0050股數=pl["e50"]["shares_after"],
             下單表=rows, 注意=notes, 前20名=[t["code"] for t in res["top20"]], 買進名單=[t["code"] for t in res["f1"]], 執行日開盤_事後才有=opens,
             plan={k: v for k, v in pl.items()}, 產生程式="xq_scripts/site/owner_orders.py")
    json.dump(J, open(pre + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(txt); print(f"已寫：{pre}.csv／.txt／.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
