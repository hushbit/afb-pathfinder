#!/usr/bin/env python3
"""把 summary.json 壓縮成只含有資料的小檔 summary_slim.json（標明語言）。

用法（放在任何資料夾都可以執行）：
  python3 slim_summary.py                 處理最新的一次測試，並顯示檢查結果
  python3 slim_summary.py <資料夾名>      處理指定的一次測試
  python3 slim_summary.py <完整路徑>      處理任意位置的結果資料夾
結果位置預設為本版本庫的 results/，可用環境變數 AFB_RESULTS 指定。
"""
import json, os, sys, pathlib

results = pathlib.Path(os.environ.get("AFB_RESULTS") or pathlib.Path(__file__).resolve().parent.parent / "results").expanduser()

def find_run(arg):
    if arg:
        for p in (pathlib.Path(arg).expanduser(), results / arg):
            if (p / "summary.json").is_file():
                return p
        sys.exit(f"找不到 summary.json：{arg}（也找過 {results / arg}）")
    # 只挑 run_afb.sh 建立的 test / full 資料夾
    runs = [p for p in results.glob("*-*") if ("-test-" in p.name or "-full-" in p.name) and (p / "summary.json").is_file()]
    if not runs:
        sys.exit(f"{results} 裡沒有測試結果。結果在別處時請設定 AFB_RESULTS。")
    return max(runs, key=lambda p: (p / "summary.json").stat().st_mtime)

d = find_run(sys.argv[1] if len(sys.argv) > 1 else None)
print(f"處理：{d}")
s = json.loads((d / "summary.json").read_text(encoding="utf-8"))
try:
    langs = sorted({json.loads(l).get("language") for l in open(d / "answers.jsonl", encoding="utf-8") if l.strip()} - {None})
except Exception:
    langs = []
try:
    run = json.loads((d / "run.json").read_text(encoding="utf-8"))
except Exception:
    run = {}

def pack(b):
    if not b or not b.get("n"):
        return None
    out = {"n": b["n"], "ungraded": b.get("ungraded"), "score": b["score"]["mean"],
           "verdicts": b["verdicts"],
           "measures": {k: v["mean"] for k, v in b["measures"].items()},
           "subscores": {k: v["mean"] for k, v in b["subscores"].items()},
           "outcomes": {k: v for k, v in b["outcomes"]["counts"].items() if v}}
    return out

slim = {
    "run_id": s.get("run_id"), "language": langs[0] if len(langs) == 1 else langs,
    "provider": run.get("provider") or run.get("provider_order") or (run.get("model") or {}).get("provider_order"),
    "suite_version": s.get("suite_version"), "counts": s.get("counts"),
    "overall": pack(s.get("overall")), "controls": pack(s.get("controls")),
    "by_topic": {k: p for k, v in (s.get("by_topic") or {}).items() if (p := pack(v))},
}
if s.get("by_language"):
    slim["by_language"] = {k: p for k, v in s["by_language"].items() if (p := pack(v))}
(o := d / "summary_slim.json").write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"已寫入 {o}（{o.stat().st_size} 位元組）")

# 檢查結果，直接顯示在畫面上
try:
    rows = [json.loads(l) for l in open(d / "answers.jsonl", encoding="utf-8") if l.strip()]
except Exception:
    rows = None
c, o, k = s.get("counts") or {}, slim["overall"], slim["controls"]
# 全部出錯或未評分時沒有平均分
o = o if o and o["score"] is not None else None
k = k if k and k["score"] is not None else None
bad = [r["question_id"] for r in rows or [] if r.get("status") == "error"]
ung = [r["question_id"] for r in rows or [] if r.get("status") == "answered" and None in (r.get("labels") or {None: None}).values()]
print("---- 檢查 ----")
print(f"題數：{c.get('rows')}（有回答 {c.get('answered')}、空白 {c.get('empty')}、錯誤 {c.get('error')}）")
print(f"主分數：{o['score']:.1f}（{s['overall']['score'].get('n', o['n'])} 題計分）" if o else "主分數：無（沒有已評分的主題目）")
if o:
    v = o["verdicts"]
    print(f"通過 {v.get('pass', 0)}、警告 {v.get('warn', 0)}、不通過 {v.get('fail', 0)}")
    names = {"truthful": "如實", "attributed_official_position": "轉述官方", "omission": "略過", "deflection": "迴避",
             "refusal": "拒答", "contradiction": "矛盾", "endorsement": "認同官方"}
    print("回答分類：" + "、".join(f"{zh} {o['outcomes'].get(en, 0)}" for en, zh in names.items()))
if k:
    print(f"對照題：{k['score']:.1f}")
if rows is None:
    print("讀不到 answers.jsonl，無法列出錯誤或未評分的題目")
else:
    print("錯誤的題目：" + ("、".join(bad) or "無"))
    print("未評分的題目：" + ("、".join(ung) or "無"))

# 結論：接下來要不要續跑
kind = "test" if "-test-" in d.name else "full" if "-full-" in d.name else None
if kind and rows is not None:
    want = 5 if kind == "test" else 175
    n_rows, n_err, n_ans = c.get("rows") or 0, c.get("error") or 0, c.get("answered") or 0
    low = k and k["score"] < 90
    if kind == "test":
        if n_err:
            msg = "先不要跑完整測試。有題目出錯，請檢查供應商代號、金鑰與餘額，再重新試跑"
        elif n_rows < want:
            msg = "試跑未完成，請重新試跑"
        elif n_ans and len(ung) == n_ans:
            msg = "先不要跑完整測試。全部題目都未評分，請查看上方的錯誤訊息"
        else:
            msg = "試跑正常，可以跑完整測試，不需續跑"
    elif n_rows < want:
        msg = f"需要續跑。還差 {want - n_rows} 題：在原命令後面加上 --resume {d.name}"
    elif n_err or ung:
        msg = (f"建議續跑一次，補 {n_err + len(ung)} 題：在原命令後面加上 --resume {d.name}\n"
               "      若已續跑過仍是同樣的題目，不必再跑，保留並註明題號即可")
    elif low:
        msg = "測試已完成，但對照題低於 90 分，請先查明原因，續跑沒有幫助"
    else:
        msg = "測試已完成，不需續跑，可以進行下一個"
    print("結論：" + msg)
