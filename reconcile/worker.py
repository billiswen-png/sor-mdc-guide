"""隔離程序。每次只准許一個帳戶、一次登入、依序取得指定的 QHOIF。"""

from contextlib import contextmanager, redirect_stdout
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from live.common import Problem
from live.foreign import Filters, calendar_day
from live.sor import Ledger
from live.usage import assign, today


@contextmanager
def bindings():
    if sys.platform == "win32":
        from live.sdk import bindings as windows
        with windows() as (_, sor):
            yield sor
    elif sys.platform == "linux":
        from maclab.worker import load
        yield load(Path("/lesson/sdk"), "sor")[1]
    else:
        raise Problem("請用 Windows x64 或本機 Mac 的 amd64 容器。")


def read():
    line = sys.stdin.buffer.readline(65536)
    if not line or not line.endswith(b"\n"):
        raise EOFError
    return json.loads(line)


def token(key, kind, fields):
    return hmac.new(key, kind + b"\0" + b"\0".join(fields), hashlib.sha256).hexdigest()


def serve(module, receive, emit):
    emit("ready", None)
    opts, creds, secret, segments, previous = receive()
    key = bytes.fromhex(secret)
    if len(key) != 32 or len(segments) != module["allowance"].left - 1 or not segments:
        raise Problem("授權次數或批次長度不符。")
    for n, (a, b) in enumerate(segments):
        if not 0 <= (calendar_day(b) - calendar_day(a)).days <= 30 or b > today() or (
                n and a <= segments[n-1][1]):
            raise Problem("日期視窗錯誤或重疊。")
    if sys.platform == "linux":
        if len(opts) != 3:
            raise Problem("請確認應用識別。")
        module["application"] = lambda: tuple(s.encode("ascii") for s in opts)
    with Ledger(module, foreign=True).session() as ledger:
        with redirect_stdout(io.StringIO()):
            accounts = ledger.login(provide=lambda _: tuple(x.encode("utf-8") for x in creds))
        del creds
        if not accounts:
            raise Problem("這次登入沒有可選的國外帳戶。")
        identities = [token(key, b"account", [f.encode() for f in (a.broker, a.number, a.sub)])
                      for a in accounts]
        emit("accounts", [[a.masked(), not previous or identities[i] == previous]
                          for i, a in enumerate(accounts)])
        choice = receive()
        if type(choice) is not int or not 0 <= choice < len(accounts) or (
                previous and identities[choice] != previous):
            raise Problem("選擇的帳戶與原批次不符，停止查詢。")
        account = accounts[choice]
        emit("scope", identities[choice])

        def row_tag(row):
            ids = [(row.get(k) or b"").strip() for k in ("SEQNO", "ORDNO", "ORDNO2", "OSORDNO")]
            return token(key, b"order", ids) if any(ids) else ""
        ledger.row_tag = row_tag
        for seq, (a, b) in enumerate(segments, 1):
            # 主機完成上一段的本機交易後才開放下一段。
            if receive() != ["next", seq]:
                raise Problem("未收到本機寫入確認，停止。")
            if seq > 1:
                time.sleep(5)
            result = ledger.fetch(account, "QHOIF", seq, Filters(start=a, end=b))
            if result.code not in {"ZERO_ROWS", "PARSED"}:
                raise Problem("QHOIF 已停止，請查第 11B 課。分類 " + result.code)
            if result.code == "PARSED" and (result.scope[0] != "in" or result.sdk_count is None
                    or result.raw_count is None or not result.header or not result.sdk_rows
                    or result.sdk_rows >= 10000):
                raise Problem("日期、雙份筆數或可能截斷的回覆需人工核對，停止。")
            rows = result.values or []
            emit("segment", [seq, a, b, result.code, len(rows)])
            for i in range(0, len(rows), 100):
                emit("rows", rows[i:i+100])
            emit("end", seq)


def main():
    if not sys.flags.isolated or len(sys.argv) != 2:
        return 2
    wire = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)

    def emit(tag, value):
        wire.write(json.dumps([tag, value], allow_nan=False) + "\n")

    try:
        with bindings() as module:
            assign(sys.argv[1], module)
            serve(module, read, emit)
        emit("done", None)
        return 0
    except (EOFError, KeyboardInterrupt, BrokenPipeError):
        return 130
    except Problem as exc:
        emit("error", str(exc))
    except Exception as exc:
        emit("error", f"QHOIF 程序中止（{type(exc).__name__}）。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
