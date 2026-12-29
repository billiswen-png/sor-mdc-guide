"""僅傳遞 JSON 資料，不傳遞可執行命令、指標或序列化 Python 物件。"""

import json
import os
import queue
import select
import subprocess
import time
from threading import Thread

MAX_BYTES = 16 * 1024 * 1024
STREAM_LOST = "MDC STREAM_LOST | 訂閱連線中斷，原工作程序已結束。"
CONNECT_FAILED = "MDC CONNECT_FAILED | 交握完成前連線失敗，工作程序已結束。"


class Error(Exception):
    """連線、權限、環境或資料無法確認。"""


class StreamLost(Error):
    """Only emitted by the host after confirmation that the old worker exited."""


class ConnectFailed(Error):
    """The worker saw only Connecting and ConnectFail, not a logon result."""


class Channel:
    def __init__(self, command, **options):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, **options)
        self.reader = None
        # The protocol has one request in flight. On POSIX, wait for the pipe
        # on the calling thread. Windows select() does not support pipes.
        if os.name != "posix" or self.process.stdout.fileno() >= 1024:
            self.messages = queue.Queue(maxsize=2)
            self.reader = Thread(target=self._read, daemon=True)
            self.reader.start()

    def _line(self, timeout):
        if self.reader is not None:
            return self.messages.get(timeout=timeout)
        fd = self.process.stdout.fileno()
        deadline = time.monotonic() + timeout
        data = bytearray()
        while len(data) < MAX_BYTES:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise queue.Empty
            piece = os.read(fd, min(65536, MAX_BYTES - len(data)))
            if not piece:
                return None
            data.extend(piece)
            if b"\n" in piece:
                if not piece.endswith(b"\n") or b"\n" in piece[:-1]:
                    raise Error("服務回覆與請求數量不符。")
                return data
        raise Error("回覆超出大小限制。")

    def _read(self):
        try:
            while True:
                line = self.process.stdout.readline(MAX_BYTES)
                if not line.endswith(b"\n"):
                    return
                self.messages.put(line)
        finally:
            self.messages.put(None)

    def ask(self, packet, timeout=80):
        if self.process.poll() is not None:
            raise Error("服務已離線，請重新登入。")
        try:
            data = json.dumps(packet, allow_nan=False, separators=(",", ":")).encode("ascii") + b"\n"
            if len(data) >= 65536:
                raise Error("請求超出大小限制。")
            self.process.stdin.write(data)
            self.process.stdin.flush()
            del data, packet
            line = self._line(timeout)
            if not line:
                raise Error("服務已中止，請檢查 sormdc doctor 與版本。")
            error, value = json.loads(line)
            if error == STREAM_LOST:
                raise StreamLost(error)
            if error == CONNECT_FAILED:
                raise ConnectFailed(error)
            if error:
                raise Error(error)
            return value
        except queue.Empty:
            raise Error("等待服務逾時，未自動重試。") from None
        except (ValueError, TypeError, OSError):
            raise Error("通訊中斷或格式不符，未自動重試。") from None

    def close(self):
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        if self.reader is not None:
            self.reader.join(timeout=1)
        self.process.stdout.close()
