"""sormdc 指令入口。匯入時不讀取 SDK、個人設定或帳密。"""

from pathlib import Path
import subprocess
import sys

from .client import Client
from .models import Account, Contract, Quote, QueryResult, KBar, Subscription
from .channel import Error
from .recovery import WatchResult, watch_quotes
from .daybook import DayResult, watch_day, watch_night
from .recheck import RecheckResult, recheck_day
from .exchange import CrosscheckResult, crosscheck_day
from .nightdata import collect_night
from .nightcheck import NightResult, crosscheck_night

__all__ = ["Client", "Error", "Account", "Contract", "Quote", "KBar", "QueryResult", "Subscription",
           "WatchResult", "watch_quotes", "DayResult", "watch_day", "RecheckResult", "recheck_day",
           "CrosscheckResult", "crosscheck_day", "watch_night", "collect_night",
           "NightResult", "crosscheck_night"]
__version__ = "2.8.0"


def main():
    # 既有教材使用 lab、live 等簡短名稱，只在隔離程序內提供這些模組。
    runner = Path(__file__).with_name("_run.py").resolve()
    try:
        return subprocess.call([sys.executable, "-I", "-B", "-X", "utf8", str(runner), *sys.argv[1:]])
    except KeyboardInterrupt:
        return 130
    except OSError:
        print("無法啟動 sormdc，請在相同 Python 環境重新安裝。", file=sys.stderr)
        return 2
