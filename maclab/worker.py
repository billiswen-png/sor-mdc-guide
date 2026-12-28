"""容器內的進入點。必須由 maclab 啟動，容器內沒有原始 ZIP。"""

import ctypes
import getpass
import os
from pathlib import Path
import platform
import re
import sys
import warnings

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from live.common import Problem
from live.foreign import Filters
from live.worker import operate
from live.usage import assign
from maclab.abi import check_layout, ledger_api, market_api
from maclab.sdk import MDC, SOR, SOR_NAMES, validate


def private_console():
    """Python 保留終端機。第三方程式庫直接寫到標準輸出的除錯內容不轉傳。"""
    sys.stdout = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    sys.stderr = os.fdopen(os.dup(2), "w", encoding="utf-8", buffering=1)
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)


def application():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Problem("只接受本機互動輸入。")
    print("請依券商核定的 SOR 應用識別輸入，若不確定請按 Ctrl+C。")
    fields = []
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        for label in ("應用程式名稱 AppName", "應用版本 AppVersion", "系統代碼 SysId"):
            value = getpass.getpass("SOR " + label + "（不回顯） ").strip()
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", value):
                raise Problem("應用識別格式不符，請依券商說明核對。")
            fields.append(value.encode("ascii"))
    return tuple(fields)


def load(folder, mode):
    mdc = sor = None
    use_mdc = mode in ("mdc", "both") or (mode == "probe" and (folder / MDC).exists())
    use_sor = mode in ("sor", "both") or (mode == "probe" and (folder / SOR).exists())
    for name in ([MDC] if use_mdc else []) + (list(SOR_NAMES) if use_sor else []):
        validate(name, (folder / name).read_bytes())
    if use_mdc:
        mdc = market_api(ctypes.CDLL(str(folder / MDC)))
        mdc["linux_version"] = b"0.9.14.10"
    if use_sor:
        sor = ledger_api(ctypes.CDLL(str(folder / SOR)))
        sor["application"] = application
    return mdc, sor


def main(*, prompt=None):
    if (not sys.flags.isolated or len(sys.argv) != 12 or platform.system() != "Linux"
            or platform.machine() != "x86_64" or sys.version_info[:2] != (3, 13)):
        print("請用 python3 -m maclab prepare 確認 Linux amd64 和 Python 3.13。")
        return 2
    _, mode, seconds, task, login_only, show, root, gap, ticket, *fields = sys.argv
    try:
        check_layout()
        print("Linux x86_64 | Python", platform.python_version(), "| ABI OK", flush=True)
        if mode == "doctor":
            return 0
        private_console()
        mdc, sor = load(Path("/lesson/sdk"), mode)
        if prompt is not None and mode in ("mdc", "sor"):
            module = sor if mode == "sor" else mdc
            module["prompt"] = prompt
            if sor is not None:
                sor["application"] = lambda: prompt("app")
        assign(ticket, mdc, sor)
        return operate(mdc, sor, mode, int(seconds), task, login_only == "1",
                       show == "1", root.encode("ascii"), int(gap), Filters(*fields),
                       diagnose=show == "diagnose")
    except Problem as error:
        print(error)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("使用者已中止。")
        return 130
    except (OSError, AttributeError):
        print("無法載入 Linux 元件或必要函式，請重新核對版本與架構。")
        return 2
    except Exception as error:
        print(f"執行中止，錯誤類別 {type(error).__name__}。")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
