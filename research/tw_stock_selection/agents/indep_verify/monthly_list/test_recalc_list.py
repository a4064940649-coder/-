#!/usr/bin/env python3
"""recalc_list.py 的退出碼測試：拿 2026-12 真名單與改壞的副本去比。用法：python3 -I -B test_recalc_list.py（約 1 分鐘，只寫暫存檔）"""
import copy, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.abspath(os.path.join(HERE, "..", "..", "s18_live_list", "lists", "2026-12_strategy.json"))
H = ["--holdings", "3311,4938,2480,1802"]


def main():
    good = json.load(open(REAL, encoding="utf-8"))
    swap, fewer, empty = (copy.deepcopy(good) for _ in range(3))
    swap["top20"][0], swap["top20"][1] = swap["top20"][1], swap["top20"][0]
    fewer["plan"]["sells"].pop()
    empty["plan"].update(sells=[], keeps=[])
    cases = [("真名單＋持股", good, H, 0, "結論：全部相符"),
             ("真名單、沒給持股", good, [], 4, "結論：賣出未比對"),
             ("真名單、持股給空字串", good, ["--holdings", ""], 4, "結論：賣出未比對"),
             ("名次對調、沒給持股", swap, [], 3, "結論：不相符"),
             ("賣出少一檔＋持股", fewer, H, 3, "結論：不相符：賣出"),
             ("賣出少一檔、沒給持股", fewer, [], 4, "結論：賣出未比對"),
             ("持股漏填一檔", good, ["--holdings", "3311,4938,2480"], 3, "結論：不相符：賣出"),
             ("寫 none 但對方有賣出", good, ["--holdings", "none"], 3, "結論：不相符：賣出"),
             ("寫 none、對方也沒有賣出", empty, ["--holdings", "none"], 0, "結論：全部相符"),
             ("比對檔不存在", None, H, 2, "資料不足：比對檔讀不到")]
    fail = 0
    with tempfile.TemporaryDirectory() as t:
        for n, (name, j, args, code, text) in enumerate(cases):
            p = os.path.join(t, f"{n}.json")
            if j is not None:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(j, f, ensure_ascii=False)
            r = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "recalc_list.py"), "--month", "2026-12", *args, "--compare", p],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            ok = r.returncode == code and text in r.stdout and (code == 0 or "全部相符" not in r.stdout)
            fail += not ok
            print(("通過" if ok else "失敗") + f"：{name}；退出碼 {r.returncode}（應為 {code}）；{r.stdout.strip().splitlines()[-1][:110]}")
    print(f"{len(cases) - fail}／{len(cases)} 通過")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
