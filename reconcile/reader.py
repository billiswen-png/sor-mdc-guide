"""CSV 與 Excel Open XML 的唯讀資料列。只取文字及原始數值，不執行公式或外部連結。"""

import codecs
import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
import posixpath
import re
from xml.etree import ElementTree as ET
import zipfile
import zlib

from live.common import Problem

MAX_FILE = 16 * 1024 * 1024
MAX_ROWS, MAX_COLS = 50000, 256
BAD = "\x00INVALID"


@dataclass(frozen=True)
class Grid:
    rows: list
    kind: str
    epoch: int = 0
    sheet: int = 0


def letter(index):
    result = ""
    while index:
        index, n = divmod(index - 1, 26)
        result = chr(65 + n) + result
    return result


def number(label):
    if not isinstance(label, str) or not re.fullmatch("[A-Z]{1,2}", label):
        raise Problem("欄位請用 A 到 IV 的欄號。")
    n = 0
    for char in label:
        n = n * 26 + ord(char) - 64
    if n > MAX_COLS:
        raise Problem("超出 256 欄，請先另存沖銷明細區。")
    return n


def delimited(raw, encoding, separator):
    if encoding == "auto":
        if raw.startswith((codecs.BOM_UTF16_BE, codecs.BOM_UTF16_LE)):
            encoding = "utf-16"
        else:
            try:
                raw.decode("utf-8-sig")
                encoding = "utf-8-sig"
            except UnicodeDecodeError:
                encoding = "cp950"
    if encoding == "utf-8":
        encoding = "utf-8-sig"
    try:
        text = raw.decode(encoding)
    except UnicodeError:
        raise Problem("無法解碼，請確認編碼或另存 CSV UTF-8。") from None
    if "\x00" in text:
        raise Problem("CSV 含二進位內容或編碼錯誤。")
    delimiters = {"comma": ",", "tab": "\t", "semicolon": ";"}
    if separator == "auto":
        sample = text.splitlines()[:80]
        # 依多欄列的數量判斷，避免金額的千分位符干擾。
        separator = max(delimiters, key=lambda k: (
            sum(line.count(delimiters[k]) >= 9 for line in sample),
            max((line.count(delimiters[k]) for line in sample), default=0)))
    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiters[separator], strict=True)
    rows = []
    while True:
        start = reader.line_num + 1
        row = next(reader, None)
        if row is None:
            break
        if len(row) > MAX_COLS or reader.line_num > MAX_ROWS:
            raise Problem("超過 50,000 行或 256 欄，請依明細區分檔。")
        rows.append((start, row))
    return Grid(rows, f"CSV/{encoding}/{separator}")


def xml(z, path):
    if path not in z.namelist():
        raise Problem("找不到 Excel 活頁簿必要元件。")
    data = z.read(path)
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)", data, re.I) or b"\x00" in data:
        raise Problem("不支援含特殊實體或非 UTF-8 的工作表。")
    return ET.fromstring(data)


def rich_text(element):
    return "".join(e.text or "" for c in element for e in
                   ([c] if c.tag.endswith("}t") else c.findall("./{*}t") if c.tag.endswith("}r") else []))


def cell_value(c, strings):
    if c.find("./{*}f") is not None:
        return BAD
    kind = c.get("t", "n")
    value = c.findtext("./{*}v", "")
    if kind == "inlineStr":
        inline = c.find("./{*}is")
        return rich_text(inline) if inline is not None else ""
    if kind == "s":
        if not value.isascii() or not value.isdecimal() or int(value) >= len(strings):
            return BAD
        return strings[int(value)]
    if kind == "n" and value:
        # 標記原生數值。帳號與商品代碼若是數值型別，無法還原格式裡的前導零。
        return "\x00N" + value
    return value if kind in ("str", "d", "n") else BAD


def workbook(raw, selected=None):
    with zipfile.ZipFile(BytesIO(raw)) as z:
        members = z.infolist()
        if (len(members) > 1500 or len(set(z.namelist())) != len(members)
                or sum(f.file_size for f in members) > 64 * 1024 * 1024
                or any(f.flag_bits & 1 or f.file_size > 32 * 1024 * 1024
                       or f.filename.lower().endswith("vbaproject.bin") for f in members)):
            raise Problem("Excel 檔案加密、過大、含巨集或有重複項目。請另存純值 .xlsx。")
        book = xml(z, "xl/workbook.xml")
        props = book.find("./{*}workbookPr")
        epoch = 1904 if props is not None and props.get("date1904", "0") in ("true", "1") else 1900
        sheets = book.findall("./{*}sheets/{*}sheet")
        choices = [(i, s) for i, s in enumerate(sheets, 1)
                   if selected is None or s.get("name") == selected]
        if len(choices) != 1:
            raise Problem(f"共 {len(sheets)} 個工作表，請用 --sheet 精確指定一張沖銷明細表。")
        index, sheet = choices[0]
        if sheet.get("state", "visible") != "visible":
            raise Problem("選到隱藏工作表，請先在 Excel 核對。")
        rid = next((v for k, v in sheet.attrib.items() if k.endswith("}id")), None)
        rels = xml(z, "xl/_rels/workbook.xml.rels")
        targets = [r.get("Target", "") for r in rels if rid and r.get("Id") == rid
                   and r.get("TargetMode", "Internal") == "Internal"
                   and r.get("Type", "").endswith("/worksheet")]
        if len(targets) != 1:
            raise Problem("Excel 工作表連結異常。")
        path = posixpath.normpath(posixpath.join("xl", targets[0])).lstrip("/")
        if not path.startswith("xl/worksheets/"):
            raise Problem("無法安全選取工作表。")
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = [rich_text(si) for si in xml(z, "xl/sharedStrings.xml").findall("./{*}si")]
        rows = []
        sheet_xml = xml(z, path)
        last = total = 0
        for r in sheet_xml.iterfind("./{*}sheetData/{*}row"):
            n = int(r.get("r", last + 1))
            if not last < n <= MAX_ROWS:
                raise Problem("Excel 列號異常或超過 50,000，請先擷取明細區。")
            last = n
            cells = []
            for c in r.findall("./{*}c"):
                coord = re.fullmatch(r"([A-Z]{1,2})([0-9]+)", c.get("r", ""))
                if not coord or int(coord[2]) != n or number(coord[1]) <= len(cells):
                    raise Problem("Excel 欄位位置異常或超過範圍。")
                col = number(coord[1])
                cells.extend([""] * (col - len(cells) - 1))
                value = cell_value(c, strings)
                total += len(value)
                if total > 32 * 1024 * 1024:
                    raise Problem("工作表文字過多，請擷取需要的區間。")
                cells.append(value)
            rows.append((n, cells))
        return Grid(rows, "XLSX", epoch, index)


def read_grid(path, raw, args):
    try:
        if path.suffix.lower() == ".xlsx":
            return workbook(raw, args.sheet)
        if path.suffix.lower() in (".csv", ".tsv"):
            return delimited(raw, args.encoding, args.separator)
    except (csv.Error, ValueError, IndexError, KeyError, RuntimeError, OSError,
            ET.ParseError, zipfile.BadZipFile, zlib.error, LookupError, NotImplementedError):
        raise Problem("讀取失敗。請確認欄位分隔、檔案完整且未加密，並以原軟體另存純值。") from None
    raise Problem("請提供 .csv、.tsv 或 .xlsx。舊版 .xls、.xlsm 請先另存不含巨集的 .xlsx。")
