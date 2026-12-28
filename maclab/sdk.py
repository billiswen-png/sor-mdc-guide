"""只讀取已比對的 Linux x86-64 檔案。永遠不會整包解壓或執行官方範例。"""

from getpass import GetPassWarning, getpass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import tarfile
import warnings
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

from lab.sdk import PACKAGES
from live.common import Problem

MDC = "libMDCApi.so"
SOR = "libSorApi.so.0"
DIGEST = {
    MDC: "372bed255780dffe040f47f356d7a7af7aa8d9528cd38d1c252b49973e8bead4",
    SOR: "3d9a1f93369c2f8c3e6332f7eb41279c9e5404763813f15c27c0a5bc7c2ea125",
    "libns.so.0": "b4617c1d6c9370fdbcb9f42b9c55533bf04ffbc66359eaa0162428c3a8a3272f",
    "libccgnu2-1.3.so.1": "3053b4622df3f7936f9714f1a2e2802b2bdf00e471dc9cfbcd95793d1d19ea9c",
}
SOR_NAMES = {SOR: "libSorApi.so.0.0.1", "libns.so.0": "libns.so.0.0.1",
             "libccgnu2-1.3.so.1": "libccgnu2-1.3.so.1.0.5"}
SOR_DIR = "SorAPI.20231208/SorAPI.20170829/Linux Sample/C++-64/"
MDC_TAR = "mdcapi_0.9.14.10/mdcapi_0.9.14.10/mdcapi_linux_0.9.14.10.tar.gz"


def validate(name, raw):
    if sha256(raw).hexdigest() != DIGEST[name]:
        raise Problem(f"REVIEW {name} 與本課 Linux x86-64 版本不同。")
    return raw


def checked_zip(path, label):
    if not path.is_file() or not 0 < path.stat().st_size <= 64 * 1024**2:
        raise Problem(f"找不到適用的 {label} ZIP 或解壓資料夾。")
    data = path.read_bytes()
    if sha256(data).hexdigest() != PACKAGES[label][0]:
        raise Problem(f"REVIEW 請核對官網的 {label} 原始 ZIP，勿重新壓縮或使用 Windows PySor。")
    return ZipFile(BytesIO(data))


def from_folder(path, name, choices):
    for rel in choices:
        item = path / rel
        if item.is_file() and 0 < item.stat().st_size <= 20 * 1024**2:
            return validate(name, item.read_bytes())
    raise Problem(f"缺少 {name}。請指定含完整 Linux 程式庫的資料夾。")


def load_mdc(path):
    if path.is_dir():
        return {MDC: from_folder(path, MDC, [MDC, f"lib64/{MDC}"])}
    with checked_zip(path, "MDC報價1151109") as z:
        with tarfile.open(fileobj=BytesIO(z.read(MDC_TAR)), mode="r:gz") as tar:
            entry = tar.getmember("lib64/" + MDC)
            if not entry.isfile():
                raise Problem("無法選取 MDC Linux 元件。")
            return {MDC: validate(MDC, tar.extractfile(entry).read())}


def zip_password():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Problem("請在私人終端機輸入 SOR 壓縮檔密碼，或指定已解壓的資料夾。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        secret = getpass("永豐提供的 SorAPI ZIP 解壓密碼（勿輸入交易密碼，不回顯） ")
    if not secret:
        raise Problem("未輸入解壓密碼，請向券商取得。")
    return secret.encode("utf-8")


def load_sor(path):
    if path.is_dir():
        return {name: from_folder(path, name, [long, name])
                for name, long in SOR_NAMES.items()}
    with checked_zip(path, "SorAPI-20231208") as z:
        password = zip_password()
        try:
            return {name: validate(name, z.read(SOR_DIR + long, pwd=password))
                    for name, long in SOR_NAMES.items()}
        except (RuntimeError, BadZipFile, ZlibError) as exc:
            raise Problem("無法開啟 SorAPI。請核對解壓密碼或指定已解壓的 C++-64 目錄。") from exc
        finally:
            del password


def libraries(mdc: Path | None, sor: Path | None):
    files = {}
    if mdc:
        files.update(load_mdc(mdc))
    if sor:
        files.update(load_sor(sor))
    return files
