"""離線比對公開宣告的名稱、參數順序與回傳型別。絕不匯入 SDK 或連線。"""

import argparse
import ast
from pathlib import Path
import re
import sys
from zipfile import BadZipFile, ZipFile

from lab.sdk import inspect_zip


def names(args):
    """只辨識本版標頭的簡單參數。無法辨識的宣告不應猜成無參數。"""
    if args.strip() in ("", "void"):
        return ""
    tokens = []
    for part in args.split(","):
        match = re.search(r"([A-Za-z_]\w*)\s*$", part)
        if not match:
            raise ValueError("不支援此宣告")
        tokens.append(match[1])
    return ", ".join(tokens)


def native(text, api):
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    if api == "MDC":
        pattern = (r"typedef\s+(\w+)\s*\(\s*(?:MdcApi|MdcCallback)\s*\*\s*"
                   r"(?:lib)?(mdcal?_\w+)\s*\)\s*\(([^)]*)\)\s*;")
        found = re.findall(pattern, text)
    else:
        found = re.findall(r"SorApi_DECL\s+([ \w*]+?)\s+SorApi_CALL\s+(CSor\w+)\s*\(([^)]*)\)\s*;", text)
        found += re.findall(r"(void)\s*\(\s*(?:SorApi_CALL\s*)?\*(OnSor\w+)\)\s*\(([^)]*)\)\s*;", text)
    if not found or len(found) != len({key for _, key, _ in found}):
        raise ValueError("無法識別標頭或名稱重複")
    return {key: (names(args), ret) for ret, key, args in found}


def python_methods(path):
    """用 AST 靜態檢查受支援的原始 ZIP 中兩個高階類別。"""
    if inspect_zip(path)[0] != 0:
        raise ValueError("請先檢查原始 PySor ZIP")
    methods = {}
    with ZipFile(path) as z:
        for name in ("MdcClient", "SorClient"):
            entry, = [p for p in z.infolist() if Path(p.filename).name == "Py" + name + ".py"]
            if entry.file_size > 1_000_000:
                raise ValueError("檔案超過教學範圍")
            tree = ast.parse(z.read(entry))
            cls, = [v for v in tree.body if isinstance(v, ast.ClassDef) and v.name == name]
            for fn in cls.body:
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and not fn.name.startswith("_"):
                    params = ", ".join(p.arg for p in fn.args.args[1:])
                    methods[name + "." + fn.name] = (params, "async" if isinstance(fn, ast.AsyncFunctionDef) else "def")
    return methods


def compare(expected, actual):
    both = expected.keys() & actual.keys()
    return {"新增": sorted(actual.keys() - expected.keys()), "缺少": sorted(expected.keys() - actual.keys()),
            "差異": sorted(k for k in both if actual[k] != expected[k])}


def main(argv=None):
    from .signatures import SIGNATURES

    parser = argparse.ArgumentParser(description="離線核對函式與事件，不載入 DLL、不送出電文。")
    parser.add_argument("--mdc", type=Path, help="Linux 版 inc/mdcapi.h")
    parser.add_argument("--sor", type=Path, help="已合法解壓的 SorApi.h")
    parser.add_argument("--pysor", type=Path, help="Windows PySor 原始 ZIP")
    args = parser.parse_args(argv)
    if not any(vars(args).values()):
        parser.error("請指定至少一份檔案。")
    rc = 0
    for option, path in vars(args).items():
        if path is None:
            continue
        key = option.upper()
        try:
            path = path.expanduser()
            if option == "pysor":
                items = python_methods(path)
            else:
                if not path.is_file() or path.stat().st_size > 2_000_000:
                    raise ValueError("請指定正確版本的標頭")
                items = native(path.read_bytes().decode("latin1"), key)
            diff = compare(SIGNATURES[key], items)
            if any(diff.values()):
                print(key, "REVIEW", " ".join(f"{k} {len(v)}" for k, v in diff.items()))
                # 不顯示未知檔案中任意新增的字串。
                print("需複核的既知名稱", " ".join(diff["缺少"] + diff["差異"]))
                rc = 2
            else:
                print(key, "MATCH", len(items))
        except (ValueError, SyntaxError, OSError, BadZipFile, RuntimeError, EOFError, KeyError):
            print(key, "REVIEW 請核對格式與版本。")
            rc = 2
    print("未驗證 ABI、實際載入、帳戶授權或伺服器行為。")
    return rc


if __name__ == "__main__":
    sys.exit(main())
