"""把已複製的普通資料轉成教學模型的輸入。此檔案不載入 DLL。"""

from typing import Mapping

# 來源為 MDC 0.9.14.9 手冊 §7.17。用於 Deal 群組，不套用至 Basic 或 Depth。
DEAL_BITS = {"Date": 0x1, "Time": 0x2, "LastPrice": 0x4,
             "Volume": 0x200, "TotalVolume": 0x400}


def deal_fields(exist: int, update: int, values: Mapping) -> tuple[dict, set[str]]:
    """只採用有效欄，保留 Update 即使值缺失，交由 Feed 偵測異常。"""
    data = {key: values[key] for key, bit in DEAL_BITS.items() if exist & bit and key in values}
    changed = {key for key, bit in DEAL_BITS.items() if update & bit}
    return data, changed


def task_rows(task: str, columns: list[str], records: list[list[str]]) -> list[dict] | None:
    """消費已辨識帳戶與作業的單一結果表。投影需要的欄，避免帶出識別資料。"""
    wanted = {"QBal": ("MCODE", "BALN"), "QINV": ("OQTY",)}.get(task)
    if (not wanted or len(set(columns)) != len(columns)
            or not set(wanted).issubset(columns)):
        return None
    if any(len(row) != len(columns) for row in records):
        return None
    if "MSG" in columns:
        msg = columns.index("MSG")
        if any(not isinstance(row[msg], str) or row[msg].strip() for row in records):
            return None
    indexes = {key: columns.index(key) for key in wanted}
    return [{key: row[i] for key, i in indexes.items()} for row in records]
