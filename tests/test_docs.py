"""可複製的教學片段必須能個別執行，輸出也要與課文相符。"""

from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXAMPLES = {
    "mdc": ["UNMATCHED\nSNAPSHOT", "BASELINE\nTRADE_UPDATE\nDUPLICATE\n1"],
    "sor": ["PARSED\nUNKNOWN"],
    "reports": ["ACKED 0\nPARTIAL\nDUPLICATE\nRECONCILE\n1"],
    "integration": ["BASELINE PENDING ACKED 0\nBASELINE UNKNOWN PARTIAL 1"],
    "sdk": ["102 ['TotalVolume']"],
    "strategy": ["[None, 1, 0, -1]", "[None, 1, 0, 0]"],
    "performance": ["-1880 998120 2110"],
    "stops": ["STOP_LOSS 97 -150 1"],
    "sizing": ["(2, 290, 700)\n(0, 290, 180)"],
    "daily": ["True -1090 0"],
    "compare": ["560 -570"],
    "optimize": ["32 P007 2 6 8 12"],
    "split": ["P007 6330 -300 590"],
    "walk": ["4 (30, 150, 155, 185) (125, 245, 250, 300)"],
    "audit": ["-4130 4370 3"],
    "reference": ["MDC Mdca_CS_Connected\nSOR SorClientState_ApReady\nQINV"],
    "mdcapi": ["BASELINE\nTRADE_UPDATE\nDUPLICATE"],
    "sorapi": ["3\nUNKNOWN"],
    "foreign": ["3 2 12.50"],
    "diagnose": ["ZERO_ROWS UNKNOWN\nCOUNT_MISMATCH UNKNOWN\nPARSED CHECK"],
}


class DocumentationTest(unittest.TestCase):
    def test_examples(self):
        for page in DOCS.glob("*.md"):
            text = page.read_text(encoding="utf-8")
            blocks = re.findall(r"```python\n(.*?)\n```", text, re.S)
            expected = EXAMPLES.get(page.stem, [])
            with self.subTest(page=page.name):
                self.assertEqual(len(blocks), len(expected))
                for block, output in zip(blocks, expected, strict=True):
                    result = subprocess.run(
                        [sys.executable, "-X", "utf8", "-c", block],
                        cwd=ROOT, capture_output=True, encoding="utf-8", timeout=8,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), output)
        self.assertTrue(set(EXAMPLES) <= {p.stem for p in DOCS.glob("*.md")})

    def test_links(self):
        for page in [*ROOT.glob("*.md"), *DOCS.glob("*.md")]:
            body = page.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)", body):
                if not link.startswith("https://"):
                    target = (page.parent / link).resolve()
                    self.assertTrue(target.is_relative_to(ROOT) and target.is_file(), link)

    def test_cli(self):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "lab", "all"],
            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=8, check=True,
        )
        self.assertTrue(result.stdout.startswith("OFFLINE"))
        self.assertEqual(len(result.stdout.splitlines()), 19)
        self.assertIn("[reports 06] FILLED", result.stdout)
