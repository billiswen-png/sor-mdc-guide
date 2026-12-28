"""執行 python -m lab --help 查看操作方式。"""

from argparse import ArgumentParser
from pathlib import Path

from .scenarios import TRACKS
from .sdk import inspect_zip


def main() -> int:
    parser = ArgumentParser(description="SOR / MDC 離線實驗室")
    parser.add_argument("lesson", choices=["all", *TRACKS, "check-sdk"], nargs="?", default="all")
    parser.add_argument("zip", nargs="?", type=Path, help="僅供 check-sdk，比對一個原始 ZIP")
    args = parser.parse_args()
    if args.lesson == "check-sdk":
        if args.zip is None:
            parser.error("請指定 ZIP 路徑")
        code, text = inspect_zip(args.zip)
        print(text)
        return code
    if args.zip is not None:
        parser.error("只有 check-sdk 接受 ZIP 路徑")
    print("OFFLINE | SIMULATED | 僅合成資料")
    for name, run in TRACKS.items():
        if args.lesson in ("all", name):
            for i, (state, note) in enumerate(run(), start=1):
                print(f"[{name} {i:02}] {state}  {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
