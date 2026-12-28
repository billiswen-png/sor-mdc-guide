"""不載入 SDK 的管線測試。保留真正的 ctypes 回呼、JSON 傳輸與解訂閱流程。"""

from contextlib import nullcontext
import ctypes as c
from pathlib import Path
import sys
from unittest.mock import Mock

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "tests")]

from binding_replay import fake_market
from bars import worker
from tests.fixtures import demo
from maclab.abi import market_api


def simulate():
    module = market_api(Mock())
    api = fake_market(module)
    api.mdca_file_version.return_value = b"0.9.14.10"
    api.mdca_history_unsubscribe.return_value = 0
    follow = sys.argv[1] == "follow"

    def respond(handle, argument):
        if bool(argument._obj.Realtime) != follow:
            return -4
        listener = api.mdca_connection_create.call_args.args[0]._obj
        batches = demo.batches()
        if follow:
            # 換分之後，另一批才有新的成交量。再重播一次測試去重。
            update = [*batches[-1][2][-1][:-2], 3, 0x12]
            batches.append(("更新", "", [update, update]))
        for _, _, batch in (batches[1:] if follow else batches[:1]):
            rows = (module["MdcsCandlestick"] * len(batch))()
            for data, fields in zip(rows, batch):
                (data.Date, data.Time, data.OpenPrice, data.HighestPrice, data.LowestPrice,
                 data.ClosePrice, data.TotalVolume, data.Status) = fields
            reply = module["MdcsHistoryResponse"](RespDataType=3, pData=c.addressof(rows), Count=len(rows))
            listener.history_response(handle, argument, c.byref(reply))
        return 0

    api.mdca_history_request.side_effect = respond
    worker.bindings = lambda: nullcontext(module)
    result = worker.main()
    if result == 0:
        api.mdca_history_request.assert_called_once()
        if follow:
            api.mdca_history_unsubscribe.assert_called_once_with(11, 101)
        else:
            api.mdca_history_unsubscribe.assert_not_called()
        api.mdca_connection_close.assert_called_once_with(11)
    return result


if __name__ == "__main__":
    raise SystemExit(simulate())
