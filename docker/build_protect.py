"""Image build only (Dockerfile): ship compiled code, not readable source (owner, 2026-12-31: stop others reading the
code). Every .py under server/ and cli/ becomes a .pyc next to it (Python imports it without the .py), then the .py is
removed. Files run as a separate script by path stay as source (KEEP). Docstrings are kept: FastAPI and the MCP tool
list read them. Run by the image's own Python, so the bytecode matches the interpreter that runs it."""
import py_compile
import shutil
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/app")
DIRS = ("server", "cli")
# Started as `python <path>.py` by another process.
KEEP = {"server/offline_ear", "server/improvement_native_bootstrap.py", "server/improvement_native_lifetime.py"}


def kept(rel: str) -> bool:
    return any(rel == k or rel.startswith(k + "/") for k in KEEP)


def main() -> int:
    done = 0
    for d in DIRS:
        for src in sorted((ROOT / d).rglob("*.py")):
            rel = src.relative_to(ROOT).as_posix()
            if kept(rel):
                continue
            py_compile.compile(str(src), cfile=str(src) + "c", dfile=rel, doraise=True)
            src.unlink()
            done += 1
        for cache in list((ROOT / d).rglob("__pycache__")):
            shutil.rmtree(cache, ignore_errors=True)
    print(f"[build] {done} files compiled, source removed")
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
