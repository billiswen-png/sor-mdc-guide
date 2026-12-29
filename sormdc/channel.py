"""僅傳遞 JSON 資料，不傳遞可執行命令、指標或序列化 Python 物件。"""

import json
import queue
import subprocess
from threading import Thread

MAX_BYTES = 16 * 1024 * 1024
STREAM_LOST = "MDC STREAM_LOST | 訂閱連線中斷，原工作程序已結束。"


class Error(Exception):
    """連線、權限、環境或資料無法確認。"""


class StreamLost(Error):
    """Only emitted by the host after confirmation that the old worker exited."""


class Channel:
    def __init__(self, command, **options):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, **options)
        self.messages = queue.Queue(maxsize=2)
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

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
            line = self.messages.get(timeout=timeout)
            if not line:
                raise Error("服務已中止，請檢查 sormdc doctor 與版本。")
            error, value = json.loads(line)
            if error == STREAM_LOST:
                raise StreamLost(error)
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
        self.reader.join(timeout=1)
        self.process.stdout.close()
