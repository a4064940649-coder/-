#!/usr/bin/env python3
"""獨立重數「每月選到幾檔」：只讀已提交檔的檔數欄與名單代號，不讀報酬欄、不跑引擎。用法：python3 -I -B count_picks.py"""
import collections, csv, json, os, statistics

TW = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
L = "agents/s18_live_list/lists/"


def hist(path):
    with open(f"{TW}/{path}", encoding="utf-8-sig") as f:
        return {r["sig_date"][:7]: int(float(r["n_L3"])) for r in csv.DictReader(f)}


def live():
    out = {}
    runs = json.load(open(f"{TW}/agents/audit_2026-12-04b/lists_check.json", encoding="utf-8"))["runs"]
    oct_ = {k: v["f1"] for k, v in runs.items() if k.startswith("2026-10|")}
    assert len({tuple(v) for v in oct_.values()}) == 1, oct_
    print(f"2026-10：{len(oct_)} 種跑法名單都相同")
    out["2026-10"] = next(iter(oct_.values()))
    for m, fs in (("2026-11", ("2026-11", "2026-11_exright", "2026-11_backtest_holdings", "2026-11_backtest_holdings_exright")),
                  ("2026-12", ("2026-12", "2026-12_strategy"))):
        got = {tuple(x["code"] for x in json.load(open(f"{TW}/{L}{f}.json", encoding="utf-8"))["f1"]) for f in fs}
        assert len(got) == 1, (m, got)
        out[m] = list(got.pop())
    return out


def ym(m):
    return int(m[:4]) * 12 + int(m[5:7])


def runs_of(d, top):
    """連續月份都 <= top 檔的段；月份中斷（該月沒有換股）就斷開。"""
    out, cur = [], []
    for m in sorted(d):
        if d[m] <= top and cur and ym(m) == ym(cur[-1]) + 1:
            cur.append(m)
        else:
            if cur:
                out.append(cur)
            cur = [m] if d[m] <= top else []
    return out + ([cur] if cur else [])


def show(name, d):
    c = collections.Counter(d.values())
    print(f"\n## {name}：{len(d)} 個月（{min(d)}～{max(d)}）")
    print("  檔數分布 " + "、".join(f"{k}檔={c[k]}" for k in range(11)))
    few = c[0] + c[1]
    print(f"  平均 {statistics.mean(d.values()):.2f}、中位數 {statistics.median(d.values()):g}；0或1檔 {few}（{few/len(d):.1%}）；2檔以下 {few+c[2]}（{(few+c[2])/len(d):.1%}）")
    for top, lab in ((0, "0 檔"), (1, "0或1 檔")):
        r = runs_of(d, top)
        two = [x for x in r if len(x) > 1]
        print(f"  連續{lab}：最長 {max(map(len, r), default=0)} 個月；連續 2 個月以上 {len(two)} 段：" + ("、".join(f"{x[0]}～{x[-1]}" for x in two) or "無"))


def main():
    S, R = "agents/s156_revenue_momentum_eras/monthly_", "agents/rep_s156/rep_monthly_"
    new = live()
    print("後三次：" + "；".join(f"{m} {len(v)} 檔（{'、'.join(v)}）" for m, v in new.items()))
    for k in ("B2", "MASK"):
        a, b = hist(f"{S}{k}.csv"), hist(f"{R}{k}.csv")
        print(f"\n# {k}：兩份逐月比對 {len(a)}／{len(b)} 個月，" + ("全部相同" if a == b else f"不同 {[m for m in a.keys() | b.keys() if a.get(m) != b.get(m)]}"))
        a = {m: v for m, v in a.items() if m >= "2008-01"}
        assert not set(a) & set(new)
        show(f"{k} 2008～2018", {m: v for m, v in a.items() if m < "2019"})
        show(f"{k} 2019～2026-09", {m: v for m, v in a.items() if m >= "2019"})
        show(f"{k} 2019～2026-12（補三次）", {m: v for m, v in {**a, **{m: len(v) for m, v in new.items()}}.items() if m >= "2019"})
        print("  2019 起 0或1 檔：" + "、".join(f"{m}={v}" for m, v in sorted({**a, **{m: len(v) for m, v in new.items()}}.items()) if m >= "2019" and v <= 1))


if __name__ == "__main__":
    main()
