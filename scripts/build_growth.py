"""WHO 아동 성장 표준(질병관리청 2017 성장도표가 3세 미만에 그대로 채택) LMS 표를 json으로."""
import json, sys, openpyxl
src = sys.argv[1]; out = sys.argv[2]
def rows(name):
    ws = openpyxl.load_workbook(f"{src}/{name}").active
    it = ws.iter_rows(values_only=True); head = [str(h).strip() for h in next(it)]
    i = {h: n for n, h in enumerate(head)}
    return {int(r[i["Month"]]): [r[i["L"]], r[i["M"]], r[i["S"]]] for r in it if r[0] is not None}
data = {"source": "WHO Child Growth Standards (질병관리청 「2017 소아청소년 성장도표」 3세 미만 채택)", "months": [0, 35]}
for sex, key in (("boys", "M"), ("girls", "F")):
    w = rows(f"wfa_{sex}_0-to-5-years_zscores.xlsx")
    h = rows(f"lhfa_{sex}_0-to-2-years_zscores.xlsx"); h.update({m: v for m, v in rows(f"lhfa_{sex}_2-to-5-years_zscores.xlsx").items() if m >= 24})
    data[f"weight_{key}"] = [w[m] for m in range(36)]
    data[f"height_{key}"] = [h[m] for m in range(36)]
json.dump(data, open(out, "w"), ensure_ascii=False)
print("ok", out)
