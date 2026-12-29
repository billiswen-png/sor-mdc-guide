"""同步、唯讀。每個服務各持有一個隔離程序及一份當次登入的物件清單。"""

from datetime import date, datetime
import getpass
from pathlib import Path
import re
import sys
from threading import Event, RLock
import time
import warnings

from .channel import Channel, Error
from .models import Account, Contract, KBar, QueryResult, Quote, Subscription, TZ, write_bars

DOMESTIC = ("QBal", "QINV")
OVERSEAS = ("QBalF", "QINVF", "QOpnPosF", "QYINVF", "QYOpnPosF", "QOIF", "QHOIF")


def _secret(value, description):
    if value is None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                value = getpass.getpass(description + "（不回顯） ")
        except (EOFError, OSError, getpass.GetPassWarning):
            raise Error("請使用可以隱藏輸入的本機終端機。") from None
    if not isinstance(value, str) or not value.strip() or len(value) > 512 or not value.isprintable():
        raise Error("登入欄位空白、太長或含控制字元。")
    return value


def _login_fields(service, host, username, password, application):
    name = service.upper()
    host = _secret(host, f"{name} 主機與埠 host:port").strip()
    if (not re.fullmatch(r"[a-zA-Z0-9.-]{1,253}:[0-9]{1,5}", host)
            or not 1 <= int(host.split(":")[1]) <= 65535):
        raise Error("請填入券商指定的 host:port。")
    app = []
    if service == "sor" and sys.platform != "win32":
        if application is None:
            application = [_secret(None, "SOR " + key) for key in ("AppName", "AppVersion", "SysId")]
        if (not isinstance(application, (list, tuple)) or len(application) != 3
                or not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", v) for v in application)):
            raise Error("請核對 SOR 的應用名稱、版本及系統代碼。")
        app = list(application)
    elif application is not None:
        raise Error("此連線不接受自訂應用識別。")
    return {"credentials": [host, _secret(username, name + " 登入代號").strip(),
                            _secret(password, name + " 密碼")], "application": app}


def _window(minutes, start, end):
    now = int(time.time()) // 60 * 60
    if start is None and end is None:
        if minutes is None:
            minutes = 60
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise Error("請指定 1 至 1440 分鐘。")
        return now - 60 - minutes * 60, now - 60
    if minutes is not None:
        raise Error("請擇一使用 minutes 或 start 和 end。")

    def minute(text):
        try:
            if isinstance(text, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}", text):
                return int(datetime.fromisoformat(text).replace(tzinfo=TZ).timestamp())
        except (ValueError, OverflowError, OSError):
            pass
        raise Error("起訖請用台北時間 YYYY-MM-DD HH:MM。")

    left, right = minute(start), minute(end)
    if left < 0 or not 60 <= right - left <= 86400 or right > now:
        raise Error("歷史時段須已結束且不超過 24 小時。")
    return left, right


class Client:
    """使用 with 自動解訂閱及釋放。"""

    def __init__(self):
        self._sessions = {}
        self._lock = RLock()
        self.mdc = _Market(self)
        self.sor = _Ledger(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _start(self, service, *, probe=False):
        if self.mdc._streaming:
            raise Error("請先結束 subscribe，再開啟其他服務。")
        if service not in ("sor", "mdc") or service in self._sessions:
            raise Error("請指定 mdc 或 sor，已登入的服務請先登出。")
        runner = str(Path(__file__).with_name("_run.py").resolve())
        try:
            link = Channel([sys.executable, "-I", "-B", "-u", "-X", "utf8", runner, "--api-worker", service])
        except OSError:
            raise Error("無法啟動隔離程序。") from None
        try:
            link.ask(probe, 120)
        except BaseException:
            link.close()
            raise
        return link

    def probe(self, service):
        """試載 SDK 與建立接收器，不登入或查詢。"""
        with self._lock:
            link = self._start(service, probe=True)
            try:
                # SOR 試載包含獨立的 Delete 回覆、程序退出與逾時收尾。
                link.ask(["close", {}], 40 if service == "sor" else 25)
            finally:
                link.close()
            return True

    def login(self, service, *, host=None, username=None, password=None, application=None):
        """缺少的欄位以不回顯方式輸入。SOR 回傳去識別化帳戶清單。"""
        with self._lock:
            link = self._start(service)
            try:
                fields = _login_fields(service, host, username, password, application)
                rows = link.ask(["login", fields])
                del fields
                if service == "sor":
                    self.sor._accounts = tuple(Account(*row) for row in rows)
                self._sessions[service] = link
            except BaseException:
                link.close()
                raise
            return self.sor.accounts if service == "sor" else None

    def _send(self, service, cmd, **args):
        if service not in self._sessions:
            raise Error("請先登入對應服務。")
        if self.mdc._streaming and cmd not in ("poll", "unsubscribe"):
            raise Error("請在 subscribe 結束後再查詢。")
        try:
            return self._sessions[service].ask([cmd, args])
        except BaseException:
            self._drop(service, False)
            raise

    def _drop(self, service, graceful):
        link = self._sessions.pop(service, None)
        if service == "mdc":
            self.mdc._contracts.clear()
        else:
            self.sor._accounts = ()
        if link:
            try:
                if graceful:
                    link.ask(["close", {}], 60 if service == "sor" else 25)
            finally:
                link.close()

    def logout(self, service):
        if service not in ("mdc", "sor"):
            raise Error("請指定 mdc 或 sor。")
        if service == "mdc":
            self.mdc.unsubscribe()
        with self._lock:
            if self.mdc._streaming:
                raise Error("請先結束 subscribe，再登出。")
            self._drop(service, True)

    def close(self):
        try:
            self.logout("mdc")
        finally:
            self.logout("sor")


class _Market:
    def __init__(self, client):
        self._client = client
        self._contracts = set()
        self._stop = Event()
        self._streaming = False

    def contracts(self, root="TXF"):
        """當次 TAIFEX 主檔尚有效的契約，依最後交易日及代號排序。"""
        if not isinstance(root, str) or not re.fullmatch("[A-Z0-9]{1,12}", root):
            raise Error("請輸入正確的商品根。")
        with self._client._lock:
            rows = self._client._send("mdc", "contracts", root=root)
            result = tuple(Contract(root, code, day) for day, code in rows)
            self._contracts.update(result)
            return result

    def _symbol(self, contract):
        if not isinstance(contract, Contract) or contract not in self._contracts:
            raise Error("請使用當次登入主檔中的契約。")
        return contract.symbol

    def snapshot(self, contract):
        with self._client._lock:
            symbol = self._symbol(contract)
            return Quote.make(symbol, "SNAPSHOT", self._client._send("mdc", "snapshot", symbol=symbol))

    def kbars(self, contract, *, minutes=None, start=None, end=None, csv_path=None):
        """取得收盤一分 K。start 含、end 不含，時間為台北時間。"""
        left, right = _window(minutes, start, end)
        if csv_path is not None and Path(csv_path).expanduser().exists():
            raise FileExistsError("CSV 已存在，請換一個新檔名。")
        with self._client._lock:
            symbol = self._symbol(contract)
            data = self._client._send("mdc", "kbars", symbol=symbol, left=left, end=right)
            rows = tuple(KBar.make(symbol, bar) for bar in data)
            if rows and csv_path is not None:
                write_bars(rows, csv_path)
            return rows

    def unsubscribe(self):
        """通知目前訂閱停止，亦可在回呼內使用。"""
        self._stop.set()

    def subscribe(self, contract, on_tick, *, seconds=30):
        """同步接收一個契約。回呼傳回 False 可提前結束。"""
        if not callable(on_tick) or type(seconds) is not int or not 1 <= seconds <= 300:
            raise Error("請提供回呼及 1 至 300 秒訂閱時間。")
        with self._client._lock:
            symbol = self._symbol(contract)
            self._client._send("mdc", "subscribe", symbol=symbol)
            self._stop.clear()
            self._streaming = True
            events = trades = baselines = 0
            try:
                deadline = time.monotonic() + seconds
                while not self._stop.is_set() and time.monotonic() < deadline:
                    for state, fields in self._client._send("mdc", "poll"):
                        if self._stop.is_set() or time.monotonic() >= deadline:
                            break
                        events += 1
                        trades += state == "TRADE_UPDATE"
                        baselines += state == "BASELINE"
                        if on_tick(Quote.make(symbol, state, fields)) is False:
                            self.unsubscribe()
            finally:
                self._streaming = False
                if "mdc" in self._client._sessions:
                    self._client._send("mdc", "unsubscribe")
            return Subscription(events, trades, baselines)


class _Ledger:
    def __init__(self, client):
        self._client = client
        self._accounts = ()

    @property
    def accounts(self):
        return self._accounts

    @property
    def first_dual(self):
        """首個國內期權戶同時具有國外資格時才回傳。資訊不全或遮蔽後重名時停止。"""
        marked = [a for a in self._accounts if a.first_dual]
        first = next((a for a in self._accounts if a.domestic), None)
        if (first is None or marked != [first] or not first.foreign
                or sum(a.label == first.label for a in self._accounts) != 1):
            return None
        return first

    def equity(self, account, *, currency=""):
        return self.query("QBalF" if currency else "QBal", account, currency=currency)

    def positions(self, account, *, foreign=False):
        if type(foreign) is not bool:
            raise Error("foreign 須為布林值。")
        return self.query("QINVF" if foreign else "QINV", account)

    def query(self, task, account, *, currency="", start="", end=""):
        """限 2 項國內及 7 項國外唯讀作業。日期僅適用於 QHOIF。"""
        if task not in DOMESTIC + OVERSEAS or not all(isinstance(v, str) for v in (currency, start, end)):
            raise Error("不支援的作業或參數。")
        if (currency not in ("USD", "NTD", "JPY", "HKD", "ALL") if task == "QBalF" else currency != ""):
            raise Error("只有 QBalF 需要幣別，請選 USD、NTD、JPY、HKD 或 ALL。")
        if task == "QHOIF":
            try:
                if not all(re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", x) for x in (start, end)):
                    raise ValueError
                first, last = date.fromisoformat(start), date.fromisoformat(end)
                if not 0 <= (last - first).days < 31 or last > datetime.now(TZ).date():
                    raise ValueError
            except ValueError:
                raise Error("請用 YYYY-MM-DD 指定已到的日期，含首尾至多 31 日。") from None
        elif start or end:
            raise Error("日期只適用於 QHOIF。")
        with self._client._lock:
            if (not isinstance(account, Account) or account not in self._accounts or
                    not (account.foreign if task in OVERSEAS else account.domestic)):
                raise Error("請使用當次登入且具有指定市場資格的帳戶。")
            status, rows, review = self._client._send("sor", "query", task=task,
                                                      account=self._accounts.index(account),
                                                      currency=currency, start=start, end=end)
            return QueryResult(task, status, tuple(rows), review)
