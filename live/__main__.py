"""執行 python -m live --help。隔離 DLL 工作目錄，待子程序結束再清理。"""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from .common import Problem
from .foreign import add_options, check_options, display_mode
from .sdk import require_windows, verified_files
from .usage import reserve


def options():
    p = argparse.ArgumentParser(description="永豐期貨 PySor 唯讀教學，帳密僅能在互動提示輸入。")
    p.add_argument("mode", choices=("check", "probe", "mdc", "sor", "both"),
                   help="檢查檔案、載入測試、行情、帳務或依序執行兩者")
    p.add_argument("--sdk", type=Path, required=True, help="PySor 原始 ZIP 或含兩份 ApiC 的資料夾")
    p.add_argument("--login-only", action="store_true", help="登入成功後即離開")
    p.add_argument("--seconds", type=int, default=30, help="訂閱觀察秒數，5 至 300")
    p.add_argument("--root", default="TXF", help="TAIFEX 商品根，例如 TXF、MXF")
    p.add_argument("--gap", type=int, default=3, help="前一筆回覆到下一次查詢的秒數，3 至 300")
    add_options(p)
    p.add_argument("--show-values", action="store_true", help="僅在私人終端機顯示行情與帳務值")
    a = p.parse_args()
    check_options(p, a)
    if not 5 <= a.seconds <= 300:
        p.error("--seconds 需在 5 至 300 之間")
    if not re.fullmatch("[A-Z0-9]{1,12}", a.root) or not 3 <= a.gap <= 300:
        p.error("商品根僅能使用大寫英文與數字，查詢間隔需在 3 至 300 秒之間")
    if a.mode in {"check", "probe"} and (a.login_only or a.show_values):
        p.error("檢查模式不接受登入或顯示選項")
    return a


def main():
    args = options()
    try:
        files = verified_files(args.sdk)
        print("MATCH PySor | 7 個必要檔案符合教材版本。", flush=True)
        if args.mode == "check":
            print("只完成檔案核對，沒有載入 DLL 或登入。")
            return 0
        require_windows()
        worker = Path(__file__).with_name("worker.py").resolve()
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(worker),
               args.mode, str(args.seconds), args.task, str(int(args.login_only)),
               display_mode(args), args.root, str(args.gap)]
        with tempfile.TemporaryDirectory(prefix="sor-mdc-") as folder:
            for name, content in files.items():
                (Path(folder) / name).write_bytes(content)
            cmd.append(reserve(args.mode, args.task, args.login_only))
            cmd.extend(args.filters.argv())
            result = subprocess.run(cmd, cwd=folder, check=False)
        if result.returncode not in (0, 1, 2, 3, 130):
            print("SDK 子程序異常結束，請檢查 Windows 元件及版本。")
            return 2
        return result.returncode
    except Problem as error:
        print(error)
        return 2
    except OSError:
        print("無法讀取元件、啟動子程序或清理暫存目錄。請檢查路徑與權限。")
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
