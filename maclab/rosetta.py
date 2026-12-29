"""Apple Silicon 專用 wheel。只執行固定的唯讀工作程序，沿用官方 Linux SDK。"""

from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
from io import BytesIO
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import socket
import subprocess
import sys
import tarfile
import tempfile

from live.common import Problem, choose, credentials
from live.foreign import display_mode
from live.usage import reserve
from . import container, sdk

# 發行工具只為 Apple Silicon wheel 填入獨立編譯的 elfuse 摘要。
HELPER_HASH = ""
HELPER = Path(__file__).with_name("elfuse")
SYSTEM = "macos-rosetta"
ROSETTA = Path("/Library/Apple/usr/libexec/oah/RosettaLinux/rosetta")
# MDC: docker.io/library/python:3.13-slim-bookworm, linux/amd64 manifest
# sha256:2250ab58be81eeb3fc8bf1aed26c0cf3f3067a82646d2d769e032613e7432d7f
# Only the three filesystem layers containing required files, no image execution.
LAYERS = (
    ("4f533ded413922a274cb1da49863b31e97ccade8007d1238b7644a7534bc3200", 28253783),
    ("8c7a22f9b8daa016af84dd6ee6899f513b5f1081051d6e50d71753d7580682d6", 3341561),
    ("c9c4bf141e9f86af26b6fe105cb0851d1d4d3cf4f38bdeae3294dcb3754a449e", 12612072),
)
# SOR: docker.io/library/python:3.13-slim-trixie, linux/amd64 manifest
# sha256:493c6c74ffc9a9c235ac232846b1fef2820e08dcdf3ac3218b31a9ca074ff66d
# Keep the loader, glibc 2.41, C++ runtime and Python from one image. Never
# fall back to the older cancellation path when an SOR layer is missing.
SOR_LAYERS = (
    ("95e67d9a68c49a4851abf3fb57c4ce47e2062edebb16dd0a4bd711b40f37a13b", 29929815),
    ("6412bac4b93d3440bb6a5fd6d6c1cef7f3c61cbede27e3b9f32937480ceaad42", 11927819),
)
LIB = "lib/x86_64-linux-gnu/"
COMMON = {n: n for n in (
    "ld-linux-x86-64.so.2", "libc.so.6", "libdl.so.2", "libm.so.6", "libpthread.so.0",
    "librt.so.1", "libresolv.so.2", "libnss_dns.so.2", "libnss_files.so.2",
    "libgcc_s.so.1", "libcrypto.so.3", "libssl.so.3",
)}
COMMON.update({"libbz2.so.1.0.4": "libbz2.so.1.0", "libuuid.so.1.3.0": "libuuid.so.1",
               "libsqlite3.so.0.8.6": "libsqlite3.so.0"})
SONAMES = {**COMMON, "libstdc++.so.6.0.30": "libstdc++.so.6", "libz.so.1.2.13": "libz.so.1",
           "libffi.so.8.1.2": "libffi.so.8", "liblzma.so.5.4.1": "liblzma.so.5",
           "libzstd.so.1.5.4": "libzstd.so.1"}
SOR_SONAMES = {**COMMON, "libstdc++.so.6.0.33": "libstdc++.so.6", "libz.so.1.3.1": "libz.so.1",
               "libffi.so.8.1.4": "libffi.so.8", "liblzma.so.5.8.1": "liblzma.so.5",
               "libzstd.so.1.5.7": "libzstd.so.1"}
PYTHON = "usr/local/bin/python3.13"
PYLIB = "usr/local/lib/libpython3.13.so.1.0"
WORKERS = {"api", "bars", "reconcile", "cli"}
_session_etc = ContextVar("sormdc_session_etc", default=None)
_LOCALHOST = b"127.0.0.1 localhost\n::1 localhost\n"


def resolve_endpoint(endpoint):
    """僅在本次 Rosetta 工作目錄沿用 Mac 的名稱解析，SDK 收到的主機名稱不變。"""
    etc = _session_etc.get()
    if etc is None:
        return
    host, _, port = endpoint.partition(":")
    if (not re.fullmatch(r"[a-zA-Z0-9.-]{1,253}", host)
            or not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535):
        raise Problem("請確認主機及連接埠。")
    try:
        ipaddress.IPv4Address(host)
        return
    except ValueError:
        pass
    try:
        results = socket.getaddrinfo(host, int(port), socket.AF_INET, socket.SOCK_STREAM)
        addresses = dict.fromkeys(ipaddress.IPv4Address(item[4][0]) for item in results)
        if not addresses:
            raise ValueError
        mapping = "".join(f"{address} {host}\n" for address in addresses).encode("ascii")
        private = etc / "hosts.next"
        put(private, _LOCALHOST + mapping)
        private.replace(etc / "hosts")
    except (OSError, ValueError):
        raise Problem("Mac 無法解析或設定本次主機名稱，請檢查網路與端點。未送出登入。") from None


def check_host():
    if (not HELPER_HASH or sys.platform != "darwin" or platform.machine() != "arm64"
            or int(platform.mac_ver()[0].split(".")[0] or 0) < 15):
        raise Problem("此 wheel 需要 Apple Silicon、macOS 15 以上以及 arm64 Python。")
    if not ROSETTA.is_file():
        raise Problem("缺少系統的 Rosetta for Linux。請先依 Apple 說明安裝，再執行 sormdc setup。")
    if (HELPER.is_symlink() or not HELPER.is_file() or not os.access(HELPER, os.X_OK)
            or sha256(HELPER.read_bytes()).hexdigest() != HELPER_HASH):
        raise Problem("elfuse 不完整，請重新安裝 Apple Silicon wheel。")
    if subprocess.run(["/usr/bin/codesign", "--verify", "--strict", HELPER],
                      capture_output=True, timeout=10).returncode:
        raise Problem("elfuse 簽章驗證未通過。")


def _get(url, limit, token=""):
    # curl uses the system trust store. Do not put the public registry token in argv.
    opts = b""
    if token:
        if not re.fullmatch(r"[A-Za-z0-9_.=-]{1,16384}", token):
            raise Problem("公開檔案服務的回覆不符。")
        opts = ('header = "Authorization: Bearer ' + token + '"\n').encode()
    try:
        data = subprocess.run(
            ["/usr/bin/curl", "-q", "--proto", "=https", "--proto-redir", "=https",
             "--config", "-", "-fsSL", "--max-filesize", str(limit), "--max-time", "180", url],
            env={"PATH": os.defpath}, input=opts, capture_output=True, timeout=190, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        raise Problem("無法下載公開執行檔案，請檢查網路及 Docker Hub 存取限制，再執行 sormdc setup。") from None
    if len(data) > limit:
        raise Problem("公開檔案大小異常。")
    return data


def cache():
    base = Path.home() / ".sor-mdc-guide"
    dest = base / "rosetta-layers"
    for d in (base, dest):
        if d.is_symlink():
            raise Problem("執行檔案目錄不能為連結。")
        d.mkdir(mode=0o700, exist_ok=True)
        if d.stat().st_uid != os.getuid() or d.stat().st_mode & 0o022:
            raise Problem("請確認執行檔案目錄只允許擁有者寫入。")
    return dest


def _checked(p, digest, size):
    if p.is_symlink() or not p.is_file() or p.stat().st_size != size:
        return None
    data = p.read_bytes()
    return data if sha256(data).hexdigest() == digest else None


def prepare(offline, services=("mdc",)):
    check_host()
    directory = cache()
    token = None
    layers = [item for service in services for item in {"mdc": LAYERS, "sor": SOR_LAYERS}[service]]
    for i, (digest, size) in enumerate(layers, 1):
        path = directory / digest
        if _checked(path, digest, size) is not None:
            continue
        if offline:
            raise Problem("缺少已核對的 Linux 執行檔案。請先連網執行 sormdc setup。")
        if not token:
            try:
                data = _get("https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/python:pull", 65536)
                token = json.loads(data)["token"]
                if not isinstance(token, str) or not token:
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                raise Problem("無法取得公開下載授權。") from None
        print(f"下載 Linux 執行檔案 {i}/{len(layers)}，核對 SHA-256。", flush=True)
        data = _get("https://registry-1.docker.io/v2/library/python/blobs/sha256:" + digest, size, token)
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise Problem("下載的執行檔案與指定版本不符，未使用。")
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
            pending = Path(f.name)
            try:
                f.write(data)
                f.flush()
                os.replace(pending, path)
            finally:
                pending.unlink(missing_ok=True)


def destination(name, sonames=SONAMES):
    """Only regular files under explicit names. Never extract symlinks or device nodes."""
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or p.as_posix() != name:
        return None
    if name in (PYTHON, PYLIB):
        return name
    if p.parent.as_posix() == "usr/" + LIB.rstrip("/") and p.name in sonames:
        return LIB + sonames[p.name]
    if (name.startswith("usr/local/lib/python3.13/") and p.suffix in (".py", ".so")
            and not {"site-packages", "__pycache__", "idlelib", "tkinter", "ensurepip", "venv"} & set(p.parts)):
        return name
    return None


def put(path, data, executable=False):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(data)
    path.chmod(0o500 if executable else 0o400)


def stage(root, libs):
    directory = cache()
    if sdk.SOR in libs and sdk.MDC in libs:
        raise Problem("兩項服務必須使用各自的工作程序。")
    layers, names = (SOR_LAYERS, SOR_SONAMES) if sdk.SOR in libs else (LAYERS, SONAMES)
    for digest, size in layers:
        data = _checked(directory / digest, digest, size)
        if data is None:
            raise Problem("Linux 執行檔案缺少或摘要不符。請重新執行 sormdc setup。")
        with tarfile.open(fileobj=BytesIO(data), mode="r|gz") as layer:
            for entry in layer:
                target = destination(entry.name, names)
                if target and entry.isfile() and entry.size < 32 * 1024**2:
                    put(root / target, layer.extractfile(entry).read(), target == PYTHON)
    for required in [PYTHON, PYLIB, *(LIB + name for name in names.values())]:
        if not (root / required).is_file():
            raise Problem("Linux 執行檔案不完整。")
    (root / "lib64").mkdir()
    (root / "lib64/ld-linux-x86-64.so.2").symlink_to("../" + LIB + "ld-linux-x86-64.so.2")
    (root / "tmp").mkdir(mode=0o700)
    for name in (*container.SOURCES, "maclab/guest.py"):
        put(root / "lesson" / name, (container.ROOT / name).read_bytes())
    for name, data in libs.items():
        if name not in sdk.DIGEST:
            raise Problem("SDK 檔案不在清單內。")
        put(root / "lesson/sdk" / name, sdk.validate(name, data))
    put(root / "etc/nsswitch.conf", b"hosts: files dns\n")
    put(root / "etc/hosts", _LOCALHOST)
    # Keep only numeric DNS server addresses in this temporary directory.
    servers = []
    try:
        for line in Path("/etc/resolv.conf").read_text().splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] == "nameserver":
                servers.append(f"nameserver {ipaddress.ip_address(parts[1])}\n")
    except (OSError, ValueError):
        pass
    put(root / "etc/resolv.conf", "".join(servers[:3]).encode())


@contextmanager
def launch(libs, worker, *args):
    if worker not in WORKERS:
        raise Problem("不支援的工作程序。")
    check_host()
    with tempfile.TemporaryDirectory(prefix="sormdc-") as folder:
        root = Path(folder).resolve()
        stage(root, libs)
        work = root / "tmp"
        env = dict(HOME=str(Path.home()), PATH=os.defpath, LANG="C", TMPDIR=str(work))
        cmd = [str(HELPER), "--sysroot", str(root), "--clear-env", "--env", "LANG=C",
               "--env", "LD_LIBRARY_PATH=/usr/local/lib:/lib/x86_64-linux-gnu:/lesson/sdk",
               "--env", "TMPDIR=/tmp", "--workdir", "/tmp", "/" + PYTHON,
               "-I", "-B", "-u", "-X", "utf8", "/lesson/maclab/guest.py", worker, *args]
        token = _session_etc.set(root / "etc")
        try:
            yield cmd, {"cwd": str(work), "env": env}
        finally:
            _session_etc.reset(token)


def console(process, mode):
    # Only the Mac terminal can request a hidden credential prompt. No SDK log is forwarded.
    from .worker import application
    pending = {"sor": ["app", "SOR", "pick"], "mdc": ["MDC", "pick"]}.get(mode, [])
    for line in process.stdout:
        text = line.decode("utf-8").rstrip("\n")
        if not text.startswith("@input "):
            print(text, flush=True)
            continue
        kind, count = json.loads(text[7:])
        if not pending or kind != pending.pop(0):
            raise Problem("輸入要求順序錯誤，已停止。")
        if kind == "pick":
            if type(count) is not int or not 1 <= count <= 100000:
                raise Problem("選項數目錯誤。")
            answer = choose(count, "請核對上方清單並輸入編號，不確定時按 Ctrl+C ")
        else:
            items = application() if kind == "app" else credentials(kind)
            if kind != "app":
                resolve_endpoint(items[0].decode("ascii"))
            answer = [s.decode("utf-8") for s in items]
            del items
        process.stdin.write(json.dumps(answer).encode("ascii") + b"\n")
        process.stdin.flush()
        del answer
    return process.wait(timeout=10)


def run(args, libs):
    mode = args.mode
    if mode not in ("probe", "mdc", "sor"):
        raise Problem("請用 sormdc doctor、mdc 或 sor 分別執行。")
    if mode == "probe" and sdk.MDC in libs and sdk.SOR in libs:
        # Production sessions are per service. Keep the same boundary during a probe.
        return (run(args, {sdk.MDC: libs[sdk.MDC]}) or
                run(args, {k: v for k, v in libs.items() if k != sdk.MDC}))
    if mode != "probe" and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise Problem("請使用本機互動終端機。")
    with launch(libs, "cli") as (cmd, opts):
        ticket = reserve(mode, args.task, args.login_only)
        cmd.extend([mode, str(args.seconds), args.task, str(int(args.login_only)),
                    display_mode(args), args.root, str(args.gap), ticket, *args.filters.argv()])
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, **opts) as process:
            try:
                if mode == "probe":
                    output, _ = process.communicate(timeout=50)
                    print(output.decode("utf-8"), end="", flush=True)
                    rc = process.returncode
                    if not rc and b"PROBE OK" not in output:
                        raise Problem("未取得完整試載結果。")
                else:
                    rc = console(process, mode)
                if rc not in (0, 1, 2, 3, 130):
                    raise Problem("元件程序異常結束，未重試。")
                return rc
            except subprocess.TimeoutExpired:
                raise Problem("元件等候逾時，未重試。") from None
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
