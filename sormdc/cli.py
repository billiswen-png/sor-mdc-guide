"""CLI 只向既有的唯讀入口傳遞參數，不建構 shell 指令。"""

import argparse
from importlib import import_module
from pathlib import Path
import platform
import sys

from live.common import Problem
from live.usage import LIMIT
from . import __version__
from .configure import setup, choose_context, image
from .profile import current

COMMANDS = {
    "lab": "lab.__main__", "review": "lab.review", "monitor": "lab.monitor",
    "reference": "reference.__main__", "usage": "live.usage", "bars": "bars.__main__",
    "paper": "paper.__main__", "study": "study.__main__", "reconcile": "reconcile.__main__",
    "taifex": "sormdc.taifex", "postclose": "sormdc.postclose",
    "night": "sormdc.night",
}
SERVICE = {("bars", "probe"): "mdc", ("bars", "history"): "mdc", ("bars", "follow"): "mdc",
           ("paper", "live"): "mdc", ("reconcile", "download"): "sor"}

INTRO = """安裝與檢查（電文 0 次）
  setup           設定官方 SDK，試載成功才啟用
  doctor          驗證 SDK、執行環境與連線物件
  usage           台北日期與本機用量
  taifex          下載期交所逐筆或讀取官方 ZIP，核對 300 根分 K

Python 程式可使用 import sormdc 和 sormdc.Client()
https://billiswen-png.github.io/sor-mdc-guide/pythonapi.html

唯讀服務（需要授權，登入及查詢計入每日用量）
  mdc             即時行情，僅驗證登入可加 --login-only
  sor             帳務查詢，請指定 --task 或使用 --login-only
  bars            歷史下載、即時更新、檢查或匯出分 K
  postclose       日盤收盤覆核，可接續期交所交叉驗證
  night           夜盤逐筆記錄、重連與跨日交叉核對
  reconcile       國外歷史沖銷下載與本機對帳
  paper           回測、回放、接收行情模擬成交
  study           參數研究與樣本外驗證

本機工具
  reference       API 索引，例 sormdc reference QHOIF --list
  lab / review / monitor   SDK 辨識、行情品質、資料核對

用 sormdc 子命令 --help 查詢選項。已設定的 SDK 和 context 由程式自動帶入。
https://billiswen-png.github.io/sor-mdc-guide/install.html"""


def parser():
    p = argparse.ArgumentParser(prog="sormdc", allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                description="SOR / MDC 教學工具　｜　" + __version__, epilog=INTRO)
    p.add_argument("--version", "-V", action="version", version="sormdc " + __version__)
    subs = p.add_subparsers(dest="mode", metavar="{setup,doctor,...}")
    install = subs.add_parser("setup", allow_abbrev=False, description="設定元件與離線試載。無須交易帳密。")
    install.add_argument("--downloads", type=path_arg, help="尋找官方 ZIP 的目錄，預設為家目錄的 Downloads")
    install.add_argument("--sdk", type=path_arg, help="Windows PySor ZIP 或已解壓的資料夾")
    install.add_argument("--mdc-sdk", type=path_arg, help="Mac MDC ZIP 或 lib64 目錄")
    install.add_argument("--sor-sdk", type=path_arg, help="Mac SorAPI ZIP 或 C++-64 目錄")
    install.add_argument("--context", help="本機 Docker context，預設沿用已驗證的設定或目前 context")
    install.add_argument("--offline", action="store_true", help="Mac 只使用已核對的快取或本機映像，不下載")
    services = install.add_mutually_exclusive_group()
    services.add_argument("--mdc-only", action="store_true", help="Mac 只配置 MDC")
    services.add_argument("--sor-only", action="store_true", help="Mac 只配置 SOR")
    doctor = subs.add_parser("doctor", allow_abbrev=False, description="確認檔案並試載，電文 0 次。")
    doctor.add_argument("--files-only", action="store_true", help="只核對設定與檔案，不啟動容器或載入元件")
    return p


def path_arg(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("路徑不可留白")
    return Path(value)


def invoke(module, label, args):
    before = sys.argv
    try:
        sys.argv = ["sormdc " + label, *args]
        return import_module(module).main()
    finally:
        sys.argv = before


def client(profile):
    return "live.__main__" if profile.system == "windows" else "maclab.__main__"


def probe(profile):
    print("試載", " + ".join(k.upper() for k in profile.services), "｜不登入、不送出查詢。", flush=True)
    if invoke(client(profile), "doctor", ["probe", *profile.args(profile.services)]):
        raise Problem("試載失敗。請確認元件版本、作業系統及架構，原有設定未更換。")


def doctor(files_only):
    print(f"sormdc {__version__} | Python {platform.python_version()} | {platform.system()} {platform.machine()}", flush=True)
    profile = current()
    files = profile.read()
    print("MATCH |", profile.system, "+".join(s.upper() for s in profile.services), len(files), "個檔案")
    if files_only:
        print("FILES OK | 僅核對檔案，尚未試載。")
        return 0
    if profile.system == "macos-rosetta":
        from maclab import rosetta
        rosetta.prepare(offline=True, services=profile.services)
        print("Apple Silicon | Rosetta + elfuse | Linux x86_64", flush=True)
    if profile.context:
        name, base = choose_context(profile.context)
        image(base, offline=True)
        print("Docker OK |", name, "linux/amd64")
    probe(profile)
    print(f"DOCTOR OK | 試載完成。登入及權限另行驗證。電文 0 次，每日上限 {LIMIT:,} 次。")
    return 0


def route(command, args):
    direct = command in ("mdc", "sor")
    service = command if direct else SERVICE.get((command, args[0] if args else ""))
    if not service:
        return invoke(COMMANDS[command], command, args)
    flags = ("--sdk", "--sor-sdk", "--mdc-sdk", "--context")
    if any(arg.startswith("--") and any(f.startswith(arg.split("=")[0]) for f in flags) for arg in args):
        raise Problem("SDK 與 context 由設定自動帶入。若要變更，請用 sormdc setup。")
    help_only = "--help" in args or "-h" in args
    if help_only:
        # 不依賴設定或 SDK 即可查說明。
        print("sormdc 已自動處理平台參數。請略過底層說明中的 --sdk、--mdc-sdk、--sor-sdk、--context。", flush=True)
        if direct:
            return invoke("live.__main__" if sys.platform == "win32" else "maclab.__main__",
                          command, ["--help"])
        return invoke(COMMANDS[command], command, [args[0], "--help"])
    profile = current()
    profile.read()
    extra = profile.args((service,))
    if direct:
        if command == "sor" and "--login-only" not in args and not any(
                k == "--task" or k.startswith("--task=") for k in args):
            raise Problem("請明確選擇一項帳務，例如 sormdc sor --task QINV，或加 --login-only。")
        return invoke(client(profile), command, [command, *args, *extra])
    return invoke(COMMANDS[command], command, [*args, *extra])


def run_cli(argv):
    try:
        if argv and argv[0] in (*COMMANDS, "mdc", "sor"):
            return route(argv[0], argv[1:])
        cli = parser()
        args = cli.parse_args(argv)
        if args.mode == "setup":
            return setup(args, probe)
        if args.mode == "doctor":
            return doctor(args.files_only)
        cli.print_help()
        return 0
    except Problem as exc:
        print("未完成 |", exc, file=sys.stderr)
    except (OSError, ValueError, RuntimeError) as exc:
        print("未完成 |", type(exc).__name__, "請檢查資料夾權限、版本和檔案完整性。", file=sys.stderr)
    except (EOFError, KeyboardInterrupt):
        print("已中止。")
        return 130
    return 2
