"""Build the Apple Silicon edition from a checked universal wheel and a pinned elfuse release."""

import argparse
import base64
import csv
import hashlib
import io
from pathlib import Path
import os
import platform
import subprocess
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

COMMIT = "c57282f786f3310226c6d462be54d2b6b62a205a"
SOURCE = "1b30d00bc2af415bd8b16406c0f2d53e412979346122643c69c83c9709a6a947"
TAG = "py3-none-macosx_15_0_arm64"
PREFIX = "sormdc/_runtime/maclab/"
WAIT_PATCH = Path(__file__).with_name("elfuse-wait-clock.patch").resolve()
PAGE_PATCH = Path(__file__).with_name("elfuse-sparse-pages.patch").resolve()


def compile_helper(work, archive):
    if not archive:
        archive = work / "elfuse.tar.gz"
        subprocess.run(["/usr/bin/curl", "-q", "--proto", "=https", "-fsSL", "--max-time", "120",
                        "-o", archive, "https://codeload.github.com/sysprog21/elfuse/tar.gz/" + COMMIT], check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SOURCE:
        raise ValueError("Unrecognized elfuse source archive")
    subprocess.run(["/usr/bin/tar", "-xf", archive.resolve(), "-C", work], check=True)
    source = work / ("elfuse-" + COMMIT)
    # Apply only to the verified source tree. No SDK or system files change.
    for patch in (WAIT_PATCH, PAGE_PATCH):
        subprocess.run(["/usr/bin/patch", "-p1", "-F", "0", "-i", str(patch)],
                       cwd=source, stdin=subprocess.DEVNULL, check=True)
    subprocess.run(["/usr/bin/make", "-j", "6", "elfuse", "VERSION=" + COMMIT[:12]], cwd=source,
                   env={**os.environ, "MACOSX_DEPLOYMENT_TARGET": "15.0"}, check=True)
    tool = source / "build/elfuse"
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", tool], check=True)
    if b"minos 15.0" not in subprocess.check_output(["/usr/bin/otool", "-l", tool]):
        raise ValueError("Check deployment target")
    return tool.read_bytes(), (source / "LICENSE").read_bytes()


def build(wheel, tool, license_text):
    from verify_wheel import check
    check(wheel)
    out = wheel.with_name(wheel.name.replace("py3-none-any", TAG))
    if wheel == out:
        raise ValueError("Build a fresh universal wheel first")
    info = wheel.name.removesuffix("-py3-none-any.whl") + ".dist-info/"
    record = info + "RECORD"
    table = io.StringIO(newline="")
    lines = csv.writer(table, lineterminator="\n")
    with ZipFile(wheel) as src:
        files = {name: src.read(name) for name in src.namelist() if name != record}
    marker = PREFIX + "rosetta.py"
    if files[marker].count(b'HELPER_HASH = ""') != 1:
        raise ValueError("Incorrect build marker")
    files[marker] = files[marker].replace(b'HELPER_HASH = ""',
                                         b'HELPER_HASH = "' + hashlib.sha256(tool).hexdigest().encode() + b'"')
    files[PREFIX + "elfuse"] = tool
    files[info + "licenses/elfuse/LICENSE"] = license_text
    files[info + "licenses/elfuse/SOURCE"] = (
        "https://github.com/sysprog21/elfuse/tree/" + COMMIT +
        "\nModified by sor-mdc-guide: use the requested clock for timed FUTEX_WAIT_BITSET.\n"
        "See elfuse-wait-clock.patch for the change in src/runtime/futex.c.\n"
        "Modified by sor-mdc-guide: prepare empty L3 tables for high-VA mappings.\n"
        "See elfuse-sparse-pages.patch for the changes in src/core/guest.c, "
        "src/core/guest.h and src/syscall/mem.c.\n").encode()
    files[info + "licenses/elfuse/" + WAIT_PATCH.name] = WAIT_PATCH.read_bytes()
    files[info + "licenses/elfuse/" + PAGE_PATCH.name] = PAGE_PATCH.read_bytes()
    meta = info + "WHEEL"
    files[meta] = files[meta].replace(b"Root-Is-Purelib: true", b"Root-Is-Purelib: false").replace(
        b"Tag: py3-none-any", b"Tag: " + TAG.encode())
    if b"Root-Is-Purelib: false" not in files[meta] or TAG.encode() not in files[meta]:
        raise ValueError("Incompatible WHEEL metadata")
    with ZipFile(out, "w") as dest:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name)
            mode = 0o100755 if name == PREFIX + "elfuse" else 0o100644
            entry.external_attr = mode << 16
            dest.writestr(entry, data, compress_type=ZIP_DEFLATED)
            checksum = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            lines.writerow((name, "sha256=" + checksum, str(len(data))))
        lines.writerow((record, "", ""))
        dest.writestr(ZipInfo(record), table.getvalue().encode(), compress_type=ZIP_DEFLATED)
    print(out.name, hashlib.sha256(out.read_bytes()).hexdigest())


def main():
    if platform.system() != "Darwin" or platform.machine() != "arm64" or not __debug__:
        raise SystemExit("Use arm64 macOS and Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--source", type=Path, help="Previously downloaded, pinned elfuse source archive")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        build(args.wheel, *compile_helper(Path(work), args.source))


if __name__ == "__main__":
    main()
