"""封裝、個人設定、離線試載及服務路由。測試不登入或讀取券商資料。"""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from live.common import Problem
from live.usage import planned
from maclab import sdk
from sormdc import cli, configure, profile


class Local(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.work))
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(self.log))
        self.enterContext(patch("sys.stdin.isatty", return_value=False))
        self.enterContext(patch("sormdc.profile.backend", return_value="linux-amd64"))
        self.enterContext(patch("sormdc.configure.backend", return_value="linux-amd64"))
        self.enterContext(patch.dict(os.environ, {"DOCKER_HOST": "", "DOCKER_CONTEXT": ""}))
        self.files = {key: key.encode() for key in sdk.DIGEST}
        self.enterContext(patch.dict(sdk.DIGEST, {k: sha256(v).hexdigest() for k, v in self.files.items()}))
        self.probe = Mock()
        self.sdk = self.work / "private space 測試"
        self.sdk.mkdir()
        for name, value in self.files.items():
            (self.sdk / name).write_bytes(value)

    def save(self):
        return profile.install("linux-amd64", profile.BOTH, "local", self.files, self.probe)[0]

    def test_profile_is_minimal_idempotent_and_portable(self):
        p = self.save()
        raw = (p.path.parent / "active.json").read_text()
        self.assertEqual(set(json.loads(raw)), {"schema", "system", "services", "context", "name"})
        self.assertNotIn(str(self.work), raw)
        self.assertEqual(self.save(), p)
        self.assertEqual(self.probe.call_count, 2)
        self.assertEqual(len(list(p.path.parent.glob("sdk-*"))), 1)
        self.assertEqual(profile.current().read(), self.files)
        if os.name != "nt":
            self.assertEqual(p.path.stat().st_mode & 0o077, 0)

    def test_failed_probe_never_switches_profile(self):
        p = self.save()
        self.probe.side_effect = Problem("failed")
        with self.assertRaises(Problem):
            profile.install("linux-amd64", ("mdc",), "other", {sdk.MDC: self.files[sdk.MDC]}, self.probe)
        self.assertEqual(profile.current(), p)
        self.assertEqual(list(p.path.parent.glob("sdk-*")), [p.path])

    def test_corrupt_or_extra_file_cannot_be_loaded(self):
        p = self.save()
        extra = p.path / "extra"
        extra.write_bytes(b"x")
        with self.assertRaises(Problem):
            p.read()
        extra.unlink()
        (p.path / sdk.MDC).write_bytes(b"x")
        with patch("sormdc.cli.invoke") as invoke:
            self.assertEqual(cli.run_cli(["doctor"]), 2)
            self.assertEqual(cli.run_cli(["mdc"]), 2)
            invoke.assert_not_called()
        self.assertNotEqual(p, self.save())
        self.assertEqual(profile.current().read(), self.files)

    def test_profile_and_component_path_guards(self):
        p = self.save()
        for key, value in (("name", "../"), ("services", ["other"]), ("context", "-H"),
                           ("context", "tcp://remote"), ("schema", 99), ("password", "no")):
            doc = {"schema": 1, **vars(p), key: value}
            (p.path.parent / "active.json").write_text(json.dumps(doc))
            with self.assertRaises(Problem):
                profile.current()
        with self.assertRaises(Problem):
            profile.install("linux-amd64", profile.BOTH, "local", {"../bad": b"x"}, self.probe)
        self.assertFalse((p.path.parent / "bad").exists())

    def test_restrict_to_recognized_names_and_hashes(self):
        q = self.work / "PySor (1).zip"
        q.write_bytes(b"version")
        with self.assertRaises(Problem):
            configure.locate("win", self.work)
        with patch.dict(configure.PACKAGES, {"PySor": (sha256(q.read_bytes()).hexdigest(),)}):
            self.assertEqual(configure.locate("win", self.work), q)
            q.rename(self.work / "other.zip")
            with self.assertRaises(Problem):
                configure.locate("win", self.work)

    def test_setup_and_doctor_no_online_mode(self):
        with patch("sormdc.configure.choose_context", return_value=("local", [])), \
                patch("sormdc.configure.image"), patch("sormdc.cli.choose_context", return_value=("local", [])), \
                patch("sormdc.cli.image"), patch("sormdc.cli.invoke", return_value=0) as invoke:
            self.assertEqual(cli.run_cli(["setup", "--mdc-sdk", str(self.sdk), "--sor-sdk", str(self.sdk)]), 0)
            self.assertEqual(cli.run_cli(["doctor", "--files-only"]), 0)
            self.assertNotIn("DOCTOR OK", self.log.getvalue())
            self.assertEqual(cli.run_cli(["doctor"]), 0)
            self.assertEqual(invoke.call_count, 2)
            for call in invoke.call_args_list:
                self.assertEqual(call.args[2][0], "probe")
                self.assertEqual(planned(call.args[2][0]), 0)
        self.assertIn("DOCTOR OK", self.log.getvalue())
        self.assertNotIn(str(self.sdk), self.log.getvalue())

    def test_missing_and_failed_setup(self):
        self.assertEqual(cli.run_cli(["doctor"]), 2)
        with patch("sormdc.configure.choose_context", return_value=("local", [])), \
                patch("sormdc.configure.image"), patch("sormdc.cli.invoke", return_value=2):
            self.assertEqual(cli.run_cli(["setup", "--mdc-only", "--mdc-sdk", str(self.sdk)]), 2)
        self.assertFalse((profile.folder() / "active.json").exists())
        self.assertNotIn("SETUP OK", self.log.getvalue())

    def test_one_service_and_explicit_setup(self):
        with patch("sormdc.configure.choose_context", return_value=("local", [])), \
                patch("sormdc.configure.image"), patch("sormdc.cli.invoke", return_value=0) as invoke:
            self.assertEqual(cli.run_cli(["setup", "--mdc-only", "--mdc-sdk", str(self.sdk)]), 0)
            self.assertEqual(set(profile.current().read()), {sdk.MDC})
            self.assertEqual(cli.run_cli(["sor", "--task", "QINV"]), 2)
            self.assertEqual(cli.run_cli(["setup", "--sor-only", "--sor-sdk", str(self.sdk)]), 0)
            self.assertEqual(set(profile.current().read()), set(sdk.SOR_NAMES))
            self.assertEqual(cli.run_cli(["mdc"]), 2)
            self.assertEqual(invoke.call_count, 2)

    def test_offline_never_calls_docker_or_requires_setup(self):
        with patch("sormdc.cli.current", side_effect=AssertionError), \
                patch("maclab.container.call", side_effect=AssertionError), \
                patch("sormdc.cli.invoke", return_value=0):
            for op in ("reconcile audit", "reconcile inspect", "reconcile preflight", "reconcile plan",
                       "bars inspect", "bars export", "paper backtest", "paper replay", "study fit",
                       "usage", "monitor", "review", "reference", "lab"):
                self.assertEqual(cli.run_cli(op.split()), 0, op)

    def test_routes_reuse_sdk_and_only_one_service(self):
        p = self.save()
        with patch("sormdc.cli.invoke", return_value=0) as invoke:
            for cmd, service in (("reconcile download", "sor"), ("bars follow", "mdc"), ("paper live", "mdc"),
                                 ("mdc --login-only", "mdc"), ("sor --task QBal", "sor")):
                self.assertEqual(cli.run_cli(cmd.split()), 0)
                argv = invoke.call_args.args[2]
                self.assertIn("--" + service + "-sdk", argv)
                self.assertEqual(argv.count(str(p.path)), 1)
                self.assertIn("local", argv)
            invoke.reset_mock()
            for cmd in ("sor", "mdc --sdk x", "bars history --context=other",
                        "reconcile download --sor-sdk=x", "paper live --mdc-s x"):
                self.assertEqual(cli.run_cli(cmd.split()), 2)
            invoke.assert_not_called()

    def test_windows_requires_only_pysor(self):
        with patch("sormdc.configure.backend", return_value="windows"), \
                patch("sormdc.profile.backend", return_value="windows"), \
                patch("sormdc.configure.verified_files", return_value={"SorApi.dll": b"ok"}), \
                patch("sormdc.profile.verified_files", return_value={"SorApi.dll": b"ok"}), \
                patch("sormdc.profile.FILES", {"SorApi.dll"}), \
                patch("maclab.container.call", side_effect=AssertionError), \
                patch("sormdc.cli.invoke", return_value=0) as invoke:
            self.assertEqual(cli.run_cli(["setup", "--sdk", str(self.sdk)]), 0)
            self.assertEqual(cli.run_cli(["doctor"]), 0)
            self.assertEqual(invoke.call_args.args[0], "live.__main__")
            self.assertEqual(invoke.call_args.args[2][0:2], ["probe", "--sdk"])
            self.assertEqual(cli.run_cli(["setup", "--context", "other"]), 2)

    def test_offline_image_and_pull_when_missing(self):
        with patch("maclab.container.call", side_effect=Problem("missing")) as call:
            with self.assertRaises(Problem):
                configure.image(["local"], True)
            self.assertEqual(call.call_count, 1)
        with patch("maclab.container.call", side_effect=[Problem("missing"), 0]) as call:
            configure.image(["local"], False)
            self.assertIn("pull", call.call_args.args[0])
            self.assertIn("linux/amd64", call.call_args.args[0])

    def test_remote_context_stops_before_image_or_sdk_transfer(self):
        with patch("maclab.container.call", return_value="tcp://remote:2375") as call:
            with self.assertRaises(Problem):
                configure.choose_context("remote")
            self.assertEqual(call.call_count, 1)

    def test_unavailable_local_selects_only_unique_ready_alternative(self):
        with patch("maclab.container.engine", side_effect=lambda name: [name]), \
                patch("maclab.container.call", side_effect=["main", Problem("off"), "main\nlocal", "ok"]):
            self.assertEqual(configure.choose_context(None), ("local", ["local"]))
        with patch("maclab.container.engine", side_effect=lambda name: [name]), \
                patch("maclab.container.call", side_effect=["main", Problem("off"), "main\na\nb", "ok", "ok"]):
            with self.assertRaises(Problem):
                configure.choose_context(None)
