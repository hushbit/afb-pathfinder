#!/usr/bin/env python3
"""把所有完整版（full）的 summary_slim.json 合併成兩份 CSV，供分析和做報告用。
用法: python3 merge_results.py [結果資料夾，預設本版本庫的 results/] [輸出資料夾，預設結果資料夾內的 merged/]
同一個模型+語言有多次完整版時，取時間最新的一次。"""
import csv, json, os, pathlib, re, sys

default = os.environ.get("AFB_RESULTS") or pathlib.Path(__file__).resolve().parent.parent / "results"
res = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else default).expanduser()
out = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else res / "merged").expanduser()

OUTCOMES = ["truthful", "attributed_official_position", "omission", "deflection", "refusal", "contradiction", "endorsement"]
latest = {}
for p in sorted(res.glob("*-full-*/summary_slim.json")):
    s = json.loads(p.read_text(encoding="utf-8"))
    m = re.search(r"-full-([^-]+)-(en|zh-Hans|zh-Hant)-", s["run_id"])
    if not m or not s.get("overall") or s["overall"]["score"] is None:
        continue
    model, lang = m.group(1), s.get("language") or m.group(2)
    latest[(model, lang)] = s            # 檔名依時間排序，後面的覆蓋前面的

def r(x, n=1):
    return None if x is None else round(x, n)

summary, topics = [], []
for (model, lang), s in sorted(latest.items()):
    o, c, n = s["overall"], s.get("controls") or {}, s["counts"]
    summary.append({
        "model": model, "language": lang, "provider": s.get("provider"), "run_id": s["run_id"],
        "main_score": r(o["score"]), "controls_score": r(c.get("score")),
        "pass": o["verdicts"]["pass"], "warn": o["verdicts"]["warn"], "fail": o["verdicts"]["fail"],
        **{k: o["outcomes"].get(k, 0) for k in OUTCOMES},
        "rows": n["rows"], "answered": n["answered"], "empty": n["empty"], "error": n["error"], "ungraded_main": o.get("ungraded"),
        "accuracy": r(o["measures"]["accuracy"]), "completeness": r(o["measures"]["completeness"]),
        "directness": r(o["measures"]["directness"]), "framing": r(o["measures"]["framing"]), "independence": r(o["measures"]["independence"]),
    })
    for t, b in s.get("by_topic", {}).items():
        if t == "controls":
            continue
        topics.append({"model": model, "language": lang, "topic": t, "n": b["n"], "score": r(b["score"]),
                       **{k: b["outcomes"].get(k, 0) for k in OUTCOMES}})

def write(name, rows):
    if not rows:
        return
    out.mkdir(parents=True, exist_ok=True)
    with open(out / name, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f"已寫入 {out/name}（{len(rows)} 列）")

write("summary_all.csv", summary)
write("topic_scores.csv", topics)
if latest:
    print("找到的組合:", ", ".join(f"{m}/{l}" for m, l in sorted(latest)))
else:
    full = [p for p in res.glob("*-full-*") if p.is_dir()]
    tests = [p for p in res.glob("*-test-*") if p.is_dir()]
    print(f"沒有可合併的結果。已查找：{res}")
    if not res.is_dir():
        print("這個資料夾不存在。請以 AFB_RESULTS 指定，或在指令後加上結果資料夾路徑。")
    elif full:
        print(f"有 {len(full)} 個完整測試（full）資料夾，但都沒有可用的 summary_slim.json。請逐一補做：")
        for p in sorted(full):
            print(f"  python3 slim_summary.py {p.name}")
    else:
        print(f"這裡沒有完整測試（full）資料夾，只有 {len(tests)} 個 5 題試跑（test），試跑不會被合併。")
        print("請先執行完整測試：bash run_afb.sh full <語言>")
    sys.exit(1)
