"""辨識官網下載的原始 ZIP。純本機比對，不解壓、不載入、不要求密碼。"""

from hashlib import file_digest
from pathlib import Path
from zipfile import BadZipFile, ZipFile

PACKAGES = {
    "PySor": (
        "ebde8583269e695c4a1291810119612d9a921fef5979892dc56214b3f64756b4",
        {"PyMdcClient.py", "PySorClient.py", "PySorConsole.py", "libMDCApi.dll", "SorApi.dll"},
        "Windows x64 範例。PySorConsole.py 含送單呼叫，請勿直接執行。",
    ),
    "SorAPI-20231208": (
        "60939ec734ba0d81e0dba454ba6bd30a0d307b73851d0bb5b26f8cb072ff12f5",
        {"SorApi_C#_V1R6.docx", "SorApi.h", "SorApi.dll"},
        "內含需授權解壓的檔案。請向官方取得開啟方式。",
    ),
    "MDC報價1151109": (
        "1ce72682a86d73812decdf167b74742f74c720c6b1dd886298bbee709295637b",
        {"mdcapi_win_0.9.14.10.7z", "mdcapi_linux_0.9.14.10.tar.gz"},
        "套件標示 0.9.14.10，手冊標示 0.9.14.9。實際載入版本另查。",
    ),
}


def inspect_zip(path: Path) -> tuple[int, str]:
    try:
        if not path.is_file() or path.stat().st_size > 128 * 1024 * 1024:
            return 2, "ERROR 請提供本機原始 ZIP，大小需在 128 MiB 以內。"
        with path.open("rb") as fp:
            digest = file_digest(fp, "sha256").hexdigest()
            with ZipFile(fp) as archive:
                names = {i.filename.split("/")[-1] for i in archive.infolist()}
    except (OSError, ValueError, BadZipFile, NotImplementedError):
        return 2, "ERROR 無法讀取 ZIP，請核對路徑及檔案格式。"
    for name, (expected, required, note) in PACKAGES.items():
        if required <= names:
            if digest != expected:
                return 1, f"REVIEW 結構類似 {name}，內容與教材版本不同，請對照官方來源。"
            return 0, f"MATCH {name}｜{note}"
    return 1, "REVIEW 無法辨識版本，請使用官方原始 ZIP。"
