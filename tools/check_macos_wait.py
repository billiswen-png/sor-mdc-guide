"""Mac wheel timing check. No credentials, SDK initialization or service requests."""

import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time


CHILD = """
import json, queue, threading, time
q = queue.Queue()
before = time.monotonic()
for i in range(15):
    try:
        q.get(timeout=.2)
        raise RuntimeError("unexpected item")
    except queue.Empty:
        pass
elapsed = time.monotonic() - before
event = threading.Event()
before = time.monotonic()
assert not event.wait(1)
event_delay = time.monotonic() - before
def notify():
    time.sleep(.05)
    event.set()
worker = threading.Thread(target=notify)
worker.start()
before = time.monotonic()
woke = event.wait(2)
notice = time.monotonic() - before
worker.join()
print(json.dumps([elapsed, event_delay, woke, notice]))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, choices=range(1, 11), default=3)
    opts = parser.parse_args()
    if sys.platform != "darwin" or not sys.flags.isolated:
        parser.error("請在 Mac 的套件虛擬環境執行 python -I tools/check_macos_wait.py。")
    from resource import RUSAGE_CHILDREN, getrusage
    import sormdc
    sys.path.insert(0, str(Path(sormdc.__file__).parent / "_runtime"))
    from maclab import rosetta

    def cpu():
        used = getrusage(RUSAGE_CHILDREN)
        return used.ru_utime + used.ru_stime

    checks, cpus = [], []
    rosetta.prepare(offline=True, services=("mdc",))
    with rosetta.launch({}, "api", "mdc") as (cmd, opts_env):
        if cmd[-3:] != ["/lesson/maclab/guest.py", "api", "mdc"]:
            raise RuntimeError("未確認執行檔，停止檢查。")
        for run in range(opts.runs):
            before, start = cpu(), time.monotonic()
            result = subprocess.run(cmd[:-3] + ["-c", CHILD], **opts_env,
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=True)
            elapsed, consumed = time.monotonic() - start, cpu() - before
            queued, waited, woke, notify = json.loads(result.stdout)
            checks.append(queued >= 2.98 and waited >= .98 and woke is True and notify < 1)
            cpus.append(consumed)
            print(f"{run + 1} | queue {queued:.3f}s | event {waited:.3f}s | wake {notify:.3f}s "
                  f"| wall {elapsed:.3f}s | cpu {consumed:.3f}s", flush=True)
    print(f"{sormdc.__version__} | checks {sum(checks)}/{len(checks)} | median cpu {statistics.median(cpus):.3f}s")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
