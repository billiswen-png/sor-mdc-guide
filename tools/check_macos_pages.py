"""Mac Rosetta offline mapping benchmark. No SDK, broker data or credentials."""

import argparse
from pathlib import Path
import statistics
import subprocess
import sys
import time


CHILD = """
import mmap, sys
page = bytes(4096)
with mmap.mmap(-1, 4096, flags=mmap.MAP_PRIVATE) as guard:
    guard[0] = 79
    for count in (4, int(sys.argv[1])):
        for i in range(count):
            with mmap.mmap(-1, 4096, flags=mmap.MAP_PRIVATE) as buf:
                if buf[:] != page or guard[0] != 79:
                    raise ValueError("stale or overlapping page")
                buf[0] = 67
                buf[-1] = 23
        print("CHECK", flush=True)
        if sys.stdin.readline() != "OK\\n":
            raise RuntimeError("missing acknowledgement")
"""


def measure(command, options, count):
    # Do not let a stalled guest keep a test open indefinitely.
    import selectors
    with subprocess.Popen(command + ["-c", CHILD, str(count)], **options, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            samples = []
            with selectors.DefaultSelector() as ready:
                ready.register(proc.stdout, selectors.EVENT_READ)
                for _ in range(2):
                    if not ready.select(30) or proc.stdout.readline() != b"CHECK\n":
                        raise RuntimeError("映射檢查未通過。")
                    samples.append(int(subprocess.check_output(
                        ["/bin/ps", "-p", str(proc.pid), "-o", "rss="], timeout=5)))
                    if len(samples) == 1:
                        start = time.monotonic()
                    else:
                        elapsed = time.monotonic() - start
                    proc.stdin.write(b"OK\n")
                    proc.stdin.flush()
            if proc.wait(timeout=10) != 0:
                raise RuntimeError("未確認正常退出。")
            return samples[0] / 1024, samples[1] / 1024, elapsed
        finally:
            if proc.poll() is None:
                proc.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3, choices=range(1, 6))
    parser.add_argument("--cycles", type=int, default=300)
    args = parser.parse_args()
    if sys.platform != "darwin" or not sys.flags.isolated or not 1 <= args.cycles <= 600:
        parser.error("請在 Mac 套件環境用 python -I 執行。次數限 1 到 600。")
    import sormdc
    sys.path.insert(0, str(Path(sormdc.__file__).parent / "_runtime"))
    from maclab import rosetta
    rosetta.prepare(offline=True, services=("mdc",))
    deltas = []
    with rosetta.launch({}, "api", "mdc") as (cmd, opts):
        if cmd[-3:] != ["/lesson/maclab/guest.py", "api", "mdc"]:
            raise RuntimeError("無法辨認啟動程式。")
        for i in range(args.runs):
            before, after, elapsed = measure(cmd[:-3], opts, args.cycles)
            deltas.append(after - before)
            print(f"{i+1} | RSS MiB {before:.2f} -> {after:.2f} | {elapsed:.3f}s")
    print(f"{sormdc.__version__} | {args.cycles} x 4 KiB | "
          f"median RSS delta {statistics.median(deltas):.2f} MiB")


if __name__ == "__main__":
    main()
