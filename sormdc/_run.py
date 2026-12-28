"""在命令專用程序中使用與原始碼版相同的模組及工作程序。"""

from pathlib import Path
import sys


def run():
    package = Path(__file__).resolve().parent
    runtime = package / "_runtime"
    if not (runtime / "live" / "worker.py").is_file():
        # 原始碼及學員 ZIP，限含本專案打包設定的目錄。
        runtime = package.parent
        if not (runtime / "pyproject.toml").is_file() or not (runtime / "live" / "worker.py").is_file():
            print("套件不完整，請重新安裝。", file=sys.stderr)
            return 2
    sys.path[:0] = [str(runtime), str(package.parent)]
    if len(sys.argv) == 3 and sys.argv[1] == "--api-worker":
        from sormdc.bridge import serve
        return serve(sys.argv[2])
    from sormdc.cli import run_cli
    return run_cli(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(run())
