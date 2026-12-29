"""Measure two hops of the installed sormdc transport without loading the SDK."""

import argparse
import json
from pathlib import Path
import statistics
import sys
import time

from sormdc.channel import Channel


def process(role):
    return [sys.executable, "-I", "-B", "-u", str(Path(__file__).resolve()), "--role", role]


def worker(role):
    child = Channel(process("end")) if role == "relay" else None
    try:
        for line in sys.stdin.buffer:
            request = json.loads(line)
            reply = child.ask(request) if child else []
            print(json.dumps([None, reply], separators=(",", ":")), flush=True)
    finally:
        if child:
            child.close()


def measure():
    channel = Channel(process("relay"))
    costs = []
    try:
        packet = ["poll", {}, "-"]
        for i in range(5100):
            start = time.perf_counter_ns()
            if channel.ask(packet) != []:
                raise RuntimeError("通訊檢查失敗。")
            if i >= 100:
                costs.append((time.perf_counter_ns() - start) / 1000)
        costs.sort()
        return costs[2499], costs[4749], costs[4949]
    finally:
        channel.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=("relay", "end"), help=argparse.SUPPRESS)
    opts = parser.parse_args()
    if opts.role:
        return worker(opts.role)
    if not sys.flags.isolated:
        parser.error("請用已安裝 sormdc 的環境執行 python -I tools/check_pipe.py。")
    from sormdc import __version__
    results = [measure() for _ in range(5)]
    print(__version__, "| 5 x 5000 | round trip (us) | median per percentile")
    for label, samples in zip(("P50", "P95", "P99"), zip(*results)):
        print(label, f"{statistics.median(samples):.3f}")


if __name__ == "__main__":
    main()
