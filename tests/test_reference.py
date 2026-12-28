"""介面目錄的結構、使用範圍及課文指令。只剖析參數，不執行課文連線。"""

import ast
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import re
import shlex
import tempfile
import unittest
from unittest.mock import patch

from bars import __main__ as bars
from live import __main__ as live
from live.records import TASKS as ALLOWED
from live.usage import planned
from maclab import __main__ as maclab
from reference import __main__ as cli, check
from reference.catalog import DISABLED, ENTRIES, KINDS, LEVELS, USED, find
from reference.signatures import SIGNATURES
from reference.topics import TABLES, TASKS
from web.reference import directory

ROOT = Path(__file__).resolve().parents[1]


class ReferenceTest(unittest.TestCase):
    def test_complete_baselines(self):
        self.assertEqual(len(ENTRIES), 170)
        self.assertEqual(len({e.name.casefold() for e in ENTRIES}), len(ENTRIES))
        self.assertEqual(len({e.anchor for e in ENTRIES}), len(ENTRIES))
        for api, expected in (
            ("MDC", dict(call=26, event=7, python=4, state=12, code=13)),
            ("SOR", dict(call=53, event=9, python=5, table=16, message=4, task=9, state=11, result=1))
        ):
            self.assertEqual(Counter(x.kind for x in find(api=api)), expected)
        self.assertEqual(Counter(key.split(":")[0] for key in TABLES), dict(REQ=6, RPT=6, ORD=2, DDS=2))
        self.assertEqual(set(KINDS), {e.kind for e in ENTRIES})
        self.assertEqual(set(LEVELS), {e.level for e in ENTRIES})
        for e in ENTRIES:
            self.assertTrue(e.note and e.args and e.source and e.result)
            self.assertTrue((ROOT / "docs" / (e.page + ".md")).is_file(), e.page)

    def test_index_agrees_with_native_calls_and_task_whitelist(self):
        called = set()
        for name in ("live/sor.py", "live/mdc.py", "bars/native.py"):
            source = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            for node in ast.walk(source):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr.startswith(("CSor", "mdca_")):
                        called.add(node.func.attr)
        self.assertEqual(called, {i.name for i in find(kind="call", level="used")})
        self.assertEqual(set(ALLOWED), {i.name for i in find(kind="task", level="used")})
        self.assertEqual(set(ALLOWED), {"QBal", "QINV", "QBalF", "QINVF", "QOpnPosF",
                                        "QYINVF", "QYOpnPosF", "QOIF", "QHOIF"})
        self.assertEqual([e.name for e in find(kind="message", level="used")], ["0x80"])
        self.assertTrue(USED.isdisjoint(DISABLED))
        self.assertFalse(set(TABLES) & USED)
        for key in DISABLED:
            self.assertEqual(find(key)[0].level, "off")
        self.assertEqual(len(TASKS), 9)
        self.assertEqual(find("QmgCommInfo")[0].kind, "result")

    def test_lookup_exact_keywords_or_numeric_context(self):
        self.assertEqual([e.name for e in find("qinv")], ["QINV"])
        self.assertEqual([e.name for e in find("SOR OQTY")], ["QINV"])
        self.assertEqual(find("3", api="MDC")[0].name, "Mdca_CS_Connected")
        self.assertEqual(find("3", api="SOR")[0].name, "SorClientState_ApReady")
        for code in ("-9", "−9", "－9"):
            self.assertEqual(find(code)[0].name, "Mdca_R_RequestDenied")
        self.assertEqual(find("mdca_quotation_request", api="SOR"), [])
        self.assertEqual(len(find("mdca_quotation",kind="call")), 3)

    def test_no_connection_or_credential_prompt(self):
        with (patch("socket.socket.connect", side_effect=AssertionError),
              patch("builtins.input", side_effect=AssertionError),
              patch("live.usage.record", side_effect=AssertionError),
              redirect_stdout(StringIO()) as result):
            for args in ([], ["--api", "sor", "--kind", "task", "--list"], ["-9"], ["0x81"]):
                self.assertEqual(cli.main(args), 0)
            self.assertEqual(cli.main(["nonexistent-entry"]), 1)
            self.assertIn("不執行", result.getvalue())
        for path in (ROOT / "reference").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    imports = [n.name for n in node.names]
                elif isinstance(node, ast.ImportFrom):
                    imports = [node.module or ""]
                else:
                    continue
                self.assertFalse(any(n.split(".")[0] in {
                    "live", "maclab", "ctypes", "socket", "subprocess", "requests", "urllib"
                } for n in imports))

    def test_directory_works_without_javascript(self):
        text = directory()
        self.assertEqual(text.count("<details "), len(ENTRIES))
        self.assertNotIn("<script", text)
        for e in ENTRIES:
            self.assertIn('id="' + e.anchor + '"', text)
            self.assertIn(">" + e.name + "</code>", text)

    def test_header_comparison_spots_argument_and_return_drift(self):
        m = "typedef Mdca_Result (MdcApi *libmdca_connection_close) (Mdca_Handle handle);"
        s = "SorApi_DECL bool SorApi_CALL CSorClient_SendSorRequest (C& client, int msgCode, char* reqCtx, unsigned reqLen);"
        self.assertEqual(check.native(m, "MDC")["mdca_connection_close"],
                         SIGNATURES["MDC"]["mdca_connection_close"])
        original = check.native("/* ignored */\n" + s, "SOR")
        self.assertEqual(original["CSorClient_SendSorRequest"], SIGNATURES["SOR"]["CSorClient_SendSorRequest"])
        for t in (s.replace("bool", "int"), s.replace("client, int msgCode", "msgCode, int client")):
            self.assertEqual(check.compare(original, check.native(t, "SOR"))["差異"], ["CSorClient_SendSorRequest"])
        self.assertEqual(check.compare(original, {})["缺少"], ["CSorClient_SendSorRequest"])
        with self.assertRaises(ValueError):
            check.native(m + "\n" + m, "MDC")

    def test_untrusted_files_do_not_execute(self):
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(StringIO()) as result:
            path = Path(temp) / "sample"
            path.write_bytes(b"raise RuntimeError('test_private_input')")
            for arg in ("--sor", "--mdc", "--pysor"):
                self.assertEqual(check.main([arg, str(path)]), 2)
            self.assertNotIn("test_private_input", result.getvalue())

    def test_both_platform_command_rows_parse_and_agree_with_budget(self):
        chapter = (ROOT / "docs/commands.md").read_text(encoding="utf-8")
        samples = re.findall(r"\x60{3}(?:powershell|bash)\n(.*?)\n\x60{3}", chapter, re.S)
        self.assertEqual(len(samples), 6)
        for block in samples[2:]:
            counts = []
            for line in block.splitlines():
                if " -m " not in line:
                    continue
                module, *args = shlex.split(line.split(" -m ", 1)[1])
                if module == "live":
                    with patch("sys.argv", ["live", *args]):
                        options = live.options()
                elif module == "maclab":
                    options = maclab.options(args)
                else:
                    self.assertEqual(module, "bars")
                    options = bars.options(args)
                counts.append(planned(options.mode, getattr(options, "task", "both"),
                                      getattr(options, "login_only", False)))
            if block in samples[-2:]:
                self.assertEqual(counts, [1,1,4,2,2,3,7,3,3])
            else:
                self.assertTrue(counts and not any(counts))
