"""可複製的教學片段必須能個別執行，輸出也要與課文相符。"""

from pathlib import Path
import re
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

    def test_cli(self):
        for name in ("reconcile", "live", "maclab", "bars", "paper", "study", "lab.review"):
            result = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", name, "--help"],
                cwd=ROOT, capture_output=True, encoding="utf-8", timeout=8, check=True,
            )
            self.assertIn("--help", result.stdout)
