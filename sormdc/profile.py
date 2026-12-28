"""只將核對過的必要元件存到使用者私人目錄。切換設定只替換單一索引。"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import uuid

from live.common import Problem
from live.sdk import FILES, require_windows, verified_files
from maclab import sdk, rosetta

BOTH = ("mdc", "sor")


def backend():
    if rosetta.HELPER_HASH:
        return rosetta.SYSTEM
    if sys.platform == "win32":
        require_windows()
        return "windows"
    if sys.platform in ("darwin", "linux"):
        return "linux-amd64"
    raise Problem("目前支援 Windows x64 以及使用本機 Linux amd64 容器的 Mac。")


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def folder():
    root = Path.home() / ".sor-mdc-guide" / "sdk"
    if linked(root.parent) or linked(root):
        raise Problem("SDK 私人目錄請勿使用符號連結。")
    return root


@dataclass(frozen=True)
class Profile:
    system: str
    services: tuple
    context: str
    name: str

    @property
    def path(self):
        return folder() / self.name

    def validate(self):
        if self.system != backend() or self.services not in (BOTH, ("mdc",), ("sor",)):
            raise Problem("儲存的環境或服務不相符，請重新執行 sormdc setup。")
        if self.system == "windows":
            if self.context or self.services != BOTH:
                raise Problem("Windows 設定異常，請重新執行 sormdc setup。")
        elif self.system == rosetta.SYSTEM:
            if self.context:
                raise Problem("Apple Silicon 環境不接受容器設定。")
        elif not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", self.context):
            raise Problem("本機容器設定錯誤，請重新執行 sormdc setup。")
        if not re.fullmatch("sdk-[a-f0-9]{32}", self.name):
            raise Problem("SDK 目錄識別無效，請重新執行 sormdc setup。")

    def read(self):
        self.validate()
        expected = set(FILES) if self.system == "windows" else (
            ({sdk.MDC} if "mdc" in self.services else set()) |
            (set(sdk.SOR_NAMES) if "sor" in self.services else set()))
        base = self.path
        if linked(base) or not base.is_dir() or {p.name for p in base.iterdir()} != expected:
            raise Problem("SDK 元件缺少或多出檔案，請重新執行 sormdc setup。")
        if any(linked(base / name) or not (base / name).is_file() for name in expected):
            raise Problem("SDK 檔案必須是本機一般檔案。")
        if self.system == "windows":
            return verified_files(base)
        return sdk.libraries(*(base if key in self.services else None for key in BOTH))

    def args(self, services):
        if not set(services) <= set(self.services):
            raise Problem("尚未設定所需服務。請以 sormdc setup 配置兩套元件。")
        if self.system == "windows":
            return ["--sdk", str(self.path)]
        out = ["--context", self.context] if self.context else []
        for key in services:
            out += ["--" + key + "-sdk", str(self.path)]
        return out


def _index():
    return "rosetta.json" if backend() == rosetta.SYSTEM else "active.json"


def current():
    index = folder() / _index()
    # A pre-existing verified Linux SDK can be reused without switching the Docker profile.
    legacy = backend() == rosetta.SYSTEM and not index.exists() and not linked(index)
    if legacy:
        index = folder() / "active.json"
    if not index.exists():
        raise Problem("尚未設定元件，請先執行 sormdc setup。")
    if linked(index) or not index.is_file() or index.stat().st_size > 2048:
        raise Problem("設定檔異常，請重新執行 sormdc setup。")
    try:
        info = json.loads(index.read_bytes())
        if (not isinstance(info, dict) or set(info) != {"schema", "system", "services", "context", "name"}
                or info["schema"] != 1 or not isinstance(info["services"], list)
                or not all(isinstance(info[k], str) for k in ("system", "context", "name"))):
            raise ValueError
        profile = Profile(info["system"], tuple(info["services"]), info["context"], info["name"])
        if legacy:
            if profile.system != "linux-amd64" or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", profile.context):
                raise ValueError
            profile = Profile(rosetta.SYSTEM, profile.services, "", profile.name)
        profile.validate()
        return profile
    except (ValueError, TypeError, RecursionError):
        raise Problem("設定檔無法辨識，請重新執行 sormdc setup。") from None


def install(system, services, context, files, probe):
    root = folder()
    root.parent.mkdir(mode=0o700, exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    if os.name == "posix":
        root.chmod(0o700)
    try:
        old = current()
        same = (system, services, context) == (old.system, old.services, old.context) and old.read() == files
    except (Problem, OSError):
        same = False
    if same and (root / _index()).is_file():
        probe(old)
        return old, False

    # 使用唯一目錄，先試載再切換。其他執行中的程序可以繼續使用舊版本。
    profile = Profile(system, services, context, "sdk-" + uuid.uuid4().hex)
    profile.validate()
    profile.path.mkdir(mode=0o700)
    keep = False
    pending = None
    try:
        for name, raw in files.items():
            if name not in (FILES if system == "windows" else sdk.DIGEST):
                raise Problem("元件不在清單內。")
            with (profile.path / name).open("xb") as out:
                out.write(raw)
        profile.read()
        probe(profile)
        with tempfile.NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as out:
            pending = Path(out.name)
            json.dump({"schema": 1, **vars(profile)}, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(pending, root / _index())
        keep = True
        return profile, True
    finally:
        if pending:
            pending.unlink(missing_ok=True)
        if not keep:
            shutil.rmtree(profile.path, ignore_errors=True)
