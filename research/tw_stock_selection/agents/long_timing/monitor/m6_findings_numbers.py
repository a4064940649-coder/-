# MON-24：D1——FINDINGS.txt 每個小數能否在 results.json（含 ×100、四捨五入 1～3 位、正負號）找到；找不到的列出來人工核
import json, re, math
AG = '/home/user/-/research/tw_stock_selection/agents/long_timing/'
r = json.load(open(AG + 'results.json')); F = open(AG + 'FINDINGS.txt').read()
vals = []
def walk(x):
    if isinstance(x, dict):
        for v in x.values(): walk(v)
    elif isinstance(x, list):
        for v in x: walk(v)
    elif isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        vals.append(float(x))
walk(r)
cand = set()
for v in vals:
    for m in (1, 100):
        for d in (0, 1, 2, 3):
            cand.add(round(abs(v * m), d))
nums = re.findall(r'(?<![\d.])(\d+\.\d+)(?![\d.])', F)
miss = []
for s in nums:
    x = float(s); d = len(s.split('.')[1])
    if round(x, d) not in cand:
        miss.append(s)
print('FINDINGS 小數個數', len(nums), '直接找不到', len(miss))
for s in sorted(set(miss), key=lambda z: F.find(z)):
    i = F.find(s); print(f'  {s:>8s} …{F[max(0, i - 50):i + 20].replace(chr(10), " ")}…')
