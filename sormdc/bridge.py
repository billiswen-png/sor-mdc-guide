"""主機端負責用量及生命週期，子程序只收當筆可用的額度。"""

from contextlib import contextmanager
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from bars.model import decode
from live.common import Problem
from live.usage import MAX_SEGMENTS, record
from maclab import container, rosetta
from .channel import Channel, Error, CONNECT_FAILED, STREAM_LOST
from .profile import current

ACTIONS = {"mdc": {"login", "contracts", "snapshot", "subscribe", "poll", "unsubscribe",
                   "kbars", "follow", "postclose"},
           "sor": {"login", "query"}}


@contextmanager
def launch(service, probe):
    worker = Path(__file__).resolve().parent / "_runtime/live/api_worker.py"
    if not worker.exists():
        worker = Path(__file__).resolve().parents[1] / "live/api_worker.py"
    command = [sys.executable, "-I", "-B", "-u", "-X", "utf8", str(worker), service]
    profile = current()
    if service not in profile.services:
        raise Problem("未設定所選服務，請先執行 sormdc setup。")
    files = profile.read()
    if profile.system == "windows":
        with tempfile.TemporaryDirectory(prefix="sormdc-") as folder:
            for name, value in files.items():
                (Path(folder) / name).write_bytes(value)
            yield command, {"cwd": folder}
    else:
        from maclab.sdk import MDC
        files = {k: v for k, v in files.items() if (k == MDC) == (service == "mdc")}
        if profile.system == rosetta.SYSTEM:
            with rosetta.launch(files, "api", service) as command_opts:
                yield command_opts
            return
        base = container.engine(profile.context)
        with container.session(base, not probe) as cid:
            if container.call([*base, "exec", "-i", cid, "tar", "-xf", "-", "-C", "/lesson"],
                              stdin=container.packet(files), seconds=60):
                raise Problem("無法傳送本機 SDK。")
            yield (["docker", *base, "exec", "-i", "--env", "LD_LIBRARY_PATH=/lesson/sdk",
                    cid, "python", *command[1:-2], "/lesson/live/api_worker.py", service],
                   {"env": container.docker_env()})


def read():
    line = sys.stdin.buffer.readline(65536)
    if not line.endswith(b"\n"):
        raise EOFError
    return json.loads(line)


def emit(value=None, error=None):
    print(json.dumps([error, value], allow_nan=False, separators=(",", ":")), flush=True)


def normalized(rows, args):
    bars = {}
    for values in rows:
        bar = decode(values, args["left"], args["end"], int(time.time()))
        if bar is None:
            continue
        if bar.start in bars and bars[bar.start] != bar:
            raise Problem("同分鐘出現不同收盤資料，停止匯出。")
        bars[bar.start] = bar
    return [asdict(bars[key]) for key in sorted(bars)]


def market_exit(worker, result, interrupted):
    if (not isinstance(result, dict) or result.get("closed") is not True
            or result.get("terminal") is not True or result.get("interrupted") is not interrupted):
        raise Problem("MDC CLOSE_UNCONFIRMED | 未確認連線物件及共用資源釋放。")
    try:
        if worker.process.wait(timeout=8) == 0:
            return
    except subprocess.TimeoutExpired:
        pass
    raise Problem("MDC CLOSE_UNCONFIRMED | 工作程序未正常退出。")


def dispatch(worker, service, cmd, args, ticket):
    poll = service == "mdc" and cmd == "poll"
    try:
        result = worker.ask([cmd, args, ticket], 50)
    except Error:
        # Only an unexpected loss of our isolated local worker. Never turn a
        # login/permission error, timeout, stop request or SOR error into a retry.
        if poll and rosetta.HELPER_HASH and worker.process.poll() in (-9, -15):
            raise Problem(STREAM_LOST) from None
        raise
    if poll and isinstance(result, dict):
        market_exit(worker, result, True)
        raise Problem(STREAM_LOST)
    if service == "mdc" and cmd == "login" and result != []:
        if isinstance(result, dict) and result.get("connect_failed") is True:
            market_exit(worker, result, False)
            raise Problem(CONNECT_FAILED)
        raise Problem("MDC 未確認登入成功。")
    return result


def finish(worker, service, logged):
    if service == "mdc" and rosetta.HELPER_HASH:
        market_exit(worker, worker.ask(["close", {}, "-"], 8), False)
        return
    if service != "sor" or not rosetta.HELPER_HASH:
        worker.ask(["close", {}, "-"], 8)
        return
    confirmed = False
    if logged:
        try:
            confirmed = worker.ask(["disconnect", {}, "-"], 12) is True
        except Error:
            raise Problem("SOR DISCONNECT_UNCONFIRMED | 未確認 SDK 斷線，請先核對連線狀態。") from None
    try:
        result = worker.ask(["close", {}, "-"], 12 if logged else 8)
    except Error:
        result = None
    released = (isinstance(result, dict) and result.get("notified") is True
                and result.get("returned") is True)
    if logged and not confirmed:
        if not released:
            raise Problem("SOR DISCONNECT_UNCONFIRMED | 斷線與物件釋放均未確認。")
        raise Problem("SOR DISCONNECT_UNCONFIRMED | 物件已釋放，未收到預期斷線狀態。")
    if not released:
        if not logged:
            raise Problem("SOR 試載時未確認物件釋放。")
        raise Problem("SOR RELEASE_UNCONFIRMED | SDK 已回報斷線，物件釋放未確認。")
    # Channel.close() 有逾時終止機制，不能以它作為正常退出的證明。
    try:
        if worker.process.wait(timeout=15) == 0:
            return
    except subprocess.TimeoutExpired:
        pass
    raise Problem("SOR EXIT_UNCONFIRMED | 物件已釋放，工作程序未確認正常退出。")


def serve(service):
    try:
        if service not in ACTIONS:
            return 2
        probe = read()
        if type(probe) is not bool:
            raise Problem("無效的試載選項。")
        with launch(service, probe) as (command, opts):
            worker = Channel(command, **opts)
            try:
                worker.ask(None, 60 if rosetta.HELPER_HASH else 30)
                emit()
                logged = False
                last_query = 0
                queries = 0
                while True:
                    cmd, args = read()
                    if cmd == "close":
                        finish(worker, service, logged)
                        break
                    if probe or cmd not in ACTIONS[service] or (cmd == "login") == logged:
                        raise Problem("操作不在目前服務的唯讀清單內。")
                    if cmd == "query":
                        if queries >= MAX_SEGMENTS:
                            raise Problem("工作階段上限已達，請登出再確認用量。")
                        queries += 1
                        time.sleep(max(0, last_query + 5 - time.monotonic()))
                    ticket = "-"
                    if cmd == "login" and rosetta.HELPER_HASH:
                        rosetta.resolve_endpoint(args["credentials"][0])
                    if cmd not in ("poll", "unsubscribe"):
                        day, _ = record(1)
                        ticket = day + "/1"
                    result = dispatch(worker, service, cmd, args, ticket)
                    if cmd == "query":
                        last_query = time.monotonic()
                    elif cmd == "kbars":
                        result = normalized(result, args)
                    del args
                    logged = True
                    emit(result)
                    del result
            finally:
                worker.close()
        emit()
        return 0
    except (Problem, Error) as exc:
        emit(error=str(exc))
    except (KeyboardInterrupt, EOFError, BrokenPipeError):
        return 130
    except Exception as exc:
        emit(error=f"隔離程序異常（{type(exc).__name__}），已中止。")
    return 2
