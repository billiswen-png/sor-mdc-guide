"""尋找原始 ZIP，依平台既有的驗證器讀取元件。"""

from hashlib import file_digest
import os
from pathlib import Path
import re
import shlex
import sys

from lab.sdk import PACKAGES
from live.common import Problem
from live.sdk import verified_files
from maclab import container, sdk, rosetta
from .profile import BOTH, backend, current, install, linked

ARCHIVES = {
    "win": ("PySor", r"PySor|19b2124528a0000057f1"),
    "mdc": ("MDC報價1151109", r"MDC(?:報價|api)?|1a1bf41478b000008247"),
    "sor": ("SorAPI-20231208", r"SorAPI|18c5c1d354500000698f"),
}
OPTIONS = {"win": "--sdk", "mdc": "--mdc-sdk", "sor": "--sor-sdk"}


def locate(key, directory):
    title, prefix = ARCHIVES[key]
    pattern = re.compile(r"(?:" + prefix + r")[^/]*\.zip", re.I)
    seen = False
    if directory.is_dir():
        for p in directory.iterdir():
            if not pattern.fullmatch(p.name) or linked(p) or not p.is_file():
                continue
            seen = True
            if 0 < p.stat().st_size <= 64 * 1024**2:
                with p.open("rb") as f:
                    if file_digest(f, "sha256").hexdigest() == PACKAGES[title][0]:
                        print("找到官方原始 ZIP", title, flush=True)
                        return p
    if seen:
        raise Problem(f"REVIEW | {title} 的版本或壓縮內容不同。請核對來源，或以 {OPTIONS[key]} 指定相符檔案。")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Problem(f"未找到 {title}。請使用 sormdc setup {OPTIONS[key]} 加上完整路徑。")
    value = input(f"請輸入或拖入 {title} ZIP 或元件目錄的完整路徑，再按 Enter　").strip()
    if not value:
        raise Problem("未指定檔案，已取消。")
    if sys.platform != "win32" and not Path(value).expanduser().exists():
        try:
            parts = shlex.split(value)
        except ValueError:
            parts = []
        if len(parts) == 1:
            value = parts[0]
    return Path(value.strip("\"'")).expanduser()


def choose_context(selected):
    # 不追隨遠端 Docker，也不切換全域 context。
    name = selected or os.environ.get("DOCKER_CONTEXT")
    if not name and os.environ.get("DOCKER_HOST"):
        raise Problem("請用 --context 明確選擇本機 Docker。")
    name = name or container.call(["context", "show"], capture=True)
    base = container.engine(name)  # 遇到遠端或不明端點就停止，不能改連其他引擎。

    def ready(endpoint):
        try:
            container.call([*endpoint, "version", "--format", "{{.Server.Version}}"], capture=True, seconds=12)
            return True
        except Problem:
            return False

    if ready(base):
        return name, base
    if not selected and not os.environ.get("DOCKER_CONTEXT"):
        # 預設的本機引擎已停止時，僅在另一個本機 socket 唯一可用時選用。
        candidates = {}
        for candidate in container.call(["context", "ls", "--format", "{{.Name}}"], capture=True).splitlines():
            if candidate == name:
                continue
            try:
                endpoint = container.engine(candidate)
            except Problem:
                continue
            if endpoint != base and ready(endpoint):
                candidates[endpoint[-1]] = (candidate, endpoint)
        if len(candidates) == 1:
            choice = next(iter(candidates.values()))
            print("偵測到可用的本機 Docker", choice[0], flush=True)
            return choice
    raise Problem("Docker 未就緒。請啟動本機 Docker Desktop 或 Colima，用 docker context ls 確認 --context。")


def image(base, offline):
    try:
        container.call([*base, "image", "inspect", "--format", "{{.Id}}", container.IMAGE],
                       capture=True, seconds=15)
    except Problem:
        if offline:
            raise Problem("無法使用指定映像。請連網執行 sormdc setup，或先準備指定的 linux/amd64 映像。") from None
        print("準備固定版本的 Python linux/amd64 映像，首次下載需要網路。", flush=True)
        if container.call([*base, "pull", "--platform", "linux/amd64", container.IMAGE], seconds=600):
            raise Problem("映像下載失敗，請確認 Docker 網路後重試。")


def setup(args, probe):
    system = backend()
    services = ("mdc",) if args.mdc_only else ("sor",) if args.sor_only else BOTH
    if system == "windows":
        if services != BOTH or args.sor_sdk or args.mdc_sdk or args.context:
            raise Problem("Windows x64 只需 PySor。請用 sormdc setup 或指定 --sdk。")
    elif args.sdk or args.sor_only and args.mdc_sdk or args.mdc_only and args.sor_sdk:
        raise Problem("請依服務指定 --mdc-sdk 及 --sor-sdk。Mac 不使用 Windows 的 --sdk。")
    if system == rosetta.SYSTEM and args.context is not None:
        raise Problem("Apple Silicon wheel 使用 Rosetta。請移除 --context 或在另一環境安裝通用版。")
    if args.downloads and (args.sdk or args.mdc_sdk or args.sor_sdk):
        raise Problem("請選擇 --downloads 自動尋找，或逐項指定元件路徑。")
    directory = (args.downloads or Path.home() / "Downloads").expanduser()
    if args.downloads and not directory.is_dir():
        raise Problem("--downloads 必須指定存放官方 ZIP 的資料夾。")

    # 重跑時先沿用已驗證的本機副本。傳入任一新路徑則重新核對來源。
    old = None
    if not any((args.downloads, args.sdk, args.mdc_sdk, args.sor_sdk)):
        try:
            prior = current()
            if prior.services == services:
                prior.read()
                old = prior
        except (Problem, OSError):
            pass

    def source(key, explicit):
        if explicit:
            return explicit.expanduser()
        return old.path if old else locate(key, directory)

    context = ""
    if system == "windows":
        files = verified_files(source("win", args.sdk))
    else:
        locations = [source(k, getattr(args, k + "_sdk")) if k in services else None for k in BOTH]
        files = sdk.libraries(*locations)
        if system == rosetta.SYSTEM:
            rosetta.prepare(args.offline, services=services)
        else:
            context, base = choose_context(args.context or (old.context if old else None))
            image(base, args.offline)
    print(f"MATCH | 已核對 {len(files)} 個必要檔案。", flush=True)
    _, changed = install(system, services, context, files, probe)
    print("SETUP OK |", "已儲存設定。" if changed else "沿用已驗證的設定。", "可執行 sormdc doctor。")
    return 0
