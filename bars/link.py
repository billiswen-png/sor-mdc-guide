"""把原生元件留在隔離程序，資料和互動輸入留在主機。"""

from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from live.common import Problem, choose, credentials
from live.usage import reserve
from .model import SYMBOL


@contextmanager
def launch(args):
    command = ["python", "-I", "-B", "-u", "-X", "utf8"]
    if args.sdk:
        from live.sdk import require_windows, verified_files
        files = verified_files(args.sdk, market_only=True)
        require_windows()
        with tempfile.TemporaryDirectory(prefix="mdc-bars-") as directory:
            for name, data in files.items():
                (Path(directory) / name).write_bytes(data)
            command[0] = sys.executable
            worker = str(Path(__file__).resolve().with_name("worker.py"))
            yield command + [worker, args.mode, reserve(args.mode)], {"cwd": directory}
    else:
        from maclab import container, sdk
        libs = sdk.load_mdc(args.mdc_sdk)
        from maclab import rosetta
        if rosetta.HELPER_HASH:
            rosetta.prepare(offline=True)
            with rosetta.launch(libs, "bars", args.mode, reserve(args.mode)) as command_opts:
                yield command_opts
            return
        base = container.engine(args.context)
        ticket = reserve(args.mode)
        with container.session(base, args.mode != "probe") as cid:
            rc = container.call([*base, "exec", "-i", cid, "tar", "-xf", "-", "-C", "/lesson"],
                                stdin=container.packet(libs), seconds=60)
            if rc:
                raise Problem("無法傳送行情元件，請重新執行 maclab doctor。")
            yield (["docker", *base, "exec", "-i", "--env", "LD_LIBRARY_PATH=/lesson/sdk", cid,
                    *command, "/lesson/bars/worker.py", args.mode, ticket], {"env": container.docker_env()})


class Link:
    def __init__(self, process):
        self.process = process

    def send(self, value):
        self.process.stdin.write(json.dumps(value, ensure_ascii=True).encode() + b"\n")
        self.process.stdin.flush()

    def read(self):
        line = self.process.stdout.readline(2_000_000)
        if not line or not line.endswith(b"\n"):
            raise Problem("元件程序提前結束或回覆過大。請先核對 probe。")
        kind, payload = json.loads(line)
        if kind == "error":
            raise Problem(payload)
        return kind, payload

    def expect(self, name):
        kind, payload = self.read()
        if kind != name:
            raise Problem("元件程序回覆順序異常。")
        return payload

    def select(self, args):
        if args.mode != "probe":
            self.send(args.root)
        sizes = self.expect("ready")
        print(f"ABI OK | request={sizes[0]} candle={sizes[1]}")
        if args.mode == "probe":
            self.expect("done")
            return None
        # 僅使用本機子程序的匿名管線，禁止透過參數、環境變數與檔案傳入帳密。
        from maclab.rosetta import resolve_endpoint
        login = [s.decode("utf-8") for s in credentials("MDC")]
        resolve_endpoint(login[0])
        self.send(login)
        del login
        items = self.expect("catalog")
        if not items or not all(SYMBOL.fullmatch(code) for _, code in items):
            raise Problem("找不到可辨識的合約。")
        print("MDC Complete (20) | 已取得當次商品檔。")
        if args.symbol:
            if args.symbol not in {code for _, code in items}:
                raise Problem("指定合約不在本次有效主檔內，停止查詢。")
            return args.symbol
        for i, (day, code) in enumerate(items, 1):
            print(f"{i}. TAIFEX / {code}  最後交易日 {day}")
        return items[choose(len(items), "請輸入要查詢的合約編號 ")][1]


@contextmanager
def connected(args, launcher=None):
    with (launcher or launch)(args) as (cmd, options):
        process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, **options)
        try:
            yield Link(process)
            if process.wait(timeout=10):
                raise Problem("元件程序未正常結束。")
        finally:
            # 關閉管線通知 worker 停止，先給它時間解除訂閱和釋放 handle。
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass
            process.stdin = None
            try:
                process.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            process.stdout.close()
