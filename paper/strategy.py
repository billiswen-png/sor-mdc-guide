"""第 16 課。只接收截至這次收盤的資料，輸出希望下一分鐘持有的口數。"""


def target(closes, fast, slow):
    if len(closes) < slow:
        return None  # 還在暖機
    # 交叉相乘比較兩個平均值，避免小數除法。
    short_sum = sum(closes[-fast:])
    long_sum = sum(closes[-slow:])
    difference = short_sum * slow - long_sum * fast
    if difference > 0:
        return 1
    if difference < 0:
        return -1
    return 0
