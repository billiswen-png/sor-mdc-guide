"""從已驗證的 PySor 發行包選取兩份 ctypes 宣告及五個 DLL。"""

from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import runpy
import sysconfig
from zipfile import ZipFile

from lab.sdk import PACKAGES
from .common import Problem

FILES = {
    "PySorApiC.py": "2f9d08f52cce353985af447e78aa5ba0760e97e001d2644c94223d733bb76ac0",
    "PyMdcApiC.py": "c452e008fa4ab3887058cb976cbe274fd17f88107675f36e6ba4fe076c15f54c",
    "SorApi.dll": "74a617e2a185c7e3beb3736ba0239f0ec1c502cf67919d1b0a9ad5dbcfd06fab",
    "libMDCApi.dll": "a98db6bbca201797eecb0eef6e43dab9e0470dcc442101cffa4cc7803e59da20",
    "libns.dll": "5b808b12dc443724c4f9797b4dbd91cbc0add04543ab148d8cab5a61c8434172",
    "msvcp100.dll": "934d882efd3c0f3f1efbc238ef87708f3879f5bb456d30af62f3368d58b6aa4c",
    "msvcr100.dll": "ae3cb6c6afba9a4aa5c85f66023c35338ca579b30326dd02918f9d55259503d5",
}


def verified_files(path, *, market_only=False):
    """先核對，再從記憶體中的同一份內容取檔，不整包解壓。"""
    if path.is_dir():
        data = {}
        for name in FILES:
            if market_only and name in ("SorApi.dll", "PySorApiC.py"):
                continue
            file = path / name
            if not file.is_file() or file.stat().st_size > 16 * 1024**2:
                raise Problem(f"缺少或無法使用 {name}，請指定原始 PySor ZIP 或其解壓目錄。")
            data[name] = file.read_bytes()
    else:
        if not path.is_file() or path.stat().st_size > 32 * 1024**2:
            raise Problem("找不到 PySor 原始 ZIP，請檢查路徑與下載項目。")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != PACKAGES["PySor"][0]:
            raise Problem("REVIEW 請核對官網 PySor 版本。不可混用獨立的 SorAPI 或 MDC ZIP。")
        with ZipFile(BytesIO(raw)) as archive:
            data = {name: archive.read(name) for name in FILES
                    if not market_only or name not in ("SorApi.dll", "PySorApiC.py")}
    for name, content in data.items():
        if sha256(content).hexdigest() != FILES[name]:
            raise Problem(f"REVIEW {name} 與教材核對版本不同，停止載入。")
    return data


def require_windows():
    if os.name != "nt" or sysconfig.get_platform() != "win-amd64":
        raise Problem("此版官方 PySor 需要 Windows x64 Python。其他平台可跑 check 和離線課程。")


@contextmanager
def bindings():
    require_windows()
    root = Path.cwd()
    verified_files(root)
    # 原廠宣告以 ./ 載入 DLL。工作目錄僅有七個核對過的檔案。
    with os.add_dll_directory(str(root)):
        mdc = runpy.run_path(str(root / "PyMdcApiC.py"))
        sor = runpy.run_path(str(root / "PySorApiC.py"))
        yield mdc, sor
