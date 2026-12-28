"""每次登入後明選帳戶及一項作業，僅列狀態及筆數。"""

import argparse

import sormdc

TASKS = ("QBal", "QINV", "QBalF", "QINVF", "QOpnPosF", "QYINVF", "QYOpnPosF", "QOIF", "QHOIF")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--currency", choices=("USD", "NTD", "JPY", "HKD", "ALL"), default="")
    parser.add_argument("--start", default="", help="QHOIF 成交起日 YYYY-MM-DD")
    parser.add_argument("--end", default="", help="QHOIF 成交迄日 YYYY-MM-DD")
    opts = parser.parse_args()
    if (opts.task == "QBalF") != bool(opts.currency):
        parser.error("只有 QBalF 需要 --currency。")
    if (opts.task == "QHOIF") != bool(opts.start or opts.end) or bool(opts.start) != bool(opts.end):
        parser.error("只有 QHOIF 需要 --start 和 --end。")

    with sormdc.Client() as api:
        accounts = api.login("sor")
        foreign = opts.task not in ("QBal", "QINV")
        choices = [a for a in accounts if (a.foreign if foreign else a.domestic)]
        if not choices:
            raise SystemExit("沒有符合該市場資格的帳戶，未送出查詢。")
        for i, account in enumerate(choices, 1):
            print(i, account.label, "國內" if account.domestic else "", "國外" if account.foreign else "")
        v = input("請核對市場及帳戶，輸入編號。無法辨識請直接按 Enter ").strip()
        if not v.isdecimal() or not 1 <= int(v) <= len(choices):
            raise SystemExit("已停止，未送出帳務查詢。")
        acc = choices[int(v) - 1]
        if sum(a.label == acc.label for a in choices) != 1:
            raise SystemExit("遮蔽後無法區分帳戶，請先向券商確認。")
        if opts.task in ("QBal", "QBalF"):
            result = api.sor.equity(acc, currency=opts.currency)
        elif opts.task in ("QINV", "QINVF"):
            result = api.sor.positions(acc, foreign=foreign)
        else:
            result = api.sor.query(opts.task, acc, start=opts.start, end=opts.end)
        print(result.task, result.status)
        if result.status == "PARSED":
            print("已通過欄位檢查", len(result.rows), "筆。")
            if result.review_dates:
                print("DATE_REVIEW　請逐筆核對成交日與平倉成交日。")
        else:
            print("請依診斷表確認資料範圍與權限，勿將此狀態當成零餘額或零部位。")


if __name__ == "__main__":
    try:
        main()
    except sormdc.Error as exc:
        raise SystemExit(str(exc)) from None
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("已取消。") from None
