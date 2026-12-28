"""互動輸入和跨執行緒事件。絕不在錯誤中夾帶原始封包或登入參數。"""

import getpass
import queue
import re
import sys
import time
import warnings


class Problem(Exception):
    """可直接呈現的固定訊息。"""


class Timeout(Problem):
    pass


def choose(count, prompt):
    value = input(prompt).strip()
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= count:
        raise Problem("未選到有效編號，已停止。")
    return int(value) - 1


def credentials(name):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Problem("請在本機互動終端機執行，禁止轉向輸入或輸出。")
    print(f"{name} 即將連線。請核對券商核發的環境與端點，勿輸入網頁網址。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        host = getpass.getpass(f"{name} 主機與埠 host:port（不回顯） ").strip()
        if not re.fullmatch(r"[a-zA-Z0-9.-]{1,253}:[0-9]{1,5}", host):
            raise Problem("請填入券商指定的一組 host:port。")
        if not 1 <= int(host.rsplit(":", 1)[1]) <= 65535:
            raise Problem("連線埠超出範圍。")
        user = getpass.getpass(f"{name} 登入代號（不回顯） ").strip()
        password = getpass.getpass(f"{name} 密碼（不回顯） ")
    if not user or not password or any(c in user + password for c in "\0\r\n"):
        raise Problem("登入資料空白或含控制字元。")
    return host.encode("ascii"), user.encode("utf-8"), password.encode("utf-8")


class Events:
    """回呼只複製資料到有界佇列。主執行緒負責顯示、等候與停止。"""

    def __init__(self):
        self.events = queue.Queue(maxsize=512)
        self.failure = None
        self.closing = False

    def guarded(self, callback):
        def call(*args):
            if self.closing or self.failure:
                return
            try:
                callback(*args)
            except queue.Full:
                self.failure = "接收速度不足，事件可能遺失，已停止。"
            except Problem as error:
                self.failure = str(error)
            except Exception:
                self.failure = "無法解析 SDK 回呼，請核對套件版本。"
        return call

    def check(self):
        if self.failure:
            raise Problem(self.failure)

    def wait(self, deadline, label):
        while True:
            self.check()
            left = deadline - time.monotonic()
            if left <= 0:
                raise Timeout(f"{label} 逾時，請確認連線及權限，不會自動重試。")
            try:
                event = self.events.get(timeout=min(left, 0.2))
            except queue.Empty:
                continue
            self.check()
            return event
