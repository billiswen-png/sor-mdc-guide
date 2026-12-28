"""由 python -m live 在暫存目錄啟動，沒有登入預設值。"""

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from live.common import Problem
from live.foreign import FOREIGN, Filters
from live.mdc import Market
from live.sdk import bindings
from live.sor import Ledger
from live.usage import assign


def operate(mdc, sor, mode, seconds, task, login_only, show, root, gap, filters=Filters(), *, diagnose=False):
    if diagnose and (show or login_only or task not in FOREIGN):
        raise Problem("診斷模式只能執行遮蔽數值的國外單項查詢。")
    if task in FOREIGN and mode != "sor":
        raise Problem("國外帳務只能由 sor 模式執行。")
    filters.validate(task, login_only)
    if mode == "probe":
        if mdc is None and sor is None:
            raise Problem("請提供至少一種元件。")
        if mdc is not None:
            with Market(mdc, root).session():
                print("MDC handle OK")
        if sor is not None:
            with Ledger(sor).session():
                print("SOR client OK")
        count = "兩個" if mdc is not None and sor is not None else "一個"
        print(f"PROBE OK | 已建立及釋放{count}元件，未發出登入請求。")
        return 0
    if mode not in ("mdc", "sor", "both"):
        raise Problem("請使用 python -m live --help。")
    if show:
        print("注意，數值將顯示於本機。請先關閉錄影、轉播與終端機記錄。")
    complete = True
    if mode in ("mdc", "both"):
        with Market(mdc, root).session() as market:
            market.login()
            if not login_only:
                complete = market.watch(seconds, show)
        print("MDC 已結束。")
    if mode in ("sor", "both"):
        with Ledger(sor, foreign=task in FOREIGN, diagnose=diagnose).session() as ledger:
            accounts = ledger.login()
            if not login_only:
                if not ledger.query_selected(accounts, task, gap, show, filters):
                    complete = False
        print("SOR 已結束。")
    print("完成所選步驟。" if complete else "INCOMPLETE | 部分結果尚未驗證。")
    return 0 if complete else 3


def main():
    if not sys.flags.isolated or len(sys.argv) != 12:
        print("請從教材根目錄執行 python -m live --help。")
        return 2
    _, mode, seconds, task, login_only, show, root, gap, ticket, *fields = sys.argv
    try:
        with bindings() as (mdc, sor):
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
    except OSError as error:
        print(f"系統或元件錯誤，Windows 代碼 {getattr(error, 'winerror', None)}。")
        return 2
    except Exception as error:
        # 不展開含帳戶、主機或原始回應的例外文字。
        print(f"執行中止，錯誤類別 {type(error).__name__}，請核對 SDK 和操作步驟。")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
