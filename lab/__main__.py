"""執行 python -m lab --help 查看操作方式。"""

from argparse import ArgumentParser
from pathlib import Path

from .sdk import inspect_zip


def main() -> int:
    parser = ArgumentParser(description="SOR / MDC 套件檢查")
    parser.add_argument("lesson", choices=["check-sdk"])
    parser.add_argument("zip", nargs="?", type=Path, help="僅供 check-sdk，比對一個原始 ZIP")
    args = parser.parse_args()
    if args.lesson == "check-sdk":
        if args.zip is None:
            parser.error("請指定 ZIP 路徑")
        code, text = inspect_zip(args.zip)
        print(text)
        return code


if __name__ == "__main__":
    raise SystemExit(main())
