"""獨立原生程序。只透過父程序管線收參數，標準輸出只傳回已解析欄位。"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import runpy
import sys
from threading import Event, Thread

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bars.native import History
import ctypes as ct
from live.common import Problem
from live.usage import assign


@contextmanager
def bindings():
    if sys.platform == "win32":
        from live.sdk import require_windows, verified_files
        require_windows()
        root = Path.cwd()
        verified_files(root, market_only=True)
        with os.add_dll_directory(str(root)):
            yield runpy.run_path(str(root / "PyMdcApiC.py"))
    elif sys.platform == "linux" and platform.machine() == "x86_64":
        from maclab.worker import load
        yield load(Path("/lesson/sdk"), "mdc")[0]
    else:
        raise Problem("執行環境不符。")


def read():
    line = sys.stdin.buffer.readline(65536)
    if not line:
        raise EOFError
    return json.loads(line)


def serve(module, mode, emit):
    root = b"TXF" if mode == "probe" else read().encode("ascii")
    with History(module, root).session() as market:
        sizes = (ct.sizeof(market.argument), ct.sizeof(market.candle))
        if sizes != (104 if module.get("linux_version") else 100, 100):
            raise Problem("MDC 歷史回覆結構大小不符。")
        emit("ready", sizes)
        if mode == "probe":
            return
        selected = market.catalog_for(tuple(s.encode("utf-8") for s in read()))
        emit("catalog", selected)
        symbol, left, right, seconds = read()
        if symbol not in {code for _, code in selected} or (mode == "follow") != (right is None):
            raise Problem("請核對主檔與查詢模式。")
        stop = Event()

        def listen():
            try:
                os.read(0, 1)
            finally:
                stop.set()

        Thread(target=listen, daemon=True).start()
        market.stream(symbol.encode("ascii"), left, right, seconds, emit, stop)


def main():
    if not sys.flags.isolated or len(sys.argv) != 3 or sys.argv[1] not in ("probe", "history", "follow"):
        return 2
    pipe = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)

    def emit(tag, value):
        pipe.write(json.dumps([tag, value], allow_nan=False) + "\n")

    try:
        with bindings() as module:
            assign(sys.argv[2], module)
            serve(module, sys.argv[1], emit)
        emit("done", None)
        return 0
    except Problem as error:
        emit("error", str(error))
    except (EOFError, KeyboardInterrupt, BrokenPipeError):
        return 130
    except Exception as error:
        emit("error", f"分 K 元件中止，錯誤類別 {type(error).__name__}。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
