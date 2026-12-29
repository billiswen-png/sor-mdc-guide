"""Mac 端的 Docker CLI。只用本機 socket，不掛載磁碟、不建立含 SDK 的映像。"""

from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

from live.common import Problem
from live.foreign import display_mode
from live.usage import reserve

IMAGE = "python:3.13-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7"
ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "lab/__init__.py", "lab/mapping.py", "lab/model.py", "lab/sdk.py",
    "live/__init__.py", "live/common.py", "live/mdc.py", "live/records.py", "live/sdk.py",
    "live/api_worker.py", "live/sor.py", "live/worker.py", "live/usage.py", "live/foreign.py", "live/diagnose.py",
    "maclab/__init__.py", "maclab/abi.py",
    "maclab/sdk.py", "maclab/worker.py",
    "bars/__init__.py", "bars/model.py", "bars/native.py", "bars/worker.py",
    "reconcile/__init__.py", "reconcile/worker.py",
)


def packet(libs):
    """只打包教材程式及驗證過的元件。沒有家目錄、設定、SDK 樣本或原始 ZIP。"""
    from .sdk import validate

    data = BytesIO()
    with tarfile.open(fileobj=data, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        def add(name, raw):
            info = tarfile.TarInfo(name)
            info.mode = 0o400
            info.size = len(raw)
            archive.addfile(info, BytesIO(raw))
        for name in SOURCES:
            add(name, (ROOT / name).read_bytes())
        for name, raw in libs.items():
            add("sdk/" + name, validate(name, raw))
    return data.getvalue()


def local_socket(uri):
    home = str(Path.home())
    allowed = {"/var/run/docker.sock", "/run/docker.sock", home + "/.docker/run/docker.sock"}
    path = uri.removeprefix("unix://")
    if not uri.startswith("unix://") or not (
        path in allowed or re.fullmatch(re.escape(home) + r"/\.colima/[\w.-]+/docker\.sock", path)
    ):
        raise Problem("只支援本機 Docker Desktop 或 Colima 的 Unix socket，停止傳送檔案。")
    return uri


def docker_env():
    return {key: value for key, value in os.environ.items()
            if key not in {"DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"}}


def call(cmd, *, stdin=None, capture=False, seconds=30):
    env = docker_env()
    try:
        result = subprocess.run(["docker", *cmd], input=stdin, env=env, timeout=seconds,
                                stdout=subprocess.PIPE if capture else None, check=False)
    except FileNotFoundError:
        raise Problem("找不到 docker，請先完成第 9 課的容器環境安裝。") from None
    except subprocess.TimeoutExpired:
        raise Problem("Docker 等候逾時，請檢查本機引擎與網路。") from None
    if capture:
        if result.returncode:
            raise Problem("無法使用本機 Docker，請檢查 docker context ls 與映像下載狀態。")
        return result.stdout.decode("utf-8").strip()
    return result.returncode


def engine(context):
    name = context or os.environ.get("DOCKER_CONTEXT")
    if not name and os.environ.get("DOCKER_HOST"):
        raise Problem("已設定 DOCKER_HOST，請以 --context 明確選擇本機引擎。")
    name = name or call(["context", "show"], capture=True)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        raise Problem("請從 docker context ls 選擇一個有效名稱。")
    uri = call(["context", "inspect", name, "--format", "{{.Endpoints.docker.Host}}"], capture=True)
    return ["--host", local_socket(uri)]


def create_args(online):
    return [
        "run", "--detach", "--rm", "--platform", "linux/amd64", "--pull", "never",
        "--network", "bridge" if online else "none", "--read-only", "--log-driver", "none",
        "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--ulimit", "core=0:0", "--pids-limit", "128",
        "--tmpfs", "/lesson:rw,exec,nodev,nosuid,size=64m,mode=1777",
        "--tmpfs", "/tmp:rw,nodev,nosuid,size=32m,mode=1777",
        "--env", "HOME=/tmp", "--workdir", "/tmp", IMAGE, "sleep", "1800",
    ]


@contextmanager
def session(base, online):
    cid = call([*base, *create_args(online)], capture=True, seconds=60)
    if not re.fullmatch("[a-f0-9]{64}", cid):
        raise Problem("無法確認容器識別碼，請確認 Docker 執行狀態。")
    try:
        yield cid
    finally:
        # 僅清理這次建立的容器。若主機程序被強制終止，sleep 結束也會自動移除。
        call([*base, "rm", "--force", cid], capture=True)


def run(args, libs):
    mode = args.mode
    online = mode in ("mdc", "sor", "both")
    if online and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise Problem("登入只能從本機互動終端機執行。")
    base = engine(args.context)
    if mode == "prepare":
        rc = call([*base, "pull", "--platform", "linux/amd64", IMAGE], seconds=600)
        if rc:
            raise Problem("下載 Python 映像失敗，請檢查本機 Docker 服務及網路。")
        mode = "doctor"
    data = packet(libs)
    ticket = reserve(mode, args.task, args.login_only)
    with session(base, online) as cid:
        rc = call([*base, "exec", "-i", cid, "tar", "-xf", "-", "-C", "/lesson"],
                  stdin=data, seconds=60)
        if rc:
            raise Problem("容器無法接收教材，請確認 linux/amd64 支援與記憶體。")
        cmd = [*base, "exec"]
        if online:
            cmd.extend(["-i", "-t"])
        cmd.extend(["--env", "LD_LIBRARY_PATH=/lesson/sdk", cid, "python", "-I", "-B", "-u",
                    "-X", "utf8", "/lesson/maclab/worker.py", mode, str(args.seconds),
                    args.task, str(int(args.login_only)), display_mode(args),
                    args.root, str(args.gap), ticket, *args.filters.argv()])
        code = call(cmd, seconds=None if online else 60)
    if code not in (0, 1, 2, 3, 130):
        raise Problem("容器異常結束，請先確認 maclab doctor 及 amd64 支援。")
    return code
