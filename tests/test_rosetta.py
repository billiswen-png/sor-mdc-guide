"""Offline tests of routing, package integrity and the private console."""

from contextlib import redirect_stdout
import hashlib
from io import BytesIO, StringIO
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from live.common import Problem
from maclab import rosetta, sdk
from sormdc import configure, profile


class RosettaTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(redirect_stdout(StringIO()))

    def test_file_filter(self):
        for name in ("../x", "usr/local/lib/python3.13/../etc/secret.py", "/usr/local/bin/python3.13",
                     "usr/local/lib/python3.13/site-packages/pkg/entry.py", "usr/local/bin/pip",
                     "usr/lib/x86_64-linux-gnu/unrelated.so", "usr/lib/x86_64-linux-gnu//libc.so.6"):
            self.assertIsNone(rosetta.destination(name))
        self.assertEqual(rosetta.destination("usr/lib/x86_64-linux-gnu/libffi.so.8.1.2"),
                         "lib/x86_64-linux-gnu/libffi.so.8")
        self.assertEqual(rosetta.destination(rosetta.PYTHON), rosetta.PYTHON)

    def test_no_network_or_fallback_for_bad_cache(self):
        self.enterContext(patch.object(rosetta, "cache", return_value=self.home))
        digest = hashlib.sha256(b"expected").hexdigest()
        with patch.object(rosetta, "check_host"), patch.object(rosetta, "LAYERS", [(digest, 8)]), \
                patch.object(rosetta, "_get") as fetch:
            layer = rosetta.cache() / digest
            for data in (b"smaller", b"modified", b"expected"):
                layer.write_bytes(data)
                if data == b"expected":
                    rosetta.prepare(offline=True)
                else:
                    with self.assertRaises(Problem):
                        rosetta.prepare(offline=True)
            fetch.assert_not_called()
            layer.unlink()
            fetch.side_effect = [b'{"token":"public"}', b"modified"]
            with self.assertRaises(Problem):
                rosetta.prepare(offline=False)
            self.assertFalse(layer.exists())

    def test_sor_runtime_is_separate_and_never_falls_back_to_mdc(self):
        lib = "usr/" + rosetta.LIB
        self.assertIsNone(rosetta.destination(lib + "libstdc++.so.6.0.30", rosetta.SOR_SONAMES))
        self.assertIsNone(rosetta.destination(lib + "libstdc++.so.6.0.33"))
        self.assertEqual(rosetta.destination(lib + "libstdc++.so.6.0.33", rosetta.SOR_SONAMES),
                         rosetta.LIB + "libstdc++.so.6")
        self.assertFalse(set(rosetta.SOR_LAYERS) & set(rosetta.LAYERS))
        with patch.object(rosetta, "cache", return_value=self.home), patch.object(rosetta, "check_host"), \
                patch.object(rosetta, "_get") as fetch, patch.object(rosetta, "_checked") as checked:
            checked.side_effect = lambda path, digest, size: b"ok" if (digest, size) in rosetta.LAYERS else None
            rosetta.prepare(True, services=("mdc",))
            for services in (("sor",), ("mdc", "sor")):
                with self.assertRaises(Problem):
                    rosetta.prepare(True, services=services)
            with self.assertRaises(Problem):
                rosetta.stage(self.home, {sdk.SOR: b""})
            self.assertEqual(checked.call_args.args[1:], rosetta.SOR_LAYERS[0])
            with self.assertRaises(Problem):
                rosetta.stage(self.home, {sdk.SOR: b"", sdk.MDC: b""})
            fetch.assert_not_called()

    def test_private_index_and_existing_guide_profile(self):
        files = {k: k.encode() for k in sdk.DIGEST}
        with patch.dict(sdk.DIGEST, {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}):
            with patch.object(profile, "backend", return_value="linux-amd64"):
                profile.install("linux-amd64", profile.BOTH, "default", files, lambda _: None)
            legacy = profile.folder() / "active.json"
            original = legacy.read_bytes()
            with patch.object(rosetta, "HELPER_HASH", "a" * 64), patch.object(rosetta, "prepare"), \
                    patch.object(configure, "choose_context", side_effect=AssertionError):
                self.assertEqual(profile.current().read(), files)
                self.assertEqual(profile.current().context, "")
                args = SimpleNamespace(mdc_only=True, sor_only=False, offline=True, context=None,
                                       downloads=None, sdk=None, sor_sdk=None, mdc_sdk=profile.current().path)
                configure.setup(args, lambda _: None)
                self.assertEqual(profile.current().services, ("mdc",))
                self.assertNotIn("--context", profile.current().args(("mdc",)))
                self.assertEqual(legacy.read_bytes(), original)
                args.context = "desktop-linux"
                with self.assertRaises(Problem):
                    configure.setup(args, lambda _: None)

    def test_invalid_worker_and_prompt_do_not_ask_for_credentials(self):
        with self.assertRaises(Problem), rosetta.launch({}, "other"):
            pass
        with patch.object(rosetta, "credentials") as prompt:
            for mode in ("probe", "mdc", "sor"):
                proc = SimpleNamespace(stdout=[b'@input ["SOR",0]\n'])
                with self.assertRaises(Problem):
                    rosetta.console(proc, mode)
            prompt.assert_not_called()

    def test_isolated_command_and_cleanup(self):
        with patch.object(rosetta, "check_host"), patch.object(rosetta, "stage"):
            with rosetta.launch({}, "api", "mdc") as (command, options):
                root = Path(options["cwd"]).parent
                self.assertTrue(root.is_dir())
                self.assertNotIn("docker", command)
                self.assertIn("--clear-env", command)
                self.assertEqual(set(options["env"]), {"HOME", "PATH", "LANG", "TMPDIR"})
                self.assertEqual(command[-2:], ["api", "mdc"])
            self.assertFalse(root.exists())

    def test_host_resolution_scope_and_cleanup(self):
        with patch.object(rosetta, "check_host"), patch.object(rosetta, "stage"), \
                patch.object(rosetta.socket, "getaddrinfo") as resolve:
            rosetta.resolve_endpoint("school.invalid:443")
            resolve.assert_not_called()
            with rosetta.launch({}, "api", "sor") as (_, options):
                etc = Path(options["cwd"]).parent / "etc"
                rosetta.resolve_endpoint("192.0.2.1:443")
                resolve.assert_not_called()
                for bad in ("missing-port", "school.invalid:0", "school.invalid:65536", "a\nb:80"):
                    with self.assertRaises(Problem):
                        rosetta.resolve_endpoint(bad)
                resolve.assert_not_called()
                resolve.return_value = [(2, 1, 6, "", ("192.0.2.1", 443))] * 2
                rosetta.resolve_endpoint("school.invalid:443")
                mapping = (etc / "hosts").read_text()
                self.assertIn("127.0.0.1 localhost", mapping)
                self.assertEqual(mapping.count("192.0.2.1 school.invalid"), 1)
                self.assertNotIn("443", mapping)
                self.assertFalse((etc / "hosts.next").exists())
            self.assertFalse(etc.exists())
            self.assertIsNone(rosetta._session_etc.get())

    def test_unresolved_host_stops_without_disclosing_address(self):
        with patch.object(rosetta, "check_host"), patch.object(rosetta, "stage"), \
                patch.object(rosetta.socket, "getaddrinfo", side_effect=OSError("private.invalid")), \
                rosetta.launch({}, "api", "sor") as (_, options):
            with self.assertRaises(Problem) as raised:
                rosetta.resolve_endpoint("private.invalid:443")
            self.assertNotIn("private.invalid", str(raised.exception))
            self.assertFalse((Path(options["cwd"]).parent / "etc/hosts").exists())
