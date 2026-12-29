"""Windows 和 Mac 都在本機隔離程序登入，以匿名管線送出資料。"""

from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile

from bars.link import connected
from live.common import Problem, choose, credentials
from live.usage import reserve_count


@contextmanager
def launch(args):
    command = ["python", "-I", "-B", "-u", "-X", "utf8"]
    if args.sdk:
        from live.sdk import require_windows, verified_files
        require_windows()
        files = verified_files(args.sdk)
        with tempfile.TemporaryDirectory(prefix="sor-history-") as directory:
            for name, content in files.items():
                (Path(directory) / name).write_bytes(content)
            command[0] = sys.executable
            yield [*command, str(Path(__file__).with_name("worker.py").resolve()),
                   reserve_count(args.count)], {"cwd": directory}
    else:
        from maclab import container, sdk
        libs = sdk.load_sor(args.sor_sdk)
        from maclab import rosetta
        if rosetta.HELPER_HASH:
            rosetta.prepare(offline=True, services=("sor",))
            with rosetta.launch(libs, "reconcile", reserve_count(args.count)) as command_opts:
                yield command_opts
            return
        base = container.engine(args.context)
        ticket = reserve_count(args.count)
        with container.session(base, True) as cid:
            if container.call([*base, "exec", "-i", cid, "tar", "-xf", "-", "-C", "/lesson"],
                              stdin=container.packet(libs), seconds=60):
                raise Problem("無法載入本機 SOR 元件。")
            yield (["docker", *base, "exec", "-i", "--env", "LD_LIBRARY_PATH=/lesson/sdk", cid,
                    *command, "/lesson/reconcile/worker.py", ticket], {"env": container.docker_env()})


def download(book, args):
    pending = book.remaining
    if not pending:
        print("CACHED | 相同批次已完成，不重查。")
        return
    if book.owner and not args.resume:
        raise Problem("批次未完成。核對舊分段後加 --resume，只查未完成部分。")
    args.count = 1 + len(pending)
    with connected(args, launcher=launch) as pipe:
        pipe.expect("ready")
        app = []
        if args.sor_sdk:
            from maclab.worker import application
            app = [item.decode("ascii") for item in application()]
        from maclab.rosetta import resolve_endpoint
        login = [s.decode("utf-8") for s in credentials("SOR")]
        resolve_endpoint(login[0])
        pipe.send([app, login, book.key.hex(), pending, book.owner])
        del login
        accounts = pipe.expect("accounts")
        print("SOR ApReady | 只查詢指定國外帳戶的 QHOIF。")
        for i, (masked, allowed) in enumerate(accounts, 1):
            print(i, masked, "" if allowed else "禁止混入此批次")
        index = choose(len(accounts), "確認券商、帳戶及子帳後選擇編號，無法辨識按 Ctrl+C ")
        if not accounts[index][1]:
            raise Problem("帳戶不同，未送出帳務查詢。")
        pipe.send(index)
        book.bind(pipe.expect("scope"))
        for seq, pair in enumerate(pending, 1):
            pipe.send(["next", seq])
            actual, first, last, status, count = pipe.expect("segment")
            if actual != seq or [first, last] != pair or not 0 <= count < 10000:
                raise Problem("回覆段落不符。")
            rows = []
            while len(rows) < count:
                block = pipe.expect("rows")
                if not block or len(block) > 100:
                    raise Problem("資料區塊異常。")
                rows.extend(block)
            if pipe.expect("end") != seq or len(rows) != count:
                raise Problem("回覆筆數不一致。")
            book.save(pair, status, rows)
            print(f"{first} → {last} | {status} | 已保存 {count} 列", flush=True)
        pipe.expect("done")
