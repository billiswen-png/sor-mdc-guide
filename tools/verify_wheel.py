"""在原始碼目錄執行。檢查安裝內容，並確認安裝後可在其他工作目錄使用。"""

from pathlib import Path
import os
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def check(wheel):
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = config["project"]["version"]
    stem = f"sor_mdc_guide-{version}"
    assert wheel.name == stem + "-py3-none-any.whl"
    approved = {}
    packages = config["tool"]["setuptools"]["package-dir"]
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    for package, source in {"sormdc": "sormdc", "sormdc._runtime": "sormdc/_runtime", **packages}.items():
        for path in paths:
            p = Path(path)
            if p.parent.as_posix() == source and p.suffix in (".py", ".html"):
                approved[package.replace(".", "/") + "/" + p.name] = ROOT / p
    metadata = {stem + ".dist-info/" + name for name in (
        "WHEEL", "METADATA", "RECORD", "entry_points.txt", "top_level.txt")}
    with ZipFile(wheel) as archive:
        names = archive.namelist()
        assert archive.testzip() is None
        assert len(names) == len(set(names))
        assert set(names) == set(approved) | metadata, set(names) ^ (set(approved) | metadata)
        assert sum(p.suffix == ".html" for p in approved.values()) == 4
        for file, path in approved.items():
            assert archive.read(file) == path.read_bytes(), file
    print(f"{wheel.name} verified | {len(approved)} Python and template files")


def installed():
    cli = Path(sysconfig.get_path("scripts")) / ("sormdc.exe" if os.name == "nt" else "sormdc")
    with tempfile.TemporaryDirectory(prefix="wheel test ") as work:
        def call(*args):
            return subprocess.check_output(args, cwd=work, encoding="utf-8", timeout=35)

        for name in ("setup doctor mdc sor lab review monitor usage bars study paper reconcile "
                     "reference postclose taifex night").split():
            assert "--help" in call(cli, name, "--help"), name
        assert call(cli, "--version") == call(sys.executable, "-I", "-m", "sormdc", "--version")
        call(sys.executable, "-I", "-c", "import sormdc, sys\n"
             "with sormdc.Client() as api: assert api.sor.accounts == ()\n"
             "assert not {'live','maclab','lab','bars'}.intersection(sys.modules)")
        assert "QHOIF" in call(cli, "reference", "QHOIF", "--list")
        assert "--statement" in call(cli, "reconcile", "audit", "--help")
        print("sormdc console & python -m sormdc verified outside checkout")


if __name__ == "__main__":
    if sys.argv[1:] == ["--installed"]:
        installed()
    else:
        version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        wheel = ROOT / "dist" / f"sor_mdc_guide-{version}-py3-none-any.whl"
        check(wheel)
