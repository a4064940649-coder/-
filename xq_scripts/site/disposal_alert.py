#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 換股名單處置股提醒（2026-12-08 加）。只提醒，不改選股、進出場、資金配置；不連網、不下單。
#
#   python3 -I -B xq_scripts/site/disposal_alert.py --exec-date 2026-12-14 \
#       --list xq_scripts/site/state/orders/orders_2026-12_strategy.csv \
#       --holdings xq_scripts/site/state/holdings_after_2026-11.csv
#
# 輸入：
#   --list      預計下單清單（monthly_rebalance.py plan 的 orders_<月>_*.csv：欄位 方向／代號／名稱）、名單 csv（代號 或 code 欄；
#               有 方向／動作 欄就用它判斷買賣，沒有就當「名單」），或 preview.json 這類 {"rows": [...]} 的 json。可給多次。
#   --holdings  目前持股 csv（代號,股數）。名單裡標「賣」的持股、或名單完全沒有買賣欄時「持股不在名單上」的股票，算「會被賣出」。
#   --exec-date 執行日（開盤換股那天）。
# 資料（只用每日更新流程已經在抓的檔，o_forward_infra_live/daily_step0.sh 的 screener 稀疏複製）：
#   data/extras/warnings_hist.csv.gz  date＝公告日、flag＝處置／注意、start／end＝處置起訖（上市＋上櫃）
#   data/extras/warnings.csv           最新一天的快照（處置＝快照日下一個交易日仍在處置；沒有起訖日）
#   data/extras/updated.json           快照日期；data/extras/tw_holidays.json 休市日；data/stock_list.csv 名稱與市場
#   處置措施文字（選用）：agents/o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv 的 measure（證交所處置公告封存整理，
#   只有上市、只到 2026-10），依 代號＋起訖日 完全相同才採用。撮合間隔、預收款券只依這段文字；沒有文字一律寫「需查證」。
# 輸出：stdout 白話表格；json（預設 xq_scripts/site/state/orders/disposal_alert_<執行日>.json）。
import argparse, csv, datetime as dt, gzip, hashlib, io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TW = os.path.join(HERE, "..", "..", "research", "tw_stock_selection")
SCREENER_DEFAULT = os.path.join(TW, "agents", "o_forward_infra_live", "raw", "screener", "data")
MEASURES_DEFAULT = os.path.join(TW, "agents", "o_disposal_list_pit_audit_pkl18", "data", "DISP_OFFICIAL_v2.csv")
STATE_DIR = os.path.join(HERE, "state")
CHECK = "需查證"
CN_NUM = {"一": 1, "二": 2, "三": 3, "五": 5, "十": 10, "十五": 15, "二十": 20, "二十五": 25, "三十": 30, "六十": 60}


def D(s): return dt.date.fromisoformat(str(s).strip()[:10])


def sha256(p):
    with open(p, "rb") as fh: return hashlib.sha256(fh.read()).hexdigest()


def read_text(p):
    with open(p, "rb") as fh: raw = fh.read()
    if p.endswith(".gz"): raw = gzip.decompress(raw)
    return raw.decode("utf-8-sig")


def read_csv(p): return list(csv.DictReader(io.StringIO(read_text(p))))


# ---------------------------------------------------------------- 交易日
class Cal:
    def __init__(self, holidays): self.h = set(holidays)
    def is_td(self, d): return d.weekday() < 5 and d.isoformat() not in self.h
    def prev(self, d):
        d -= dt.timedelta(days=1)
        while not self.is_td(d): d -= dt.timedelta(days=1)
        return d
    def nxt(self, d):
        d += dt.timedelta(days=1)
        while not self.is_td(d): d += dt.timedelta(days=1)
        return d
    def between(self, a, b):
        """(a, b] 之間的交易日。"""
        out, d = [], a
        while True:
            d = self.nxt(d)
            if d > b: return out
            out.append(d)


def load_holidays(p):
    if not p or not os.path.exists(p): return []
    j = json.loads(read_text(p)); return [x for v in j.get("years", {}).values() for x in v]


# ---------------------------------------------------------------- 處置措施文字
def parse_measure(text):
    """官方處置措施文字 → (撮合間隔, 預收款券)。文字沒寫到的一律「需查證」。"""
    if not text: return CHECK, CHECK
    t = str(text)
    m = re.search(r"(\d+|[一二三五六十]+)\s*分鐘", t)
    gap = CHECK
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else CN_NUM.get(m.group(1))
        if n: gap = f"約每 {n} 分鐘撮合一次（公告：{t}）"
    if re.search(r"(預收|收足|收取).{0,6}款券|款券.{0,4}(預收|收足)", t): pre = f"需要（公告：{t}）"
    else: pre = CHECK
    return gap, pre


def load_measures(p):
    out = {}
    if not p or not os.path.exists(p): return out
    for r in read_csv(p):
        try: out[(r["code"].strip(), D(r["start"]), D(r["end"]))] = r.get("measure", "").strip()
        except (KeyError, ValueError): continue
    return out


# ---------------------------------------------------------------- 處置資料
def load_disposal(screener_dir):
    hist_p = os.path.join(screener_dir, "extras", "warnings_hist.csv.gz")
    snap_p = os.path.join(screener_dir, "extras", "warnings.csv")
    upd_p = os.path.join(screener_dir, "extras", "updated.json")
    ev, att, dates = [], {}, set()
    for r in read_csv(hist_p):
        try: d = D(r["date"])
        except (KeyError, ValueError): continue
        dates.add(d); c = r["code"].strip()
        if r["flag"].strip() == "處置" and r.get("start") and r.get("end"):
            ev.append({"code": c, "announce": d, "start": D(r["start"]), "end": D(r["end"])})
        elif r["flag"].strip() == "注意":
            att.setdefault(c, []).append(d)
    snap = []
    if os.path.exists(snap_p):
        snap = [r["code"].strip() for r in read_csv(snap_p) if r.get("flag", "").strip() == "處置"]
    snap_date = None
    if os.path.exists(upd_p):
        try: snap_date = D(json.loads(read_text(upd_p))["date"])
        except (KeyError, ValueError): pass
    src = {p: sha256(p) for p in (hist_p, snap_p, upd_p) if os.path.exists(p)}
    return {"events": ev, "attention": att, "hist_last": max(dates) if dates else None, "snap": snap, "snap_date": snap_date, "sha256": src}


def load_names(p):
    if not p or not os.path.exists(p): return {}
    return {r["code"].strip(): (r.get("name", "").strip(), r.get("market", "").strip()) for r in read_csv(p)}


# ---------------------------------------------------------------- 名單
CODE_KEYS = ("代號", "code", "stock_id", "股票代號")
SIDE_KEYS = ("方向", "動作", "action", "side")
NAME_KEYS = ("名稱", "name")


def norm_side(s):
    s = (s or "").strip()
    if not s: return ""
    if "賣" in s or s.lower() == "sell": return "賣"
    if "買" in s or s.lower() == "buy": return "買"
    if "續抱" in s or "持有" in s or s.lower() == "hold": return "續抱"
    return s


def read_list(p):
    if p.endswith(".json"):
        j = json.loads(read_text(p)); rows = j["rows"] if isinstance(j, dict) else j
    else:
        rows = read_csv(p)
    out = []
    for r in rows:
        code = next((str(r[k]).strip() for k in CODE_KEYS if k in r and str(r[k]).strip()), None)
        if not code: continue
        side = next((norm_side(str(r[k])) for k in SIDE_KEYS if k in r and r[k] is not None), "")
        if side == "0050": side = ""                                   # preview.json 的 0050 列：方向看原因欄
        if code == "0050" and not side:
            why = str(r.get("原因", "")); side = "賣" if "賣" in why else "買" if "買" in why else ""
        name = next((str(r[k]).strip() for k in NAME_KEYS if k in r and r[k]), "")
        out.append({"code": code, "name": name, "side": side, "src": os.path.basename(p)})
    return out


def read_holdings(p):
    return [r[next(k for k in CODE_KEYS if k in r)].strip() for r in read_csv(p) if any(k in r for k in CODE_KEYS)]


# ---------------------------------------------------------------- 判斷
def judge(code, E, dsp, cal, measures):
    hits = sorted([e for e in dsp["events"] if e["code"] == code and e["start"] <= E <= e["end"]], key=lambda e: (e["start"], e["end"]))
    r = {"in_disposal": False, "status": "未見處置", "start": None, "end": None, "announce": None, "match_interval": "", "prepay": "", "measure_text": None, "notes": []}
    if hits:
        s = min(e["start"] for e in hits); e_ = max(e["end"] for e in hits)
        allc = [e for e in dsp["events"] if e["code"] == code]
        grew = True
        while grew:                                                     # 相連或重疊的處置（延長、再處置）併成一段連續期間
            grew = False
            for e in allc:
                if e not in hits and e["start"] <= cal.nxt(e_) and cal.nxt(e["end"]) >= s:
                    hits.append(e); s = min(s, e["start"]); e_ = max(e_, e["end"]); grew = True
        mt = next((measures.get((code, h["start"], h["end"])) for h in hits if measures.get((code, h["start"], h["end"]))), None)
        gap, pre = parse_measure(mt)
        r.update(in_disposal=True, status="處置中", start=s.isoformat(), end=e_.isoformat(), announce=max(h["announce"] for h in hits).isoformat(),
                 match_interval=gap, prepay=pre, measure_text=mt)
        if len(hits) > 1: r["notes"].append(f"{len(hits)} 筆處置記錄重疊或相連（起訖取連續期間）")
        if e_ == E: r["notes"].append("執行日是處置最後一天")
    elif code in dsp["snap"] and dsp["snap_date"]:
        nd = cal.nxt(dsp["snap_date"])
        cover = [e for e in dsp["events"] if e["code"] == code and e["start"] <= nd <= e["end"]]
        if not cover:
            r.update(status="快照列處置、起訖日不明", match_interval=CHECK, prepay=CHECK)
            r["notes"].append(f"{dsp['snap_date']} 最新快照列為處置，但歷史檔沒有涵蓋 {nd} 的起訖日；執行日是否在處置{CHECK}")
    att = sorted(d for d in dsp["attention"].get(code, []) if d <= E)
    if att:
        lo = E
        for _ in range(10): lo = cal.prev(lo)
        recent = [d for d in att if d >= lo]
        if recent: r["notes"].append(f"近 10 個交易日列注意股 {len(recent)} 次（最後 {recent[-1]}）")
    return r


def coverage(dsp, E, cal):
    need = cal.prev(E)                                                  # 執行日開始的處置最晚在前一個交易日公告
    last = dsp["hist_last"]
    gap_days = [d.isoformat() for d in cal.between(last, need)] if last and last < need else []
    if gap_days:
        txt = (f"處置資料只涵蓋到 {last} 的公告；{gap_days[0]}～{gap_days[-1]} 公告、{E} 生效的處置還沒涵蓋。"
               f"「未見處置」只代表到 {last} 為止沒有，{need} 盤後（每日流程更新後）要再跑一次，或到證交所／櫃買「處置有價證券」公告確認")
    else:
        txt = f"處置資料涵蓋到 {last} 的公告，已含 {E} 生效的處置（{need} 盤後公告）"
    return {"hist_last_announce": last.isoformat() if last else None, "snapshot_date": dsp["snap_date"].isoformat() if dsp["snap_date"] else None,
            "needed_through": need.isoformat(), "gap_trading_days": gap_days, "complete": not gap_days, "text": txt}


def build(lists, holdings, E, dsp, names, measures, cal):
    rows, seen = [], set()
    for it in lists:
        key = (it["code"], it["side"])
        if key in seen: continue
        seen.add(key)
        nm, mk = names.get(it["code"], ("", ""))
        r = {"code": it["code"], "name": it["name"] or nm, "market": mk, "side": it["side"] or "名單", "source": it["src"], "held_now": it["code"] in holdings}
        r.update(judge(it["code"], E, dsp, cal, measures)); rows.append(r)
    has_side = any(it["side"] for it in lists)
    listed = {it["code"] for it in lists}
    sold = []
    for c in holdings:
        if has_side: will_sell = any(it["code"] == c and it["side"] == "賣" for it in lists); how = "名單標賣出"
        else: will_sell = c not in listed; how = "持股不在名單上（推定賣出）"
        if not will_sell: continue
        nm, mk = names.get(c, ("", ""))
        r = {"code": c, "name": nm, "market": mk, "how": how}; r.update(judge(c, E, dsp, cal, measures)); sold.append(r)
    return rows, sold


# ---------------------------------------------------------------- 輸出
def fmt_table(head, rows):
    line = lambda xs: "| " + " | ".join(str(x) if str(x) != "" else " " for x in xs) + " |"
    return "\n".join([line(head), "|" + "---|" * len(head)] + [line(r) for r in rows])


def flag_text(r):
    if r["in_disposal"]: return "是"
    if r["status"].startswith("快照"): return "可能（需查證）"
    return "未見"


def render(res):
    m = res["meta"]; L = []
    L.append(f"【換股名單處置股提醒】執行日 {m['exec_date']}（只提醒，不改名單）")
    L.append(f"資料：{m['coverage']['text']}。")
    L.append("")
    head = ["方向", "代號", "名稱", "市場", "執行日處置中", "處置期間", "撮合間隔", "預收款券", "備註"]
    tb = [[r["side"], r["code"], r["name"], r["market"], flag_text(r), f"{r['start']}～{r['end']}" if r["start"] else "—",
           r["match_interval"] or "—", r["prepay"] or "—", "；".join(r["notes"]) or ""] for r in res["rows"]]
    L.append("一、名單逐檔"); L.append(fmt_table(head, tb)); L.append("")
    L.append("二、目前持股中會被賣出、且執行日在處置期間")
    hit = [r for r in res["sold_holdings"] if r["in_disposal"] or r["status"].startswith("快照")]
    if hit:
        L.append(fmt_table(["代號", "名稱", "判斷", "執行日處置中", "處置期間", "撮合間隔", "預收款券", "備註"],
                           [[r["code"], r["name"], r["how"], flag_text(r), f"{r['start']}～{r['end']}" if r["start"] else "—",
                             r["match_interval"] or "—", r["prepay"] or "—", "；".join(r["notes"])] for r in hit]))
    else:
        L.append(f"無（會被賣出的持股：{'、'.join(r['code'] + ' ' + r['name'] for r in res['sold_holdings']) or '無'}，都未見處置）")
    L.append("")
    s = res["summary"]
    L.append(f"小結：名單 {s['n_rows']} 列，執行日處置中 {s['n_in_disposal']} 檔{('（' + '、'.join(s['in_disposal_codes']) + '）') if s['in_disposal_codes'] else ''}；"
             f"起訖日不明需查證 {len(s['check_codes'])} 檔{('（' + '、'.join(s['check_codes']) + '）') if s['check_codes'] else ''}；"
             f"會賣出的持股處置中 {len(s['sold_in_disposal_codes'])} 檔{('（' + '、'.join(s['sold_in_disposal_codes']) + '）') if s['sold_in_disposal_codes'] else ''}。")
    if s["n_in_disposal"] or s["sold_in_disposal_codes"] or s["check_codes"]:
        L.append("提醒：處置股要先備款（買）／備券（賣），而且是分盤撮合、不是連續交易，09:00 開盤不一定一次成交；撮合間隔與預收比例以交易所公告為準。")
    return "\n".join(L)


def run(argv=None):
    ap = argparse.ArgumentParser(description="換股名單處置股提醒")
    ap.add_argument("--exec-date", required=True)
    ap.add_argument("--list", action="append", required=True, help="預計下單清單／名單 csv 或 json，可給多次")
    ap.add_argument("--holdings", help="目前持股 csv（代號,股數）")
    ap.add_argument("--screener", default=SCREENER_DEFAULT, help="screener 稀疏複製的 data 資料夾")
    ap.add_argument("--measures", default=MEASURES_DEFAULT, help="處置措施文字表（code,start,end,measure）；給空字串不用")
    ap.add_argument("--json-out", help="預設 state/orders/disposal_alert_<執行日>.json")
    ap.add_argument("--now", help="（測試用）產生時間")
    a = ap.parse_args(argv)
    E = D(a.exec_date)
    cal = Cal(load_holidays(os.path.join(a.screener, "extras", "tw_holidays.json")))
    if not cal.is_td(E): print(f"注意：{E} 不是交易日（依 tw_holidays.json），照樣判斷", file=sys.stderr)
    dsp = load_disposal(a.screener)
    names = load_names(os.path.join(a.screener, "stock_list.csv"))
    measures = load_measures(a.measures) if a.measures else {}
    lists = [x for p in a.list for x in read_list(p)]
    holdings = read_holdings(a.holdings) if a.holdings else []
    rows, sold = build(lists, holdings, E, dsp, names, measures, cal)
    cov = coverage(dsp, E, cal)
    srcs = dict(dsp["sha256"])
    for p in a.list + ([a.holdings] if a.holdings else []) + ([a.measures] if a.measures and os.path.exists(a.measures) else []): srcs[p] = sha256(p)
    res = {"meta": {"tool": "xq_scripts/site/disposal_alert.py", "generated_at": a.now or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds"),
                    "exec_date": E.isoformat(), "coverage": cov,
                    "sources_sha256": {os.path.relpath(k, os.path.join(HERE, "..", "..")): v for k, v in srcs.items()},
                    "rule": "處置中＝warnings_hist 處置記錄 start ≤ 執行日 ≤ end；撮合間隔／預收款券只依官方處置措施文字，沒有文字寫「需查證」。只提醒，不改選股與下單規則。"},
           "rows": rows, "sold_holdings": sold}
    res["summary"] = {"n_rows": len(rows), "n_in_disposal": sum(r["in_disposal"] for r in rows),
                      "in_disposal_codes": [r["code"] for r in rows if r["in_disposal"]],
                      "check_codes": [r["code"] for r in rows if r["status"].startswith("快照")],
                      "sold_in_disposal_codes": [r["code"] for r in sold if r["in_disposal"] or r["status"].startswith("快照")],
                      "data_complete": cov["complete"]}
    out = a.json_out or os.path.join(STATE_DIR, "orders", f"disposal_alert_{E.isoformat()}.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh: json.dump(res, fh, ensure_ascii=False, indent=1)
    print(render(res)); print(f"\n已寫：{out}")
    return res


if __name__ == "__main__":
    run()
