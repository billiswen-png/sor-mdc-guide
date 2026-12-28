"""研究紀錄、參數凍結和一次性的最終報告。這裡只讀寫本機檔案。"""

import csv
from dataclasses import fields
import hashlib
import json
from pathlib import Path

from live.common import Problem
from .design import Plan, prepare, source
from .research import ARMS, fit, verify
from .report import render


def digest(data):
    return hashlib.sha256(data).hexdigest()


def code_stamp():
    base = Path(__file__).resolve().parents[1]
    sources = ("paper/strategy.py", "paper/engine.py", "paper/risk.py", "paper/data.py",
               "bars/model.py", "study/design.py", "study/research.py", "study/files.py", "study/report.py",
               "study/template.html")
    return digest("\n".join((base / name).read_text(encoding="utf-8") for name in sources).encode())


def data_stamp(rows, plan):
    groups, _ = prepare(rows, plan)
    h = hashlib.sha256()
    for group in groups:
        for bar in group:
            h.update((str((bar.start, *map(int, bar.ohlcv()))) + "\n").encode())
    return h.hexdigest()


def write_csv(path, rows, header=None):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header or rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def save_detail(folder, detail):
    write_csv(folder / "trades.csv", detail["trades"],
              "fold arm candidate entry exit position entry_price exit_price gross fees tax net reason".split())
    write_csv(folder / "equity.csv", detail["marks"])


def dump(path, obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_bytes(text.encode("utf-8"))


def train(plan, data, folder):
    if folder.exists():
        raise Problem("輸出路徑已存在。請為新實驗取新名稱，保留所有嘗試紀錄。")
    symbol, rows = source(plan, data)
    report, detail = fit(symbol, rows, plan)
    report.update(input_kind="local" if data is not None else "synthetic",
                  data_sha256=data_stamp(rows, plan), code_sha256=code_stamp())
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    write_csv(folder / "parameters.csv", report["candidates"])
    write_csv(folder / "grid.csv", detail["grid"])
    periods = []
    for fold in report["folds"]:
        for arm in ARMS:
            periods.append(dict(fold=fold["name"], train_start=fold["train_span"]["start"],
                                train_end=fold["train_span"]["end"], test_start=fold["test_span"]["start"],
                                test_end=fold["test_span"]["end"], arm=arm, **fold["test"][arm]))
    write_csv(folder / "folds.csv", periods)
    write_csv(folder / "totals.csv", [dict(arm=k, **v) for k, v in report["totals"].items()])
    save_detail(folder, detail)
    dump(folder / "study.json", report)
    (folder / "report.html").write_text(render(report), encoding="utf-8")
    (folder / "study.sha256").write_text(digest((folder / "study.json").read_bytes()), encoding="ascii")
    return report


def final(folder, data):
    """既有工作目錄不可覆寫或另給參數。指紋只防止無意改動。"""
    target = folder / "final"
    if target.exists():
        raise Problem("這個實驗已開啟最終段。請直接讀 final/report.html，勿用同一段再次選參。")
    raw = (folder / "study.json").read_bytes()
    if digest(raw) != (folder / "study.sha256").read_text(encoding="ascii"):
        raise Problem("實驗紀錄已變動，未開啟最終段。")
    report = json.loads(raw)
    if report["code_sha256"] != code_stamp():
        raise Problem("評分程式或策略已變動，請使用實驗原版。")
    if (data is not None) != (report["input_kind"] == "local"):
        raise Problem("請沿用原始輸入來源。本機實驗需要 --data，內建示範不需要。")
    if set(report["plan"]) != {f.name for f in fields(Plan)}:
        raise Problem("計畫格式不符。")
    plan = Plan(**report["plan"])
    symbol, rows = source(plan, data)
    if symbol != report["symbol"] or data_stamp(rows, plan) != report["data_sha256"]:
        raise Problem("合約或已選區間資料已變動，未開啟最終段。請使用當時的檔案快照。")
    # 先以排他的目錄宣告開啟，以免兩個程序同時重算同一個最終樣本。
    target.mkdir(mode=0o700, exist_ok=False)
    test, detail = verify(symbol, rows, plan, report)
    dump(target / "final.json", dict(test_span=report["refit"]["test_span"], test=test,
                                     study_sha256=digest(raw)))
    write_csv(target / "scores.csv", [dict(arm=k, **v) for k, v in test.items()])
    save_detail(target, detail)
    (target / "report.html").write_text(render(report, test), encoding="utf-8")
    return test
