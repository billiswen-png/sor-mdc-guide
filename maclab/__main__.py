"""執行 python3 -m maclab --help。"""

import argparse
from getpass import GetPassWarning
from pathlib import Path
import re
import sys

from live.common import Problem
from live.foreign import add_options, check_options
from .container import run
from .sdk import libraries


def options(argv=None):
    p = argparse.ArgumentParser(description="Mac 版 SOR 與 MDC 唯讀課程，使用官方 Linux amd64 SDK。")
    p.add_argument("mode", choices=("prepare", "doctor", "check", "probe", "mdc", "sor", "both"))
    p.add_argument("--context", help="本機 Docker context，省略時使用目前選取的環境")
    p.add_argument("--mdc-sdk", type=Path, help="MDC報價1151109 原始 ZIP 或 Linux lib64 資料夾")
    p.add_argument("--sor-sdk", type=Path, help="SorAPI-20231208 原始 ZIP 或 Linux C++-64 資料夾")
    p.add_argument("--login-only", action="store_true", help="登入確認後即斷線")
    p.add_argument("--root", default="TXF", help="TAIFEX 商品根，預設 TXF")
    p.add_argument("--seconds", type=int, default=30, help="行情觀察秒數，5 到 300")
    add_options(p)
    p.add_argument("--gap", type=int, default=3, help="前一筆回覆至下次查詢秒數，3 到 300")
    p.add_argument("--show-values", action="store_true", help="在私人終端機顯示數值")
    a = p.parse_args(argv)
    check_options(p, a)
    if a.mode in ("prepare", "doctor") and (a.sor_sdk or a.mdc_sdk):
        p.error("prepare 和 doctor 不需要 SDK")
    if a.mode in ("check", "probe") and not (a.sor_sdk or a.mdc_sdk):
        p.error("請指定 --mdc-sdk 或 --sor-sdk，亦可同時指定兩者")
    if (a.mode in ("mdc", "both") and not a.mdc_sdk) or (a.mode in ("sor", "both") and not a.sor_sdk):
        p.error("mdc 需要 --mdc-sdk，sor 需要 --sor-sdk，both 需要兩者")
    if (a.mode == "mdc" and a.sor_sdk) or (a.mode == "sor" and a.mdc_sdk):
        p.error("請只指定本次要使用的 SDK")
    if a.mode not in ("mdc", "sor", "both") and (a.login_only or a.show_values):
        p.error("環境檢查不能登入或顯示行情與帳務")
    if not re.fullmatch("[A-Z0-9]{1,12}", a.root) or not 5 <= a.seconds <= 300 or not 3 <= a.gap <= 300:
        p.error("請核對商品根、秒數與查詢間隔")
    return a


def main():
    args = options()
    try:
        files = libraries(args.mdc_sdk, args.sor_sdk)
        if files:
            print("MATCH Linux x86_64 |", len(files), "個必要檔案符合教材版本。", flush=True)
        if args.mode == "check":
            print("只完成檔案核對，未啟動容器或登入。")
            return 0
        from . import rosetta
        if rosetta.HELPER_HASH:
            return rosetta.run(args, files)
        return run(args, files)
    except Problem as error:
        print(error)
    except (OSError, GetPassWarning):
        print("無法讀取必要檔案或安全輸入，請檢查路徑、權限與終端機。")
    except (KeyboardInterrupt, EOFError):
        print("使用者已中止。")
        return 130
    return 2


if __name__ == "__main__":
    sys.exit(main())
