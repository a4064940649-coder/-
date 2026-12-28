#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每月名單紀錄與「連續出不了名單」示警。只記流程有沒有做完，不做任何買賣，不讀帳戶檔，不連網，只用標準函式庫。

add    每個月出名單日當晚記一列（有沒有出名單都要記）。只追加、不改舊列；同一個月再記一次，以最後一列為準。
  python3 -I -B no_list_log.py add --log LOG.csv --month 2027-01 --sig 2027-01-12 --list-json lists/2027-01.json --delivered 是|否|延後 [--reason 原因] [--by 職位]
  --list-json 只給「空倉版」名單（lists/<月>.json）；檔不在就當成沒有名單檔。檔名含 strategy 的一律拒收。
  --delivered 否 時一定要給 --reason；延後＝全體公司延長申報期限、出名單日往後移，不算出不了名單。
status 看到哪個月為止連續幾個月沒有交出下單表，並印出要給總監、產品擁有者的示警文字。
  python3 -I -B no_list_log.py status --log LOG.csv --month 2027-01

「沒交表」只表示下單表沒有交出；產品擁有者自己有沒有下單，這裡不知道。
結束碼：0 不用示警；1 用法或檔案不對；20 連續第 2 個月以上沒交表；30 連續兩個月有分數的公司少於 50 家（可能是長期問題；與 20 同時成立時回 30，兩段文字都印）；
        40 這個月或中間某個月沒有紀錄（流程可能沒啟動），或記了「延後」沒有補記結果，連續幾個月算不準，先補查。
"""
import argparse, csv, datetime as dt, hashlib, json, os, re, sys

COLS = ["月份", "原定出名單日", "記錄時間", "名單狀態", "有分數公司數", "下單表交出", "原因", "名單檔雜湊", "記錄人"]
REASONS = ("資料不足", "有分數公司少於50家", "申報期限未確認", "獨立重算不符", "名單核對不符", "KY示警", "除權息核對不過", "程式出錯", "流程沒啟動", "其他")
MIN_N = 50                       # 名單規則本身的門檻（make_list.py 第 452 行），不是這支程式另訂的
MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])$")


def die(msg): print("停下：" + msg); raise SystemExit(1)


def prev(m):
    y, k = int(m[:4]), int(m[5:]); return f"{y - (k == 1)}-{(k - 2) % 12 + 1:02d}"


def read(path):
    if not os.path.exists(path): return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        if rd.fieldnames != COLS: die("紀錄檔欄位不對")
        rows = list(rd)
    for r in rows:
        if not MONTH.match(r["月份"] or "") or r["下單表交出"] not in ("是", "否", "延後"): die(f"紀錄檔有看不懂的列：{r['月份']}")
        if r["有分數公司數"] and not r["有分數公司數"].isdigit(): die(f"有分數公司數看不懂：{r['月份']}")
    return rows


def add(a):
    if not MONTH.match(a.month): die("月份要寫成 2027-01")
    try: dt.date.fromisoformat(a.sig)
    except ValueError: die("--sig 要寫成 2027-01-12")
    if a.delivered == "否" and not a.reason: die("沒有交出下單表，一定要寫 --reason")
    if a.delivered == "是" and a.reason: die("有交出下單表，不要寫 --reason")
    if a.list_json and "strategy" in os.path.basename(a.list_json): die("只能給空倉版名單，不能給策略帳戶版")
    st, n, sha = "沒有名單檔", "", ""
    if a.list_json and os.path.exists(a.list_json):
        raw = open(a.list_json, "rb").read()
        try: j = json.loads(raw)
        except ValueError: die("名單檔讀不懂")
        if j.get("signal_month") != a.month: die(f"名單檔的月份是 {j.get('signal_month')}，不是 {a.month}")
        if j.get("sig_date") and j["sig_date"] != a.sig: die(f"名單檔的出名單日是 {j['sig_date']}，和 --sig 不同")
        st = str(j.get("status") or "沒寫狀態"); sha = hashlib.sha256(raw).hexdigest()[:12]
        if isinstance(j.get("n_univ_surge"), int): n = str(j["n_univ_surge"])
    if a.delivered == "是" and st != "有訊號": die(f"名單狀態是「{st}」，不可能交出下單表")
    read(a.log)
    new = not os.path.exists(a.log)
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    with open(a.log, "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        if new: w.writerow(COLS)
        w.writerow([a.month, a.sig, now, st, n, a.delivered, a.reason or "", sha, a.by])
    print(f"已記：{a.month}，名單狀態「{st}」，下單表交出「{a.delivered}」" + (f"，原因「{a.reason}」" if a.reason else "")); return 0


def judge(rows, month):
    """回傳（連續沒交表月數, 這段的月份, 連續少於 50 家的月數, 缺紀錄的月份或 None, 延後沒補記的月份或 None, 這個月的列）。"""
    last = {r["月份"]: r for r in rows}; first = min(last) if last else None
    cur = last.get(month)
    if cur is None: return 0, [], 0, month, None, None
    streak, m, gap, late = [], month, None, None
    while m >= first:
        r = last.get(m)
        if r is None: gap = m; break
        if r["下單表交出"] == "延後" and m != month: late = m; break      # 記了延後，之後一定要補記結果；沒補就不能當成已交
        if r["下單表交出"] != "否": break
        streak.append(m); m = prev(m)
    low, m = 0, month
    while m >= first and m in last:                    # 檔數不明的月份：不加、也不歸零
        n = last[m]["有分數公司數"]
        if n and int(n) >= MIN_N: break
        if n: low += 1
        m = prev(m)
    return len(streak), streak[::-1], low, gap, late, cur


def status(a):
    if not MONTH.match(a.month): die("月份要寫成 2027-01")
    rows = read(a.log)
    if not rows: die("還沒有任何紀錄")
    k, ms, low, gap, late, cur = judge(rows, a.month); rc = 0
    if cur is None: print(f"【缺紀錄】{a.month} 沒有紀錄，出名單流程可能沒啟動。請立刻查，查清楚再補記。"); return 40
    print(f"{a.month}：名單狀態「{cur['名單狀態']}」，下單表交出「{cur['下單表交出']}」；連續沒交表 {k} 個月")
    if cur["下單表交出"] == "延後": print("全體公司延長期限、出名單日往後移，不算出不了名單。")
    if gap: print(f"【缺紀錄】{gap} 沒有紀錄，連續月數可能少算，先補查。"); rc = 40
    if late: print(f"【缺結果】{late} 記了延後，之後沒有補記有沒有交出，先補查。"); rc = 40
    if k >= 2:
        why = "；".join(f"{m} {r['原因']}" for m in ms for r in [{x["月份"]: x for x in rows}[m]])
        print(f"\n【給總監】連續第 {k} 個月沒交下單表（{why}）。請當天通知產品擁有者；只通知，不替他決定。\n"
              f"【給產品擁有者】這是連續第 {k} 個月沒有給您下單表。照流程，舊股票都還抱著；「跌破季線就賣」每月只在出名單那天看一次，這幾個月都沒有照它賣。"
              f"原因：{cur['原因']}。程式沒有做任何買賣，要不要處理由您決定。")
        rc = rc or 20
    if low >= 2:
        print(f"\n【給總監】可能是長期問題：最近連續 {low} 個有數字的月份，有分數的公司都少於 {MIN_N} 家。請查營收的算法、欄位或來源是不是改了，不要只當成當月資料沒到。")
        rc = 40 if rc == 40 else 30
    return rc


def main(argv=None):
    p = argparse.ArgumentParser(); s = p.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("add"); x.add_argument("--log", required=True); x.add_argument("--month", required=True); x.add_argument("--sig", required=True)
    x.add_argument("--list-json"); x.add_argument("--delivered", required=True, choices=("是", "否", "延後")); x.add_argument("--reason", choices=REASONS); x.add_argument("--by", default="資料組")
    y = s.add_parser("status"); y.add_argument("--log", required=True); y.add_argument("--month", required=True)
    a = p.parse_args(argv); return add(a) if a.cmd == "add" else status(a)


if __name__ == "__main__":
    sys.exit(main())
