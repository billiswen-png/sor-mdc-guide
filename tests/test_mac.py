"""不用 Docker、網路、券商元件或帳戶，重播 Linux 原生回呼並驗證容器界線。"""

from contextlib import redirect_stderr, redirect_stdout
import ctypes as c
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import binding_replay
from live.common import Problem
from live.worker import operate
from maclab import abi, container, sdk, worker
from maclab.__main__ import options


class LinuxReplay(binding_replay.BindingReplay):
    def setUp(self):
        self.m = abi.market_api(Mock())
        self.s = abi.ledger_api(Mock())
        self.market = binding_replay.fake_market(self.m)
        self.sor = binding_replay.fake_sor(self.s)
        self.market.mdca_file_version.return_value = b"0.9.14.10"
        self.m["linux_version"] = b"0.9.14.10"
        self.s["application"] = lambda: (b"DemoApp", b"1.0", b"DEMO")

    def test_independent_probes(self):
        for mdc, sor in ((self.m, None), (None, self.s), (self.m, self.s)):
            with redirect_stdout(StringIO()):
                self.assertEqual(operate(mdc, sor, "probe", 30, "both", False, False, b"TXF", 3), 0)
        self.market.mdca_connection_start.assert_not_called()
        self.sor.CSorClient_Connect.assert_not_called()
        self.sor.CSorClient_SendSorRequest.assert_not_called()

    def test_app_values_are_used(self):
        with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
              redirect_stdout(StringIO())):
            operate(None, self.s, "sor", 30, "both", True, False, b"TXF", 3)
        self.assertEqual(self.sor.CSorClient_Connect.call_args.args[2:5], self.s["application"]())
        self.sor.CSorClient_SendSorRequest.assert_not_called()

    def test_version_drift(self):
        self.market.mdca_file_version.return_value = b"0.9.14.8"
        with self.assertRaises(Problem):
            operate(self.m, None, "probe", 30, "both", False, False, b"TXF", 3)
        self.market.mdca_initial.assert_not_called()

    def test_offsets_and_stride(self):
        abi.check_layout()
        data = bytearray(744 * 2)
        data[744 + 24:744 + 27] = b"SIM"
        rows = (abi.Contract * 2).from_buffer(data)
        self.assertEqual(rows[1].Code, b"SIM")
        self.assertEqual((abi.Deal.Date.offset, abi.Deal.LastPrice.offset,
                          abi.Deal.TotalVolume.offset, c.sizeof(abi.Deal)), (16, 24, 80, 132))


class MacLaunch(unittest.TestCase):
    def test_reject_invalid_options(self):
        for args in ("probe", "both --mdc-sdk q", "mdc --mdc-sdk q --sor-sdk s",
                     "sor --sor-sdk s --task TwfNew", "prepare --login-only",
                     "doctor --sor-sdk s", "mdc --mdc-sdk q --seconds 1"):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                options(args.split())

    def test_local_contexts(self):
        for uri in ("unix:///var/run/docker.sock", f"unix://{Path.home()}/.colima/demo/docker.sock",
                    f"unix://{Path.home()}/.docker/run/docker.sock"):
            self.assertEqual(container.local_socket(uri), uri)
        for uri in ("ssh://remote.invalid", "tcp://localhost:2375", "unix:///tmp/unknown.sock"):
            with self.assertRaises(Problem):
                container.local_socket(uri)

    def test_tmpfs_and_network(self):
        for online, network in ((False, "none"), (True, "bridge")):
            args = container.create_args(online)
            self.assertEqual(args[args.index("--network") + 1], network)
            self.assertEqual(args[args.index("--platform") + 1], "linux/amd64")
            self.assertNotIn("--mount", args)
            self.assertNotIn("--privileged", args)
            self.assertIn("--read-only", args)
            self.assertIn("--tmpfs", args)
            self.assertIn("@sha256:", container.IMAGE)

    def test_session_cleanup(self):
        cid = "a" * 64
        with patch.object(container, "call", return_value=cid) as command:
            with self.assertRaises(KeyboardInterrupt), container.session([], False):
                raise KeyboardInterrupt
            command.assert_called_with(["rm", "--force", cid], capture=True)

    def test_invalid_archive_stops_before_password(self):
        with TemporaryDirectory() as tmp, patch.object(sdk, "zip_password") as secret:
            archive = Path(tmp) / "nonvendor.zip"
            archive.write_bytes(b"invalid")
            with self.assertRaises(Problem):
                sdk.load_sor(archive)
            secret.assert_not_called()
            with self.assertRaises(Problem):
                sdk.load_mdc(archive)

    def test_synthetic_nested_mdc_zip(self):
        # 模擬雙層發行包，旁邊的無關檔案不會被抽取。
        raw = b"mock library"
        inner = BytesIO()
        with tarfile.open(fileobj=inner, mode="w:gz") as tar:
            info = tarfile.TarInfo("lib64/" + sdk.MDC)
            info.size = len(raw)
            tar.addfile(info, BytesIO(raw))
        with TemporaryDirectory() as tmp:
            z = Path(tmp) / "demo.zip"
            with ZipFile(z, "w") as packed:
                packed.writestr(sdk.MDC_TAR, inner.getvalue())
                packed.writestr("extra.txt", b"skip")
            digest = sha256(z.read_bytes()).hexdigest()
            with (patch.dict(sdk.PACKAGES, {"MDC報價1151109": (digest,)}),
                  patch.dict(sdk.DIGEST, {sdk.MDC: sha256(raw).hexdigest()})):
                self.assertEqual(sdk.load_mdc(z), {sdk.MDC: raw})

    def test_sor_long_names_and_package_contents(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            contents = {name: name.encode() for name in sdk.SOR_NAMES}
            for name, original in sdk.SOR_NAMES.items():
                (folder / original).write_bytes(contents[name])
            (folder / "other.txt").write_bytes(b"unrelated")
            hashes = {name: sha256(data).hexdigest() for name, data in contents.items()}
            with patch.dict(sdk.DIGEST, hashes):
                libs = sdk.load_sor(folder)
                self.assertEqual(libs, contents)
                with tarfile.open(fileobj=BytesIO(container.packet(libs))) as tar:
                    expected = set(container.SOURCES) | {"sdk/" + name for name in contents}
                    self.assertEqual(set(tar.getnames()), expected)
                (folder / sdk.SOR_NAMES[sdk.SOR]).write_bytes(b"changed")
                with self.assertRaises(Problem):
                    sdk.load_sor(folder)

    def test_sor_zip_path_and_selection(self):
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "教學 ZIP.zip"
            files = {k: k.encode() for k in sdk.SOR_NAMES}
            with ZipFile(archive, "w") as z:
                for name, full in sdk.SOR_NAMES.items():
                    z.writestr(sdk.SOR_DIR + full, files[name])
                z.writestr(sdk.SOR_DIR + sdk.SOR, b"short link")
            hashes = {key: sha256(raw).hexdigest() for key, raw in files.items()}
            sha = sha256(archive.read_bytes()).hexdigest()
            with (patch.dict(sdk.PACKAGES, {"SorAPI-20231208": (sha,)}),
                  patch.dict(sdk.DIGEST, hashes),
                  patch.object(sdk, "zip_password", return_value=b"demo") as prompt):
                self.assertEqual(sdk.load_sor(archive), files)
                prompt.assert_called_once_with()

    def test_prompt_rejects_control_characters(self):
        with (patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True),
              patch("getpass.getpass", return_value="wrong\nid"), redirect_stdout(StringIO()) as out,
              patch.object(out, "isatty", return_value=True), self.assertRaises(Problem)):
            worker.application()
