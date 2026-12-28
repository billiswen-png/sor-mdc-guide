"""可複製的教學片段必須能個別執行，輸出也要與課文相符。"""

from pathlib import Path
import re
import shlex
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
class DocumentationTest(unittest.TestCase):
    def test_no_public_fixtures(self):
        for page in [*ROOT.glob("*.md"), *DOCS.glob("*.md")]:
            with self.subTest(page=page.name):
                self.assertNotRegex(page.read_text(encoding="utf-8"),
                    r"foreign_demo|bars demo|scenarios|lab all|SIM\.|tests\.fixtures|example\.html|chart\.html\)")

    def test_links(self):
        for page in [*ROOT.glob("*.md"), *DOCS.glob("*.md")]:
            body = page.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)", body):
                if not link.startswith("https://"):
                    target = (page.parent / link).resolve()
                    self.assertTrue(target.is_relative_to(ROOT) and target.is_file(), link)

    def test_statement_commands(self):
        from reconcile.__main__ import options
        guide = (DOCS / "statement.md").read_text(encoding="utf-8")
        examples = {}
        for platform, command in re.findall(r"^(& \$py|python3) -m reconcile (.*)$", guide, re.M):
            args = [{"$H": "2", "$L": "8"}.get(v, v) for v in shlex.split(command)]
            parsed = options(args)
            if parsed.mode == "audit":
                self.assertTrue(parsed.confirm_account)
                self.assertFalse(parsed.confirm_coverage)
            examples.setdefault(platform, []).append(args)
        self.assertEqual(examples["& $py"], examples["python3"])
        self.assertEqual([cmd[0] for cmd in examples["python3"]],
                         ["preflight", "inspect", "inspect", "inspect", "audit", "audit"])

    def test_cli(self):
        for name in ("reconcile", "live", "maclab", "bars", "paper", "study", "lab.review"):
            result = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", name, "--help"],
                cwd=ROOT, capture_output=True, encoding="utf-8", timeout=8, check=True,
            )
            self.assertIn("--help", result.stdout)
